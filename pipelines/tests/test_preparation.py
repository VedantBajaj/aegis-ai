"""Windows-only extract checks with anonymous temporary files. No production writes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_domains import csv, duckdb, projected, vetted


class HostPreparationTests(unittest.TestCase):
    # A malformed claim must leave a locator, not the original value or identifier.
    def test_claim(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as db:
            path=Path(folder)/"daily_inpatient_claims_test.csv"
            path.write_text("CLM_FROM_DT,CLM_PMT_AMT\n20080304,20\n2026-01-02,private-invalid\n,5\n")
            relation=vetted(db,path,csv(path),path.parent)
            self.assertEqual(db.execute("SELECT count(*) FROM "+relation).fetchone()[0],2)
            report=(path.parent/"issues.jsonl").read_text()
            self.assertNotIn("private",report)
            self.assertEqual(json.loads(report)[2:],[3,"CLM_PMT_AMT"])

    # A bad quantity must not erase the valid items in a large basket source.
    def test_basket(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as db:
            path=Path(folder)/"order_products__train.csv"
            path.write_text("order_id,product_id,add_to_cart_order,reordered\n1,2,1,1\n1,3,2,oops\n")
            relation=vetted(db,path,csv(path),path.parent)
            self.assertEqual(db.execute("SELECT count(*) FROM "+relation).fetchone()[0],1)
            self.assertEqual(json.loads((path.parent/"issues.jsonl").read_text())[2:],[3,"reordered"])

    # Unaggregated invalid values travel only as an INVALID marker to PostgreSQL.
    def test_marker(self):
        with duckdb.connect() as db:
            expr=projected("v","decimal(18,2)")
            result=db.execute(f"SELECT {expr} FROM (VALUES ('4.2'),('private-invalid')) t(v)").fetchall()
            self.assertEqual(result,[("4.20",),("INVALID",)])


if __name__=="__main__":
    unittest.main(verbosity=2)
