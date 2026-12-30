"""Offline regression tests. No personal information or database required."""
import csv
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pipelines"), str(ROOT / "pipelines/setup")]
from column_rules import RULES, validate, walk
from registry import DATASETS


class LineageTests(unittest.TestCase):
    # A renamed or retyped business field needs a matching rule before publication.
    def test_schema_guard(self):
        fields = {k: v["data_type"] for k, v in RULES.items() if v["status"] == "implemented"}
        validate(DATASETS, fields)
        self.assertEqual(set(DATASETS), {v["dataset"] for v in RULES.values() if v["status"] == "proposed"})
        for change in ({"new.table.field": "date"}, {"finance.refunds.amount_usd": "integer"}):
            with self.assertRaisesRegex(ValueError, "Schema drift"):
                validate(DATASETS, fields | change)

    # Avoid a silently incomplete answer when the same input feeds several branches.
    def test_graph(self):
        fields = [s["target"] for _, s in walk("analytics.india.delivered_aov")]
        self.assertEqual(fields.count("ecommerce.india_sales.order_status"), 2)
        self.assertIn("ecommerce.india_sales.total_amount", fields)
        parents = {s["target"] for _, s in walk("analytics.india.customers_by_band")}
        self.assertIn("privacy.india_masks.as_of", parents)
        self.assertIn("privacy.india_masks.age_group", parents)
        self.assertNotIn("privacy.india_masks.birth_mask", parents)

    # Reject cycles, dangling references and accidental dependencies on unbuilt models.
    def test_invalid_graph(self):
        for parent in ("x", "missing", "draft"):
            rules = {"x": dict(status="implemented", parents=[parent]),
                     "draft": dict(status="proposed", parents=[])}
            with self.assertRaises(ValueError):
                list(walk("x", rules))

    # Original headers can differ from both the field name and raw input. Check cached files if present.
    def test_prepared_headers(self):
        for spec in RULES.values():
            path = ROOT / "artifacts/phase3/incoming" / spec["archive"]
            if "/" in spec["archive"] and path.is_file() and spec["prepared"] != "SQL default":
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    self.assertIn(spec["prepared"], next(csv.reader(stream)))

    # A bad discount, changed projection or missing database row must independently fail the audit.
    def test_reconciliation(self):
        spec = importlib.util.spec_from_file_location("totals", ROOT / "scripts/check-india-totals.py")
        totals = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(totals)
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            totals.SOURCE = Path(tmp) / "raw.csv"
            totals.PREPARED = Path(tmp) / "prepared.csv"
            for discount, amount, rows, valid in [(1, 7, [["1","2","3","7"]], True),
                    (2, 7, [["1","2","3","7"]], False), (1, 9, [["1","2","3","9"]], False),
                    (1, 7, [], False)]:
                totals.SOURCE.write_text("Quantity,Unit_Price,Order_Value,Shipping_Cost,Coupon_Discount,Total_Amount\n"
                                         f"2,3,6,2,{discount},7\n")
                totals.PREPARED.write_text(f"Order_ID,Quantity,Unit_Price,Total_Amount\n1,2,3,{amount}\n")
                digest = totals.hashlib.sha256(totals.PREPARED.read_bytes()).hexdigest()
                with patch.object(totals, "query", side_effect=[[[digest]], rows]):
                    if valid:
                        totals.check()
                    else:
                        with self.assertRaises(SystemExit):
                            totals.check()


if __name__ == "__main__":
    unittest.main()
