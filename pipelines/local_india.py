"""Optional host-side projection. The original customer and sales files never enter Docker."""
import csv
import hashlib
import json
import pathlib
import tempfile
from datetime import date
from decimal import Decimal, InvalidOperation

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIELDS = {
    "customers": ("Customer_ID", "Customer_Tier"),
    "products": ("Product_ID", "Category", "Brand", "Selling_Price", "Stock_Quantity"),
    "sales": ("Order_ID", "Customer_ID", "Product_ID", "Order_Date", "Delivery_Date",
              "Quantity", "Unit_Price", "Total_Amount", "Payment_Mode", "Order_Status"),
}


# Generate source-local surrogate IDs and reject unknown references without logging the input.
def project(source, dest):
    references = {"Customer_ID": {}, "Product_ID": {}, "Order_ID": {}}
    manifest = {}
    for name, columns in FIELDS.items():
        target = dest / (name + ".csv")
        with (source / target.name).open(encoding="utf-8-sig", newline="") as src, \
                target.open("x", encoding="utf8", newline="") as out:
            reader = csv.DictReader(src)
            if not set(columns).issubset(reader.fieldnames or []):
                raise ValueError(f"Missing required {name} fields")
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(columns)
            count = 0
            for row in reader:
                count += 1
                key = columns[0]
                if not row[key] or row[key] in references[key]:
                    raise ValueError(f"Missing or duplicate {name} key on row {count}")
                references[key][row[key]] = count
                result = []
                for field in columns:
                    value = row[field]
                    if field in references:
                        if value not in references[field]:
                            raise ValueError(f"Broken {field} link on row {count}")
                        value = references[field][value]
                    elif field.endswith("_Date") or field in {"Quantity", "Stock_Quantity","Unit_Price",
                                                              "Total_Amount","Selling_Price"}:
                        # Carry a non-sensitive marker to the SQL row validator instead of aborting this file.
                        try:
                            if field.endswith("_Date"):
                                value = date.fromisoformat(value)
                            elif field in {"Quantity","Stock_Quantity"}:
                                value = int(value)
                            else:
                                value = Decimal(value)
                                if not value.is_finite():
                                    raise ValueError
                        except (ValueError, InvalidOperation, TypeError):
                            value = "INVALID"
                    if value is None or value == "":
                        raise ValueError(f"Missing {field} on row {count}")
                    result.append(value)
                writer.writerow(result)
        manifest[name] = {"rows": count, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    return manifest


# Compute completed years without exporting a birthday or exact age.
def age_group(raw, as_of):
    try:
        born = date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    age = as_of.year - born.year - ((as_of.month, as_of.day) < (born.month, born.day))
    if not 0 <= age <= 120:
        return None
    for upper, label in [(18,"under 18"),(25,"18-24"),(35,"25-34"),(45,"35-44"),
                         (55,"45-54"),(65,"55-64"),(121,"65+")]:
        if age < upper:
            return label


# The position key matches the verified customer projection. No original characters are retained.
def masks(source, target, as_of):
    target.mkdir(exist_ok=True)
    csv_path = target / "masks.csv"
    with (source/"customers.csv").open(encoding="utf-8-sig", newline="") as stream, \
            csv_path.open("w", encoding="utf8", newline="") as out:
        reader = csv.DictReader(stream)
        if "Date_of_Birth" not in reader.fieldnames:
            raise ValueError("Missing birthday column")
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["customer_key","as_of","age_group","name_mask","email_mask","phone_mask","birth_mask"])
        for n, row in enumerate(reader, 1):
            group = age_group(row["Date_of_Birth"], as_of)
            writer.writerow([n, as_of, group or "INVALID", "***","***@***","***","****-**-**"])
    info = {"masks":{"sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),"rows":n}}
    (target/"manifest.json").write_text(json.dumps(info),encoding="utf8")


# Publish one fixed bundle atomically. A changed source needs review before a replacement.
def prepare(source):
    incoming = ROOT / "artifacts/phase3/incoming"
    folder = incoming / "india"
    with tempfile.TemporaryDirectory(dir=incoming) as temp:
        staging = pathlib.Path(temp) / "india"
        staging.mkdir()
        data = project(source, staging)
        (staging / "manifest.json").write_text(json.dumps(data, sort_keys=True), encoding="utf8")
        if folder.exists():
            if any((folder / p.name).read_bytes() != p.read_bytes() for p in staging.iterdir()):
                raise ValueError("Local snapshot changed. Retain the old revision and review before loading.")
        else:
            staging.rename(folder)
        prepared = pathlib.Path(temp) / "india_masks"
        masks(source, prepared, date.today())
        dest = incoming / "india_masks"
        dest.mkdir(exist_ok=True)
        for name in ("masks.csv","manifest.json"):
            (prepared/name).replace(dest/name)
    print("Verified local projection", {k: v["rows"] for k, v in data.items()})


if __name__ == "__main__":
    prepare(pathlib.Path("D:/data_analysis_prac/indian_ecom"))
