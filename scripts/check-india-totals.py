"""Read-only reconciliation of local Indian sales. Never print source identifiers or raw rows."""
import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
from itertools import zip_longest
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("D:/data_analysis_prac/indian_ecom/sales.csv")
PREPARED = ROOT / "artifacts/phase3/incoming/india/sales.csv"


# Query only remapped keys and financial components over the existing Docker socket.
def query(sql):
    result = subprocess.run(["docker", "exec", "aegis-storage-postgres-1", "psql", "-X",
                             "-U", "aegis_reader", "-d", "aegis", "-v", "ON_ERROR_STOP=1",
                             "-c", f"COPY ({sql}) TO STDOUT WITH CSV"], capture_output=True, check=True)
    return csv.reader(io.StringIO(result.stdout.decode("utf8")))


# Compare decimals at every boundary. A missing database row must not shift the following rows.
def check(key=None):
    with PREPARED.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    receipts = query("""SELECT sha256 FROM ops.loaded WHERE dataset='india_sales'
                        AND source_file='india/sales.csv'""")
    if [digest] not in receipts:
        raise SystemExit("Prepared file has no matching committed checksum. Check ops.loaded.")
    stored = {int(row[0]): tuple(map(Decimal, row[1:])) for row in query(
        "SELECT order_key,quantity,unit_price,total_amount FROM ecommerce.india_sales")}
    counts = Counter()
    examples = {}
    with SOURCE.open(encoding="utf-8-sig", newline="") as raw, PREPARED.open(encoding="utf8", newline="") as csv_file:
        pairs = zip_longest(csv.DictReader(raw), csv.DictReader(csv_file))
        for n, (source, staged) in enumerate(pairs, 1):
            if key is not None and n != key:
                continue
            counts["checked"] += 1
            try:
                if source is None or staged is None or int(staged["Order_ID"]) != n:
                    raise ValueError
                q, unit, value, shipping, discount, total = (Decimal(source[k]) for k in
                    ("Quantity", "Unit_Price", "Order_Value", "Shipping_Cost", "Coupon_Discount", "Total_Amount"))
                projected = tuple(Decimal(staged[k]) for k in ("Quantity", "Unit_Price", "Total_Amount"))
                checks = {"order_value": q * unit == value, "source_total": value + shipping - discount == total,
                          "projection": (q, unit, total) == projected, "database": projected == stored.get(n)}
                counts["different_from_merchandise"] += (q * unit != total)
                if key is not None:
                    print(f"Key {n}: {q} x {unit} = {q*unit}, shipping {shipping}, discount {discount}, "
                          f"source {total}, prepared {projected[2]}, stored {stored[n][2] if n in stored else 'missing'}")
            except (ValueError, InvalidOperation, KeyError, TypeError):
                checks = {"missing_or_invalid_input": False}
            for label, ok in checks.items():
                if not ok:
                    counts[label] += 1
                    examples.setdefault(label, n)
            if key is not None:
                break
    if not counts["checked"]:
        raise SystemExit("Key outside the prepared baseline.")
    print(f"Checksum matched. Checked {counts['checked']} orders. "
          f"Total differs from merchandise alone on {counts['different_from_merchandise']}.")
    if examples:
        for label, n in examples.items():
            print(f"{label}: {counts[label]} discrepancies, first remapped key {n}")
        raise SystemExit(1)
    print("No formula, projection or stored-value discrepancies for the checked baseline keys.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--order-key", type=int, help="One position in the original baseline, starting at 1")
    check(parser.parse_args().order_key)
