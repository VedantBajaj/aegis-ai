"""Private local feeds. Only these preselected table names can reach COPY."""
import json

from ingest import BASE, archive, commit_batch, read_object, save_object

TABLES = {
    "market": ("global_sales", "purchases", "indo_orders", "indo_items", "practice"),
    "grocery": ("products", "order_groups"),
    "claims": ("monthly",),
    "mobility": ("trips",),
}


# Fail closed if a projected CSV changes layout. Match SQL column order before bulk loading.
def copy_csv(db, target, payload, rows):
    columns = [r[0] for r in db.execute("""SELECT column_name FROM information_schema.columns
             WHERE table_schema=%s AND table_name=%s AND column_name <> 'synthetic'
             ORDER BY ordinal_position""", tuple(target.split(".")))]
    if not columns or payload.partition(b"\n")[0].strip().decode().lower().split(",") != columns:
        raise ValueError("Unexpected projected columns for " + target)
    with db.cursor() as cursor:
        with cursor.copy(f"COPY {target} ({','.join(columns)}) FROM STDIN WITH (FORMAT CSV, HEADER)") as stream:
            for i in range(0, len(payload), 1024*1024):
                stream.write(payload[i:i+1024*1024])
        if cursor.rowcount != rows or rows <= 0:
            raise ValueError("Row count mismatch")
    return rows


# Each domain has its own manifest, archived files, database transaction and task history.
def load_domain(domain, run_id):
    names = TABLES[domain]
    bundle = BASE / domain
    manifest = json.loads((bundle / "manifest.json").read_text())
    if set(manifest) != set(names):
        raise ValueError("Unexpected local tables")
    client = archive()
    files = []
    for name in names:
        filename = name + ".csv"
        item = {**manifest[name], "file": domain + "/" + filename,
                "doi": "local " + domain + " projection v1", "license": "Local use only"}
        files.append(save_object(client, (bundle / filename).read_bytes(), item))

    # Load parent tables first. Never trust a table name supplied by an input file.
    def write(db):
        return {name: copy_csv(db, domain+"."+name, read_object(client, item), item["rows"])
                for name, item in zip(names, files, strict=True)}

    return commit_batch(domain, files, run_id, write)
