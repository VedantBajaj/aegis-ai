"""Phase 3 unit checks plus local integration checks against the running services."""
import json
import os
import tempfile
import unittest
import urllib.request
from datetime import date
from pathlib import Path

from botocore.exceptions import ClientError
import psycopg
import ingest
import operations
import sqlite3
from registry import DATASETS, available
import local_india


class SourceTests(unittest.TestCase):
    # Never allow a changed source to reuse a reviewed checksum.
    def test_checksum(self):
        with self.assertRaises(ValueError):
            ingest.validate(b"edited", ingest.SOURCES[0])

    # Column order is significant to PostgreSQL COPY.
    def test_header(self):
        with self.assertRaises(ValueError):
            list(ingest.csv_rows(b"b,a\n2,1", ["a", "b"]))

    # Ambiguous or incomplete receipt matches must fail before any write.
    def test_receipts(self):
        items = [("1", "Tea", "Hot"), ("2", "Tea", "Cold")]
        lookup = ingest.catalog_lookup(items)
        self.assertEqual(ingest.expand_items("A", "Tea (Cold)", 1, lookup), [("A", 1, "2")])
        with self.assertRaises(ValueError):
            ingest.catalog_lookup(items * 2)
        for label, count in [("Tea", 1), ("Tea (Hot)", 2)]:
            with self.assertRaises(ValueError):
                ingest.expand_items("A", label, count, lookup)

    # The projection must strip original IDs, contact details and narrative text.
    def test_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory)
            dest = src / "filtered"
            dest.mkdir()
            for key, line in [("customers", "private-C,Gold"), ("products", "private-P,Food,Demo,5,2"),
                              ("sales", "private-S,private-C,private-P,2026-01-01,2026-01-02,1,5,5,Card,OK")]:
                (src / (key + ".csv")).write_text(",".join(local_india.FIELDS[key]) +
                    ",Email,Review\n" + line + ",private-email,private-note\n")
            local_india.project(src, dest)
            for file in dest.iterdir():
                self.assertNotIn("private", file.read_text())
            self.assertIn("1,1,1,2026", (dest / "sales.csv").read_text())

    # A bad customer reference must never produce a published bundle.
    def test_invalid_link(self):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory)
            dest = src / "filtered"
            dest.mkdir()
            for key, line in [("customers", "C,Gold"), ("products", "P,Food,Demo,5,2"),
                              ("sales", "S,unknown,P,2026-01-01,2026-01-02,1,5,5,Card,OK")]:
                (src / (key + ".csv")).write_text(",".join(local_india.FIELDS[key]) + "\n" + line)
            with self.assertRaisesRegex(ValueError, "Broken Customer_ID"):
                local_india.project(src, dest)

    # A retry uses the original day even if the worker starts later.
    def test_daily_replay(self):
        day = date(2026, 5, 2)
        result = ingest.events(day)
        self.assertEqual(result, ingest.events(day))
        self.assertNotEqual(result, ingest.events(day.replace(day=3)))
        self.assertEqual(len(result["bookings"]), 24)
        self.assertEqual(len(result["tickets"]), 12)
        self.assertTrue(any(t[-1] is None for t in result["tickets"]))


    # Date arithmetic uses the completed age on the preparation date, never the source's age label.
    def test_irreversible_masks(self):
        day=date(2026,1,1)
        self.assertEqual(local_india.age_group("2001-01-02",day),"18-24")
        self.assertEqual(local_india.age_group("2001-01-01",day),"25-34")
        self.assertIsNone(local_india.age_group("2030-01-01",day))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"customers.csv").write_text("Customer_Name,Phone,Email,Date_of_Birth\nprivate,12345,private@example.test,2001-01-02\n")
            local_india.masks(root,root/"masked",day)
            row=(root/"masked/masks.csv").read_text().splitlines()[1]
            self.assertEqual(row,"1,2026-01-01,18-24,***,***@***,***,****-**-**")

    # Test inclusive daily lookback versus full replay without relying on a real sales delivery.
    def test_window(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp, patch.object(ingest,"BASE",Path(temp)):
            for stamp in ("2026-05-01","2026-05-10","2026-05-11"):
                folder=Path(temp)/"deltas/wholesale"/stamp
                folder.mkdir(parents=True)
                (folder/"wholesale.clients.csv").write_text("header")
            args=operations.options({},{"as_of":"2026-05-10"},date.today())
            self.assertEqual(len(list(operations.source_items("wholesale","daily",args))),2)
            self.assertEqual(len(list(operations.source_items("wholesale","full",args))),3)
            for invalid in ({"sql":"blocked"},{"lookback_days":0},{"as_of":"2026-02-31"},{"max_rejects":False}):
                with self.assertRaises(operations.PolicyError):
                    operations.options({},invalid,date.today())

class IntegrationTests(unittest.TestCase):
    # Check deployed definitions, archived inputs and the version stamped on new attempts.
    def test_column_lineage(self):
        with ingest.connect() as db, db.transaction(force_rollback=True):
            key = db.execute("SELECT ops.active_revision()").fetchone()[0]
            self.assertTrue(key)
            self.assertEqual(key, os.environ.get("LINEAGE_REVISION", key))
            attempt = db.execute("""INSERT INTO ops.run_log(dag_id,run_id,try_no,status,stage)
                VALUES ('wholesale_full','test-lineage',1,'running','archive')
                RETURNING lineage_revision""").fetchone()
            self.assertEqual(attempt, (key,))
            self.assertEqual(db.execute("""SELECT count(*) FROM ops.column_lineage
                WHERE status='implemented'""").fetchone(), (164,))
            self.assertEqual(db.execute("""SELECT depth,inputs FROM
                ops.trace_column('analytics.india.delivered_aov')
                WHERE target='ecommerce.india_sales.total_amount'""").fetchall(), [(2,"Total_Amount")])
            self.assertEqual(db.execute("""SELECT DISTINCT source_file FROM ops.column_files
                WHERE target='retail.items.product_id' AND delivery='baseline'""").fetchall(),
                [("transactions.csv",)])
            self.assertFalse(db.execute("""SELECT has_table_privilege(current_user,
                'ops.column_rules','UPDATE')""").fetchone()[0])

    # Reconcile primary records and foreign keys with the pinned revisions.
    def test_domains(self):
        expected = {"crm.web_customers":4372, "catalog.web_products":4070, "ecommerce.invoices":25900,
                    "ecommerce.lines":541909, "retail.receipts":53820, "retail.items":61973,
                    "retail.outlets":3, "catalog.pos_products":96, "wholesale.clients":440,
                    "demo.accounts":24, "demo.orders":2, "finance.refunds":3, "services.offerings":4}
        with ingest.connect() as db:
            if os.getenv("AEGIS_INCLUDE_INDIA") == "1":
                expected.update({"catalog.india_brands":33, "catalog.india_products":2000,
                                 "crm.india_customers":40000, "ecommerce.india_sales":250000})
                self.assertEqual(db.execute("""SELECT count(*) FROM ecommerce.india_sales
                   JOIN crm.india_customers USING(customer_key)
                   JOIN catalog.india_products USING(product_key)
                   JOIN catalog.india_brands USING(brand)""").fetchone()[0], 250000)
            for table, size in expected.items():
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], size, table)
            self.assertEqual(db.execute("""SELECT count(*) FROM ecommerce.lines
                JOIN ecommerce.invoices USING(invoice) WHERE customer_id IS NULL""").fetchone()[0], 135080)
            self.assertEqual(db.execute("""SELECT count(*) FROM retail.items JOIN retail.receipts USING(receipt)
                JOIN catalog.pos_products USING(product_id)""").fetchone()[0], 61973)

    # Verify repeated DAG runs did not multiply daily events and all demo links remain explicit.
    def test_daily_counts(self):
        with ingest.connect() as db:
            days = db.execute("SELECT count(DISTINCT service_day) FROM services.bookings").fetchone()[0]
            self.assertGreater(days, 0)
            groups = db.execute("""SELECT service_day, count(distinct b.booking_id), count(t.ticket_id),
                 count(t.resolved_at) FROM services.bookings b JOIN demo.accounts a USING(account_id)
                 LEFT JOIN support.tickets t USING(booking_id)
                 WHERE b.synthetic AND a.synthetic AND coalesce(t.synthetic,true) GROUP BY service_day""").fetchall()
            self.assertEqual(len(groups), days)
            for day, *counts in groups:
                self.assertEqual(counts, [24, 12, 8])
                self.assertEqual(len(ingest.events(day)["tickets"]),12)
            self.assertEqual(db.execute("""SELECT state, sum(amount_usd) FROM finance.refunds
                           WHERE synthetic GROUP BY state ORDER BY state""").fetchall(),
                             [("completed", 50), ("pending", 10)])

    # Negative test with a savepoint. The valid insert must roll back along with the orphan.
    def test_rollback(self):
        with ingest.connect() as db:
            with self.assertRaises(psycopg.errors.ForeignKeyViolation), db.transaction():
                db.execute("INSERT INTO demo.orders(order_id,account_id) VALUES ('VERIFY','SYN-001')")
                db.execute("INSERT INTO finance.refunds VALUES ('VERIFY','NO-SUCH-ORDER',1,'pending',NULL,true)")
            self.assertIsNone(db.execute("SELECT 1 FROM demo.orders WHERE order_id='VERIFY'").fetchone())

    # All group roles may read their own tables but cannot modify them or read other domains.
    def test_roles(self):
        with ingest.connect() as db:
            roles = db.execute("""SELECT rolname FROM pg_roles WHERE left(rolname,5)='team_' AND NOT rolcanlogin""").fetchall()
            self.assertEqual(len(roles), 14)
            for (role,) in roles:
                self.assertEqual(db.execute("""SELECT count(*) FROM pg_tables WHERE schemaname IN
                    (SELECT substring(rolname from 6) FROM pg_roles WHERE left(rolname,5)='team_')
                    AND (has_table_privilege(%s,schemaname||'.'||tablename,'SELECT') <> (schemaname=%s)
                      OR has_table_privilege(%s,schemaname||'.'||tablename,'INSERT,UPDATE,DELETE')
                      OR has_table_privilege(current_user,schemaname||'.'||tablename,'UPDATE,DELETE'))""",
                      (role, role[5:], role)).fetchone()[0], 0)

    # Reconcile projected local commerce tables, including intentionally repeated global references.
    @unittest.skipUnless(os.getenv("AEGIS_LOCAL_FEEDS") == "1", "Local extracts disabled")
    def test_market(self):
        with ingest.connect() as db:
            self.assertEqual(db.execute("SELECT count(*),count(DISTINCT order_group) FROM market.global_sales")
                             .fetchone(), (1000123,991930))
            self.assertEqual(db.execute("SELECT count(*),count(DISTINCT buyer_key) FROM market.purchases")
                             .fetchone(), (102771,3900))
            self.assertEqual(db.execute("SELECT count(*),sum(item_rows) FROM market.indo_orders")
                             .fetchone(), (226,420))
            self.assertEqual(db.execute("SELECT count(*) FROM market.indo_items").fetchone()[0], 420)
            self.assertEqual(db.execute("""SELECT count(*) FROM market.practice
                             WHERE synthetic AND known_user AND known_product""").fetchone()[0], 30000)

    # Compare full source totals with compact groups. No IDs or clinical data are needed.
    @unittest.skipUnless(os.getenv("AEGIS_LOCAL_FEEDS") == "1", "Local extracts disabled")
    def test_local_totals(self):
        with ingest.connect() as db:
            self.assertEqual(db.execute("""SELECT count(*),sum(item_rows),sum(training_rows),sum(reorders)
                             FROM grocery.products""").fetchone(), (49688,33819106,1384617,19955360))
            self.assertEqual(db.execute("SELECT sum(source_rows) FROM grocery.order_groups").fetchone()[0],3421083)
            self.assertEqual(db.execute("""SELECT sum(source_rows),sum(source_rows) FILTER (WHERE pickup_day IS NULL)
                             FROM mobility.trips""").fetchone(), (4090836,14))
            self.assertEqual(db.execute("""SELECT sum(source_rows) FILTER (WHERE kind='inpatient'),
                sum(source_rows) FILTER (WHERE kind='outpatient'),sum(source_rows) FILTER (WHERE kind='beneficiary'),
                sum(source_rows) FILTER (WHERE kind LIKE 'daily%'),
                sum(source_rows) FILTER (WHERE period='unknown') FROM claims.monthly WHERE synthetic""")
                .fetchone(), (66773,790790,343644,3000,11325))
            self.assertEqual(db.execute("""SELECT column_name FROM information_schema.columns
                             WHERE table_schema='claims' ORDER BY ordinal_position""").fetchall(),
                             [(n,) for n in ("kind","period","source_rows","amount","missing_amount","synthetic")])

    # Fetch every archived byte stream by audit key, then check the Phase 2 bucket is inaccessible.
    def test_archive(self):
        client = ingest.archive()
        with ingest.connect() as db:
            items = db.execute("SELECT object_key,sha256 FROM ingest.files UNION SELECT archive_key,sha256 FROM ops.lineage").fetchall()
            self.assertGreaterEqual(len(items), 6)
            for key, digest in items:
                ingest.read_object(client, {"key": key, "file": key, "sha256": digest})
        with self.assertRaises(ClientError) as denied:
            client.list_objects_v2(Bucket="aegis-checks")
        self.assertEqual(denied.exception.response["ResponseMetadata"]["HTTPStatusCode"], 403)

    # Run a genuine mixed-type COPY and roll back the entire test, including the quality ticket.
    def test_mixed_rows(self):
        item={"file":"test.csv","sha256":"0"*64,"targets":["market.practice"]}
        content=(b"line_no,buyer_key,category,amount,time_ms,known_user,known_product\n"
                 b"-10,2,fixture,4.25,1,true,true\n-11,2,fixture,private-invalid,2,true,true\n"
                 b"-12,2,fixture,7.50,3,true,true\n")
        with ingest.connect() as db, db.transaction(force_rollback=True):
            audit=operations.Audit(db,"practice_daily","test_rollback",1,"load_and_validate")
            audit.args={"max_rejects":2}
            self.assertEqual(operations.load_csv(db,audit,item,content),2)
            self.assertEqual(operations.load_csv(db,audit,item,content),0)
            issue=db.execute("SELECT record_no,field_name,reason FROM ops.quarantine WHERE attempt_id=%s",
                             (audit.id,)).fetchall()
            self.assertEqual(len(issue),1)
            self.assertEqual(issue[0][:2],(3,"amount"))
            self.assertNotIn("private",issue[0][2])
            with self.assertRaises(operations.PolicyError), db.transaction():
                operations.load_csv(db,audit,item,content)
            audit.report("failed","Invalid test record","PolicyError")
            self.assertEqual(db.execute("SELECT status,stage FROM ops.latest WHERE attempt_id=%s",
                                       (audit.id,)).fetchone(),("failed","load_and_validate"))

    # Confirm that the normal query account sees age bands and cannot read the separate table.
    def test_control_permissions(self):
        with ingest.connect() as db:
            self.assertEqual(db.execute("""SELECT count(*),count(daily_utc) FROM ops.dag_control""").fetchone(),
                             (2*len(DATASETS),len(DATASETS)))
            self.assertEqual(db.execute("""SELECT has_schema_privilege('aegis_reader','privacy','usage'),
                has_column_privilege('aegis_reader','ops.dag_control','enabled','update'),
                has_column_privilege('aegis_operator','ops.dag_control','enabled','update'),
                has_column_privilege('aegis_ingest','ops.dag_control','enabled','update')""").fetchone(),
                (False,False,True,False))
            if os.getenv("AEGIS_INCLUDE_INDIA")=="1":
                self.assertEqual(db.execute("""SELECT count(*) FROM crm.india_age_groups
                                  WHERE age_group IS NOT NULL""").fetchone()[0],40000)

    # A replay may reuse an identical archive but cannot silently replace an existing dated file.
    def test_revision_conflict(self):
        with ingest.connect() as db, db.transaction(force_rollback=True):
            audit=operations.Audit(db,"practice_daily","test_revision",1,"load_and_validate")
            item={"file":"deltas/practice/2025-01-01/market.practice.csv","sha256":"0"*64}
            operations.mark(db,audit,item)
            self.assertFalse(operations.pending(db,audit,item))
            with self.assertRaises(operations.PolicyError):
                operations.pending(db,audit,dict(item,sha256="1"*64))

    # Query the native Airflow 3 API using the existing local account. Never print the token.
    def test_airflow_history(self):
        base = "http://127.0.0.1:8080"
        auth = json.loads(Path("/opt/airflow/simple_auth_manager_passwords.json.generated").read_text())
        req = urllib.request.Request(base+"/auth/token", headers={"Content-Type":"application/json"},
                    data=json.dumps({"username":"admin", "password":auth["admin"]}).encode())
        with urllib.request.urlopen(req, timeout=15) as stream:
            token = json.load(stream)["access_token"]

        # Restrict these authenticated calls to this DAG on the container loopback.
        def query(path):
            url = base + path
            req = urllib.request.Request(url, headers={"Authorization":"Bearer " + token})
            with urllib.request.urlopen(req, timeout=15) as stream:
                return json.load(stream)

        dags=query("/api/v2/dags?limit=100")["dags"]
        registered={row["dag_id"] for row in dags}
        expected={name+"_"+mode for name in DATASETS for mode in ("daily","full")}
        self.assertFalse(expected-registered)
        with ingest.connect() as db:
            for name in DATASETS:
                if available(name):
                    self.assertTrue(db.execute("""SELECT 1 FROM ops.run_log WHERE dag_id=%s
                         AND stage='load_and_validate' AND status IN ('success','with_rejects')""",
                         (name+"_daily",)).fetchone(),name)
        if os.getenv("VERIFY_RETRY")=="1":
            with sqlite3.connect("file:/opt/airflow/airflow.db?mode=ro",uri=True) as db:
                recovered=db.execute("""SELECT 1 FROM task_instance WHERE state='success'
                       AND try_number>1 AND (run_id='retry_probe_phase3' OR dag_id LIKE '%_daily')""").fetchone()
                self.assertIsNotNone(recovered,"No recovered attempt in Airflow history")


if __name__ == "__main__":
    unittest.main(verbosity=2)
