"""Build private, reproducible extracts on Windows. No source directories are mounted in Airflow."""
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "artifacts/phase3"
sys.path.insert(0, str(ROOT / "tools"))
import duckdb

PRACTICE = Path("D:/data_analysis_prac")
GROCERY = Path("D:/instacart/archive")
CLAIMS = Path("D:/healthcare-claims-data-platform/data")
TAXI = Path("D:/NYC_TAXI/yellow_tripdata_2026-05.parquet")


# Restrict zip reads to known members. Use temporary private files and discard them on exit.
def member(folder, archive, name):
    with zipfile.ZipFile(PRACTICE / archive) as z:
        if z.getinfo(name).file_size > 20000000:
            raise ValueError("Unexpected archive member size")
        (folder / name).write_bytes(z.read(name))
    return folder / name


# Quote a fixed local path for DuckDB. All CSV fields are initially text to preserve source IDs.
def csv(path, delimiter=","):
    value = path.as_posix().replace("'", "''")
    return f"read_csv('{value}',header=true,delim='{delimiter}',all_varchar=true)"


# Keep repeated order IDs as a group and preserve each row. No narrative or customer details.
def market(folder):
    yield "global_sales", f"""SELECT row_number() OVER () AS line_no,
        dense_rank() OVER (ORDER BY order_id) AS order_group, order_date::timestamp AS ordered_at,
        order_status,category,brand,stock_quantity::int AS stock,quantity::int AS quantity,
        total_price_usd::decimal(18,2) AS amount_usd,payment_status,shipping_method,
        delivery_status,campaign_source, support_ticket_created='Yes' AS ticket_flag
        FROM {csv(PRACTICE / 'global_ecom/ecommerce_dataset_+1m.csv')}
        ORDER BY line_no"""
    customer = member(folder,"cust.zip","EcommData_CSV.csv")
    yield "purchases", f"""SELECT row_number() OVER () AS line_no,
        dense_rank() OVER (ORDER BY "Customer ID") AS buyer_key,
        strptime("Purchase Date",'%d.%m.%Y')::date AS purchased_on,category,
        replace("Purchase Amount (USD)",',','.')::decimal(18,2) AS amount_usd, "Subscription Status" AS subscription,
        "Shipping Type" AS shipping, "Promo Code Used" AS promotion, churn
        FROM {csv(customer,';')} ORDER BY line_no"""
    orders, details, products, customers = [csv(member(folder,"indo.zip",n+".csv"))
                                          for n in ("orders","detil_order","produk","pelanggan")]
    yield "indo_orders", f"""SELECT dense_rank() OVER (ORDER BY o.order_id) AS order_key,
        dense_rank() OVER (ORDER BY c.pelanggan_id) AS buyer_key, tanggal::date AS ordered_on,
        total::decimal(18,2) AS amount, status,
        (SELECT count(*) FROM {details} d WHERE d.order_id=o.order_id) AS item_rows
        FROM {orders} o LEFT JOIN {customers} c USING(pelanggan_id) ORDER BY order_key"""
    yield "indo_items", f"""SELECT row_number() OVER (ORDER BY detil_id) AS line_no,
        (SELECT order_key FROM (SELECT order_id,dense_rank() OVER (ORDER BY order_id) AS order_key FROM {orders}) k WHERE k.order_id=d.order_id) AS order_key,
        kategori AS category,jumlah::int AS quantity,subtotal::decimal(18,2) AS subtotal
        FROM {details} d LEFT JOIN {products} p USING(produk_id) ORDER BY line_no"""
    t,p,u = [csv(PRACTICE / "synthetic" / (name+".csv")) for name in ("transactions","products","users")]
    yield "practice", f"""SELECT row_number() OVER (ORDER BY transaction_id) AS line_no,
        dense_rank() OVER (ORDER BY u.user_id) AS buyer_key, category,
        amount::decimal(18,2) AS amount,transaction_date::bigint AS time_ms,
        u.user_id IS NOT NULL AS known_user,p.product_id IS NOT NULL AS known_product
        FROM {t} t LEFT JOIN {p} p USING(product_id) LEFT JOIN {u} u USING(user_id) ORDER BY line_no"""


# Preserve all catalog products and separate prior/train item counts. Held-out baskets have no items.
def grocery(folder):
    products,aisles,depts,orders = [csv(GROCERY/(n+".csv")) for n in ("products","aisles","departments","orders")]
    yield "products", f"""WITH counts AS (
        SELECT product_id, count(*) AS item_rows, sum(reordered::int) AS reorders,
        count(*) FILTER (WHERE filename LIKE '%__train.csv') AS training_rows
        FROM read_csv(['{GROCERY.as_posix()}/order_products__prior.csv','{GROCERY.as_posix()}/order_products__train.csv'],header=true,filename=true,
                      columns={{'order_id':'INTEGER','product_id':'INTEGER','position':'INTEGER','reordered':'INTEGER'}})
        GROUP BY product_id)
        SELECT p.product_id::int AS product_key,product_name,aisle,department,
        coalesce(item_rows,0) AS item_rows, coalesce(reorders,0) AS reorders,
        coalesce(training_rows,0) AS training_rows
        FROM {products} p LEFT JOIN {aisles} USING(aisle_id) LEFT JOIN {depts} USING(department_id)
        LEFT JOIN counts c ON c.product_id=p.product_id::int ORDER BY product_key"""
    yield "order_groups", f"""SELECT eval_set,order_dow::int AS weekday_no, order_hour_of_day::int AS hour_no,
        order_number::int AS sequence_no,count(*) AS source_rows
        FROM {orders} GROUP BY ALL ORDER BY ALL"""


# Keep only aggregate synthetic counts and amounts, never beneficiary or clinical fields.
def claims(folder):
    external = CLAIMS / 'external/cms_synpuf/sample_1'
    feeds = []
    for year in (2008,2009,2010):
        name = external / f"DE1_0_{year}_Beneficiary_Summary_File_Sample_1.csv"
        feeds.append(f"SELECT 'beneficiary' AS kind,'{year}' AS period,count(*) AS source_rows,NULL AS amount,0 AS missing_amount FROM {csv(name)}")
    for kind in ("Inpatient","Outpatient"):
        name = external / f"DE1_0_2008_to_2010_{kind}_Claims_Sample_1.csv"
        for file in [name,*sorted((CLAIMS / "landing/daily_claims").glob("daily_"+kind.lower()+"_claims_*.csv"))]:
            source = kind.lower() if file==name else file.stem
            feeds.append(f"""SELECT '{source}' AS kind,
                coalesce(strftime(try_strptime(CLM_FROM_DT,['%Y%m%d','%Y-%m-%d']),'%Y-%m'),'unknown') AS period,
                count(*) AS source_rows, sum(try_cast(CLM_PMT_AMT AS decimal(18,2))) AS amount,
                count(*) FILTER (WHERE try_cast(CLM_PMT_AMT AS decimal(18,2)) IS NULL) AS missing_amount
                FROM {csv(file)} GROUP BY ALL""")
    yield "monthly", " UNION ALL ".join(feeds) + " ORDER BY kind,period"


# Use the Parquet file once. Keep out-of-month pickup dates visible as an explicit exception group.
def mobility(folder):
    yield "trips", f"""SELECT CASE WHEN tpep_pickup_datetime >= DATE '2026-05-01'
        AND tpep_pickup_datetime < DATE '2026-06-01' THEN tpep_pickup_datetime::date END AS pickup_day,
        hour(tpep_pickup_datetime) AS pickup_hour,PULocationID AS pickup_zone, payment_type,
        count(*) AS source_rows, sum(trip_distance::decimal(18,3)) AS miles,
        sum(total_amount::decimal(18,2)) AS amount_usd
        FROM read_parquet('{TAXI.as_posix()}') GROUP BY ALL ORDER BY ALL"""


# Export stable CSV files one domain at a time. A second invocation verifies the cached bytes.
def prepare():
    if duckdb.__version__ != "1.4.4":
        raise RuntimeError("Use the pinned local DuckDB version")
    incoming = ROOT / "incoming"
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        folder = Path(temp)
        with duckdb.connect(config={"memory_limit":"600MB","threads":2,"temp_directory":str(folder/"spill")}) as db:
            for extract in (claims,mobility,grocery,market):
                domain = extract.__name__
                target = incoming / domain
                if target.exists():
                    verify(target)
                    continue
                stage = folder / domain
                stage.mkdir()
                manifest = {}
                for name, query in extract(folder):
                    path = stage / (name+".csv")
                    count = db.execute(f"COPY ({query}) TO '{path.as_posix()}' (FORMAT CSV, HEADER)").fetchone()[0]
                    if not count:
                        raise ValueError("Empty extract")
                    print(domain,name,count,flush=True)
                    manifest[name] = {"rows":count, "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
                (stage/"manifest.json").write_text(json.dumps(manifest,sort_keys=True),encoding="utf8")
                stage.rename(target)


# Do not refresh a previous snapshot silently if source files have changed.
def verify(target):
    for name, item in json.loads((target/"manifest.json").read_text()).items():
        if hashlib.sha256((target/(name+".csv")).read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError("Changed extract")
    print("Verified cached",target.name,flush=True)


if __name__ == "__main__":
    prepare()
