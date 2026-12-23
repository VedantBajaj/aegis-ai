"""Private Phase 2 jobs. Never load these administrator credentials in FastAPI."""
import hashlib
import io
import json
import sys
from pathlib import Path
from uuid import UUID

import psycopg
import urllib3
from minio import Minio
from minio.error import S3Error
from psycopg import sql

BUCKET = "aegis-checks"
COLLECTION = "/collections/aegis_checks"
HTTP = urllib3.PoolManager(timeout=urllib3.Timeout(connect=3, read=8), retries=False)


# Read only the files mounted for the selected job. A missing secret must fail closed.
def secret(name):
    value = (Path("/run/secrets") / name).read_text().strip()
    if len(value) != 48 or not value.isalnum():
        raise ValueError("Invalid credential file")
    return value


# Keep the schema owner separate from the role used for each synthetic receipt.
def connect(role="probe", password=None):
    return psycopg.connect(host="postgres", dbname="aegis", user="aegis_" + role,
                           password=password or secret("pg_" + role), connect_timeout=5,
                           options="-c statement_timeout=8000 -c lock_timeout=4000")


# Check the applied prefix before running further SQL. Abort on edited or missing history.
def pending(files, applied):
    if not files or [(name, digest) for name, digest, _ in files[:len(applied)]] != applied:
        raise ValueError("Migration history mismatch")
    return files[len(applied):]


# Serialize startup jobs and record each migration in the same transaction as its SQL.
def migrate():
    files = []
    for path in sorted(Path("migrations").glob("[0-9][0-9][0-9]_*.sql")):
        body = path.read_text(encoding="utf-8")
        files.append((path.name, hashlib.sha256(body.encode()).hexdigest(), body))
    with connect("owner") as db:
        db.execute("SELECT pg_advisory_xact_lock(372041)")
        db.execute("CREATE SCHEMA IF NOT EXISTS aegis")
        db.execute("""CREATE TABLE IF NOT EXISTS aegis.migrations (
                      name text PRIMARY KEY, digest text NOT NULL,
                      applied_at timestamptz NOT NULL DEFAULT now())""")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='aegis_probe'").fetchone():
            db.execute(sql.SQL("CREATE ROLE aegis_probe LOGIN PASSWORD {}").format(
                sql.Literal(secret("pg_probe"))))
        history = db.execute("SELECT name, digest FROM aegis.migrations ORDER BY name").fetchall()
        todo = pending(files, history)
        for name, digest, body in todo:
            db.execute(body)
            db.execute("INSERT INTO aegis.migrations(name,digest) VALUES (%s,%s)", (name, digest))
    print(f"PostgreSQL migrations applied {len(todo)}, total {len(files)}")


# Fail on bad data even when Python is run with optimizations or HTTP returned success.
def require(ok, label):
    if not ok:
        raise RuntimeError(label)


# Keep all vector requests bounded and local. No proxies or redirects receive the key.
def vector(method, path="", data=None, key=None):
    return HTTP.request(method, "http://qdrant:6333" + COLLECTION + path,
                        headers={"api-key": key or secret("vector_key"), "Content-Type": "application/json"},
                        body=json.dumps(data).encode() if data is not None else None, redirect=False)


# Qdrant has both HTTP and application-level status. Require success from both.
def result(response):
    require(response.status == 200, "Qdrant HTTP status")
    data = response.json()
    require(data["status"] == "ok", "Qdrant response")
    return data["result"]


# Use the S3 client only inside the isolated storage job. Fix the region to avoid discovery.
def objects(password=None):
    return Minio("minio:9000", access_key="aegis_local", secret_key=password or secret("object_key"),
                 secure=False, region="us-east-1", http_client=HTTP)


# Keep expected bytes deterministic so a fresh client can verify a previous run.
def receipt(run_id):
    return f"AEGIS synthetic receipt {run_id}\n".encode()


# Create only dedicated test resources. Every run gets a new UUID to expose stale reads.
def write(run_id):
    with connect() as db:
        db.execute("INSERT INTO aegis.storage_checks(run_id) VALUES (%s)", (run_id,))
    catalog = vector("GET")
    if catalog.status == 404:
        result(vector("PUT", data={"vectors": {"size": 3, "distance": "Cosine"}}))
    else:
        result(catalog)
    points = [{"id": run_id, "vector": [1, 0, 0], "payload": {"run": run_id}},
              {"id": str(UUID(int=UUID(run_id).int ^ 1)), "vector": [0, 1, 0], "payload": {"run": run_id}}]
    result(vector("PUT", "/points?wait=true", {"points": points}))
    client = objects()
    if not client.bucket_exists(BUCKET):
        client.make_bucket(BUCKET)
    body = receipt(run_id)
    client.put_object(BUCKET, f"checks/{run_id}.txt", io.BytesIO(body), len(body))
    print("Wrote synthetic fixtures", run_id)


# No setup calls here. Recreating an empty collection or bucket would mask data loss.
def read(run_id):
    with connect() as db:
        row = db.execute("SELECT run_id FROM aegis.storage_checks WHERE run_id=%s", (run_id,)).fetchone()
        require(row == (UUID(run_id),), "missing PostgreSQL row")
    query = {"query": [1, 0, 0], "limit": 2,
             "filter": {"must": [{"key": "run", "match": {"value": run_id}}]}}
    hits = result(vector("POST", "/points/query", query))["points"]
    require(len(hits) == 2 and hits[0]["id"] == run_id and hits[0]["score"] > 0.99
            and hits[1]["score"] < 0.01, "wrong vector ranking")
    response = objects().get_object(BUCKET, f"checks/{run_id}.txt")
    try:
        expected = receipt(run_id)
        require(response.read(len(expected) + 1) == expected, "wrong MinIO bytes")
    finally:
        response.close()
        response.release_conn()
    print("PASS row, ranked vectors and exact object bytes", run_id)


# An outage is not a credential rejection. Require the specific authentication failure
# from each live server, plus a separate permission check for the SQL probe role.
def denied():
    wrong = "deliberately-invalid-credential"
    try:
        with connect(password=wrong):
            raise RuntimeError("PostgreSQL accepted bad credentials")
    except psycopg.OperationalError as exc:
        require(exc.sqlstate == "28P01" or "password authentication failed" in str(exc),
                "PostgreSQL authentication inconclusive")
    with connect() as db:
        flags = db.execute("""SELECT has_table_privilege('aegis.storage_checks','DELETE'),
                            has_schema_privilege('aegis','CREATE'),
                            has_table_privilege('aegis.migrations','INSERT')""").fetchone()
        require(flags == (False, False, False), "SQL role too broad")
    require(vector("GET", key=wrong).status in (401, 403), "Qdrant failed to reject bad key")
    try:
        objects(wrong).list_buckets()
        raise RuntimeError("MinIO accepted bad credentials")
    except S3Error as exc:
        require(exc.code == "SignatureDoesNotMatch", "MinIO authentication inconclusive")
    print("PASS three credential rejections and SQL privilege checks")


# The read command deliberately skips all writes and migrations during recreation tests.
def main(args):
    if args == ["migrate"]:
        migrate()
    elif args == ["denied"]:
        denied()
    elif len(args) == 2 and args[0] in ("write", "read"):
        run_id = str(UUID(args[1]))
        if args[0] == "write":
            write(run_id)
        read(run_id)
    else:
        raise ValueError("Expected migrate, denied, write UUID or read UUID")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as exc:
        # Keep signed requests, credentials and server response bodies out of logs.
        detail = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        print("Storage job failed:", detail, file=sys.stderr)
        sys.exit(1)
