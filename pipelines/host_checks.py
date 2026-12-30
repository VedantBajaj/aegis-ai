"""Validate columns before aggregation. Save safe pointers to bad rows without copying PII."""
import hashlib
import json
from pathlib import Path


# Use only static column names and types declared here. Unknown dates and genuinely missing
# payments on historical claims remain explicit exceptions rather than fabricated measurements.
def checks(name):
    if name.startswith("order_products__"):
        return dict.fromkeys(("order_id","product_id","add_to_cart_order","reordered"),"INTEGER")
    if name=="orders.csv":
        return dict.fromkeys(("order_dow","order_hour_of_day","order_number"),"INTEGER")
    if name=="products.csv":
        return {"product_id":"INTEGER"}
    if "Claims" in name or name.startswith("daily_"):
        return {"CLM_FROM_DT":"date_formats","CLM_PMT_AMT":"DECIMAL(18,2)"}
    return {}


# Produce a filtered relation only when malformed input exists. Row numbers include the header.
def vetted(db, path, relation, output):
    fields=checks(path.name)
    if not fields:
        return relation
    tests=[]
    for column, kind in fields.items():
        cast=(f"try_strptime({column},['%Y%m%d','%Y-%m-%d'])" if kind=="date_formats"
              else f"try_cast({column} AS {kind})")
        required="" if column.startswith("CLM_") else f"{column} IS NULL OR "
        tests.append(f"WHEN {required}({column} IS NOT NULL AND {cast} IS NULL) THEN '{column}'")
    case="CASE "+" ".join(tests)+" END"
    numbered=f"(SELECT *,row_number() OVER ()+1 AS _source_record FROM {relation})"
    bad=db.execute(f"SELECT _source_record,{case} AS field FROM {numbered} WHERE ({case}) IS NOT NULL").fetchmany(10001)
    if not bad:
        return relation
    if len(bad)>10000:
        raise ValueError("Source has more than 10000 type issues. Review the file before retrying.")
    with path.open("rb") as stream:
        digest=hashlib.file_digest(stream,"sha256").hexdigest()
    with (output/"issues.jsonl").open("a",encoding="utf8") as stream:
        for number, column in bad:
            stream.write(json.dumps([path.name,digest,number,column])+"\n")
    return f"(SELECT * FROM {relation} WHERE ({case}) IS NULL)"


# Preserve invalid fields as a fixed marker for the row-level PostgreSQL quarantine path.
def projected(expression, kind):
    return f"coalesce(cast(try_cast({expression} AS {kind}) AS VARCHAR),'INVALID')"
