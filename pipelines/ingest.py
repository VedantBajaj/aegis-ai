"""Load fixed source revisions and generate separately labeled training events."""
import csv
import hashlib
import io
import json
import os
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import boto3
import openpyxl
import psycopg
from botocore.config import Config
from botocore.exceptions import ClientError
from psycopg.types.json import Jsonb

from fetch import SOURCES, validate
from local_india import FIELDS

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


# Pin one manifest per run. Only file metadata crosses the Airflow task boundary.
def archive_inputs():
    client = archive()
    sources = list(SOURCES)
    if os.environ.get("AEGIS_INCLUDE_INDIA") == "1":
        local = json.loads((BASE / "india/manifest.json").read_text())
        for name in FIELDS:
            sources.append({"file": f"india/{name}.csv", "domain": "india",
                            "sha256": local[name]["sha256"], "license": "Local use only",
                            "doi": "user-supplied projection"})
    result = {}
    for item in sources:
        saved = save_object(client, (BASE / item["file"]).read_bytes(), item)
        result.setdefault(item["domain"], []).append(saved)
    return result


# Stream rows with PostgreSQL COPY so an entire workbook need not fit in memory.
def copy_rows(db, command, rows):
    count = 0
    with db.cursor() as cur, cur.copy(command) as stream:
        for row in rows:
            stream.write_row(row)
            count += 1
    if not count:
        raise ValueError("Empty input")
    return count


# Treat the workbook row as line identity. A missing customer stays null.
def web_rows(sheet):
    rows = iter(sheet.values)
    if tuple(next(rows)) != ("InvoiceNo", "StockCode", "Description", "Quantity",
                             "InvoiceDate", "UnitPrice", "CustomerID", "Country"):
        raise ValueError("Online header changed")
    for index, row in enumerate(rows, 2):
        invoice, sku, desc, qty, stamp, price, customer, country = row
        if not invoice or not sku or not isinstance(stamp, datetime):
            raise ValueError(f"Bad online row {index}")
        yield index, str(invoice), str(sku), desc, qty, stamp, price, country, customer


# Resolve customer and product keys inside one transaction, retaining credits and corrections.
def online(db, data):
    with zipfile.ZipFile(io.BytesIO(data["online.zip"])) as z:
        book = openpyxl.load_workbook(io.BytesIO(z.read("Online Retail.xlsx")), read_only=True, data_only=True)
    db.execute("""CREATE TEMP TABLE raw_web (row_id int, invoice text, sku text, description text,
                qty integer, stamp timestamp, price numeric, country text, customer text) ON COMMIT DROP""")
    try:
        n = copy_rows(db, "COPY raw_web FROM STDIN", web_rows(book.active))
    finally:
        book.close()
    customers = db.execute("""INSERT INTO crm.web_customers
                            SELECT DISTINCT customer FROM raw_web WHERE customer IS NOT NULL""").rowcount
    products = db.execute("INSERT INTO catalog.web_products SELECT DISTINCT sku FROM raw_web").rowcount
    orders = db.execute("""INSERT INTO ecommerce.invoices SELECT DISTINCT invoice, customer,
                         upper(left(invoice,1))='C' FROM raw_web""").rowcount
    db.execute("""INSERT INTO ecommerce.lines
               SELECT row_id,invoice,sku,description,qty,stamp,price,country FROM raw_web""")
    return {"lines": n, "customers": customers, "products": products, "invoices": orders}


# Keep the original monetary units and source row number as the wholesale client key.
def wholesale(db, data):
    with zipfile.ZipFile(io.BytesIO(data["wholesale.zip"])) as z:
        rows = csv.reader(io.StringIO(z.read("Wholesale customers data.csv").decode("utf-8-sig")))
        if next(rows) != "Channel,Region,Fresh,Milk,Grocery,Frozen,Detergents_Paper,Delicassen".split(","):
            raise ValueError("Wholesale header changed")
        return {"clients": copy_rows(db, "COPY wholesale.clients FROM STDIN",
                                     ((i, *row) for i, row in enumerate(rows, 1)))}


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


# Retain actual receipt totals. Never divide a multi-item amount across products by guesswork.
def pos(db, data):
    products = list(csv_rows(data["products.csv"],
                    "ProductId ProductName Variant Category Price Description".split(), ";"))
    lookup = catalog_lookup(products)
    copy_rows(db, "COPY catalog.pos_products FROM STDIN", products)
    fields = "Outlet Date Time NetSales Tax TotalAmount ReceiptNumber Items TotalItem PaymentMethod UseLoyaltyCard"
    outlets, receipts, lines = set(), [], []
    for store, day, tm, net, tax, amount, ref, names, count, method, loyalty in csv_rows(
            data["transactions.csv"], fields.split()):
        outlets.add(store)
        receipts.append((ref, store, day + " " + tm, net, tax, amount, method, loyalty))
        lines.extend(expand_items(ref, names, count, lookup))
    copy_rows(db, "COPY retail.outlets FROM STDIN", ((key,) for key in sorted(outlets)))
    copy_rows(db, "COPY retail.receipts FROM STDIN", receipts)
    copy_rows(db, "COPY retail.items FROM STDIN", lines)
    return {"receipts": len(receipts), "items": len(lines), "outlets": len(outlets), "products": len(products)}


# Join the permitted local projection on remapped keys. Foreign keys fail the entire batch on bad links.
def india(db, data):
    counts = {}
    for name, table in [("customers", "crm.india_customers"), ("products", "catalog.india_products"),
                        ("sales", "ecommerce.india_sales")]:
        rows = csv_rows(data[f"india/{name}.csv"], FIELDS[name])
        if name == "products":
            rows = list(rows)
            brands = sorted({row[2] for row in rows})
            counts["brands"] = copy_rows(db, "COPY catalog.india_brands FROM STDIN", ((x,) for x in brands))
        counts[name] = copy_rows(db, f"COPY {table} FROM STDIN", rows)
    return counts


LOADERS = {"online": online, "pos": pos, "wholesale": wholesale, "india": india}



# Serialize competing runs for a batch. Its rows and audit record either both commit or both roll back.
def commit_batch(batch, files, run_id, writer):
    fingerprint = sorted((f["file"], f["sha256"]) for f in files)
    revision = hashlib.sha256(json.dumps(fingerprint).encode()).hexdigest()
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (batch,))
        old = db.execute("SELECT revision,row_counts FROM ingest.batches WHERE batch_id=%s", (batch,)).fetchone()
        if old:
            if old[0] != revision:
                raise ValueError(f"Changed input for {batch}. Review before replacing this snapshot.")
            return {"status": "skipped", "counts": old[1]}
        counts = writer(db)
        db.execute("INSERT INTO ingest.batches(batch_id,revision,run_id,row_counts) VALUES (%s,%s,%s,%s)",
                   (batch, revision, run_id, Jsonb(counts)))
        for item in files:
            db.execute("INSERT INTO ingest.files VALUES (%s,%s,%s,%s,%s)",
                       (batch, item["key"], item["sha256"], item["doi"], item["license"]))
        return {"status": "loaded", "counts": counts}


# Read exclusively from the verified archive. Keep the local dataset optional.
def load_source(name, manifest, run_id):
    if name == "india" and name not in manifest:
        return {"status": "disabled"}
    files = manifest[name]

    # Defer the archive read and parsing until we know this is a new batch.
    def write(db):
        client = archive()
        return LOADERS[name](db, {f["file"]: read_object(client, f) for f in files})

    return commit_batch(name, files, run_id, write)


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


# Archive the exact generated payload before loading it. Failed transactions can reuse the object.
def generated(batch, payload, run_id):
    data = json.dumps({"synthetic": True, "rows": payload}, sort_keys=True).encode()
    client = archive()
    item = save_object(client, data, {"file": batch + ".json", "sha256": hashlib.sha256(data).hexdigest(),
                                      "doi": "AEGIS generator v1", "license": "Synthetic demo, local only"})

    # Target order follows foreign keys, independently of JSON key ordering.
    def write(db):
        rows = json.loads(read_object(client, item))["rows"]
        return {key: copy_rows(db, f"COPY {table} FROM STDIN", rows[key])
                for key, table in TARGETS.items() if key in rows}

    return commit_batch(batch, [item], run_id, write)


# Freeze the bridge on the first run, even when later runs change the optional source setting.
def run_demo(day, run_id):
    with connect() as db:
        exists = db.execute("SELECT 1 FROM ingest.batches WHERE batch_id='scenario'").fetchone()
        if not exists:
            generated("scenario", scenario(db), run_id)
    return generated("events-" + str(day), events(day), run_id)
