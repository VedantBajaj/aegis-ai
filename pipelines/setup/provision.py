"""One-shot administrator job. Airflow never receives owner or root credentials."""
import hashlib
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from column_rules import RULES, revision, validate
from minio import Minio
from minio.credentials import StaticProvider
from minio.minioadmin import MinioAdmin

sys.path.insert(0, "/opt")
from registry import DATASETS

SCHEMAS = ("ingest", "crm", "catalog", "ecommerce", "retail", "wholesale",
           "demo", "services", "support", "finance")
BUCKET = "aegis-ingestion"
USER = "aegis_ingest"


# Only read the four explicitly mounted secret files.
def secret(key):
    value = (Path("/run/secrets") / key).read_text().strip()
    if len(value) != 48 or not value.isalnum():
        raise ValueError("Invalid secret file")
    return value


# One atomic migration plus read-only group roles representing domain teams.
def provision_sql(version, filename, schemas):
    body = Path(__file__).with_name(filename).read_text(encoding="utf8")
    digest = hashlib.sha256(body.encode()).hexdigest()
    with psycopg.connect(host="postgres", dbname="aegis", user="aegis_owner",
                         password=secret("pg_owner"), connect_timeout=8) as db:
        db.execute("SELECT pg_advisory_xact_lock(372042)")
        db.execute("CREATE SCHEMA IF NOT EXISTS ingest")
        db.execute("CREATE TABLE IF NOT EXISTS ingest.versions (version int PRIMARY KEY, digest text NOT NULL)")
        old = db.execute("SELECT digest FROM ingest.versions WHERE version=%s", (version,)).fetchone()
        if old:
            if old != (digest,):
                raise ValueError("Applied migration changed")
            print("Domain migration already applied")
            return
        if version == 1:
            db.execute(sql.SQL("CREATE ROLE aegis_ingest LOGIN PASSWORD {}").format(sql.Literal(secret("pg_ingest"))))
        for name in schemas:
            if name == "ingest":
                continue
            db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        db.execute(body)
        if version == 3:
            # Keep customer and product feeds earlier than orders and fictional bookings.
            for i, name in enumerate(DATASETS):
                for mode in ("daily", "full"):
                    clock = f"{1+i//6:02}:{(i%6)*10:02}" if mode == "daily" else None
                    db.execute("INSERT INTO ops.dag_control(dag_id,dataset,mode,daily_utc) VALUES(%s,%s,%s,%s)",
                               (name+"_"+mode, name, mode, clock))
        for name in schemas:
            schema = sql.Identifier(name)
            role = sql.Identifier("team_" + name)
            db.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(role))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO aegis_ingest, {}").format(schema, role))
            db.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(schema, role))
            db.execute(sql.SQL("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA {} TO aegis_ingest").format(schema))
        db.execute("REVOKE ALL ON ingest.versions FROM aegis_ingest")
        db.execute("INSERT INTO ingest.versions VALUES(%s,%s)", (version,digest))
        print("Domain migration applied")


# Compare all business fields (including views) as owner, then publish in one transaction.
def publish_lineage():
    schemas = sorted({table.split(".")[0] for tables in DATASETS.values() for table in tables})
    with psycopg.connect(host="postgres", dbname="aegis", user="aegis_owner",
                         password=secret("pg_owner"), connect_timeout=8) as db:
        db.execute("SELECT pg_advisory_xact_lock(372042)")
        columns = db.execute("""SELECT table_schema||'.'||table_name||'.'||column_name,data_type
            FROM information_schema.columns WHERE table_schema=ANY(%s)""", (schemas,)).fetchall()
        validate(DATASETS, dict(columns))
        key = revision()
        if db.execute("""INSERT INTO ops.lineage_versions(revision) VALUES(%s)
                         ON CONFLICT DO NOTHING RETURNING revision""", (key,)).fetchone():
            with db.cursor() as cur:
                cur.executemany("INSERT INTO ops.column_rules VALUES (%s,%s,%s)",
                                [(key, target, Jsonb(spec)) for target, spec in RULES.items()])
        db.execute("""INSERT INTO ops.lineage_current(revision) VALUES(%s)
            ON CONFLICT (singleton) DO UPDATE SET revision=excluded.revision
            WHERE lineage_current.revision<>excluded.revision""", (key,))
        print(f"Lineage {key[:12]} checked {len(columns)} fields, {len(RULES)} definitions")


# A separate MinIO identity can read and write only the dedicated archive prefix.
def provision_archive():
    root = StaticProvider("aegis_local", secret("object_key"))
    client = Minio("minio:9000", credentials=root, secure=False)
    if not client.bucket_exists(BUCKET):
        client.make_bucket(BUCKET)
    admin = MinioAdmin(endpoint="minio:9000", credentials=root, secure=False)
    if USER not in admin.user_list():
        admin.user_add(USER, secret("object_ingest"))
    admin.policy_add("aegisarchive", policy={"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"],
         "Resource": [f"arn:aws:s3:::{BUCKET}/snapshots/*"]},
        {"Effect": "Allow", "Action": ["s3:ListBucket"], "Resource": [f"arn:aws:s3:::{BUCKET}"]}
    ]})
    if "aegisarchive" not in admin.user_info(USER):
        admin.attach_policy(["aegisarchive"], user=USER)
    print("Scoped archive provisioned")


if __name__ == "__main__":
    provision_sql(1, "001_domains.sql", SCHEMAS)
    provision_sql(2, "002_local.sql", ("market", "grocery", "claims", "mobility"))
    provision_sql(3, "003_operations.sql", ())
    provision_sql(4, "004_status.sql", ())
    provision_sql(5, "005_column_lineage.sql", ())
    publish_lineage()
    provision_archive()
