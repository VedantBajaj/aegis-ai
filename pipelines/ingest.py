"""Load fixed source revisions and generate separately labeled training events."""
import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
import psycopg
from botocore.config import Config
from botocore.exceptions import ClientError

from fetch import SOURCES, validate

BASE = Path("/incoming")
BUCKET = "aegis-ingestion"


# Only the ingestion role and archive identity are mounted in this container.
def password(key):
    return (Path("/run/secrets") / key).read_text().strip()


# Scope every load to its own transaction. Connection strings never go into XCom.
def connect():
    return psycopg.connect(host="postgres", user="aegis_ingest", dbname="aegis",
                           password=password("pg_ingest"), connect_timeout=8,
                           options="-c lock_timeout=10000 -c statement_timeout=600000")


# Use the internal MinIO service and a key limited to the Phase 3 bucket.
def archive():
    return boto3.client("s3", endpoint_url="http://minio:9000", region_name="us-east-1",
                        aws_access_key_id="aegis_ingest", aws_secret_access_key=password("object_ingest"),
                        config=Config(signature_version="s3v4", retries={"total_max_attempts": 2},
                                      connect_timeout=5, read_timeout=60, s3={"addressing_style": "path"}))


# Verify every archived object on retrieval. Never silently accept changed bytes.
def read_object(client, item):
    response = client.get_object(Bucket=BUCKET, Key=item["key"])
    try:
        data = response["Body"].read()
    finally:
        response["Body"].close()
    validate(data, item)
    return data


# A content-addressed key makes repeated archiving safe without overwriting prior data.
def save_object(client, data, item):
    validate(data, item)
    item = {**item, "key": f"snapshots/{item['sha256']}/{item['file']}"}
    try:
        client.head_object(Bucket=BUCKET, Key=item["key"])
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        client.put_object(Bucket=BUCKET, Key=item["key"], Body=data, IfNoneMatch="*")
    read_object(client, item)
    return item


# Require the exact column order wherever a CSV is mapped directly to typed SQL columns.
def csv_rows(content, fields, delimiter=","):
    rows = csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=delimiter)
    if tuple(next(rows)) != tuple(fields):
        raise ValueError("Unexpected CSV schema")
    yield from rows


# Only exact product labels with a unique variant may create a receipt relationship.
def catalog_lookup(products):
    lookup = {}
    for pid, name, variant, *_ in products:
        label = name + (f" ({variant})" if variant else "")
        if label in lookup:
            raise ValueError("Ambiguous product label")
        lookup[label] = pid
    return lookup


# Check the reported item count before expanding a receipt into ordered lines.
def expand_items(receipt, labels, expected, lookup):
    names = labels.split(", ")
    if len(names) != int(expected) or any(name not in lookup for name in names):
        raise ValueError("Unknown product or incorrect item count")
    return [(receipt, i, lookup[name]) for i, name in enumerate(names, 1)]


OFFERS = [("Delivery", 5), ("Installation", 35), ("Extended warranty", 20), ("Returns", 0)]
ISSUES = ["Late shipment", "Reschedule visit", "Coverage question", "Missing return label"]
SIZE = 24


# Use deterministic samples for a fictional bridge. A position in a list is never an identity match.
def scenario(db):
    web = db.execute("SELECT customer_id FROM crm.web_customers ORDER BY 1 LIMIT 24").fetchall()
    pos_keys = db.execute("SELECT receipt FROM retail.receipts ORDER BY 1 LIMIT 24").fetchall()
    clients = db.execute("SELECT source_row FROM wholesale.clients ORDER BY 1 LIMIT 24").fetchall()
    local = db.execute("SELECT order_key FROM ecommerce.india_sales ORDER BY 1 LIMIT 24").fetchall()
    accounts = [[f"SYN-{i+1:03}", web[i][0], pos_keys[i][0], clients[i][0], local[i][0] if local else None]
                for i in range(SIZE)]
    return {"accounts": accounts, "offerings": OFFERS, "orders": [["O17", "SYN-001"], ["O18", "SYN-002"]],
            "refunds": [["F01", "O17", 30, "completed", "2026-05-02T12:00:00Z"],
                        ["F02", "O18", 20, "completed", "2026-05-31T12:00:00Z"],
                        ["F03", "O18", 10, "pending", None]]}


# Rotate services by UTC day. Backfills regenerate the same identifiers and support outcomes.
def events(day):
    bookings, tickets = [], []
    for i in range(SIZE):
        key = f"{day}-{i+1:03}"
        service = (i + day.toordinal()) % len(OFFERS)
        bookings.append(["B-" + key, f"SYN-{i+1:03}", OFFERS[service][0], str(day)])
        if (i // 4 + day.toordinal()) % 2:
            opened = datetime(day.year, day.month, day.day, 8+i%8, tzinfo=timezone.utc)
            closed = opened + timedelta(hours=1+i%5)
            tickets.append(["T-" + key, "B-" + key, ISSUES[service], opened.isoformat(),
                            closed.isoformat() if i % 3 else None])
    return {"bookings": bookings, "tickets": tickets}


# Explicit column lists preserve the SQL default and constraint that mark all demo rows synthetic.
TARGETS = {
    "accounts": "demo.accounts(account_id,web_customer,pos_receipt,client_row,india_order)",
    "offerings": "services.offerings(offering,fee_usd)",
    "orders": "demo.orders(order_id,account_id)",
    "refunds": "finance.refunds(refund_id,order_id,amount_usd,state,completed_at)",
    "bookings": "services.bookings(booking_id,account_id,offering,service_day)",
    "tickets": "support.tickets(ticket_id,booking_id,issue,opened_at,resolved_at)",
}
