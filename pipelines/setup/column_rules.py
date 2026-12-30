"""Reviewed field definitions. No business values are used to build this catalog."""
import hashlib
import json

RULES = {}
# Short type names keep the definitions readable. The installer compares every live field to SQL.
TYPES = dict(t="text", i="integer", n="numeric", d="date", b="boolean", l="bigint",
             ts="timestamp without time zone", tz="timestamp with time zone")


# Declare each relation once. Explicit inputs distinguish values from lookup and filter dependencies.
def table(dataset, name, grain, source, archive, code, fields, context=""):
    for index, field in enumerate(fields):
        col, kind, raw, formula, *deps = field
        target = name+"."+col
        if target in RULES:
            raise ValueError("Duplicate lineage for "+target)
        prepared = col
        if col == "synthetic":
            prepared = "SQL default"
        elif archive.startswith("india/") or (dataset == "purchases" and col in ("category", "churn")):
            prepared = raw
        elif dataset == "demo":
            prepared = f"rows.{name.split('.')[1]}[*][{index}]"
        elif not archive:
            prepared = "No file"
        elif dataset in ("online", "pos", "wholesale"):
            prepared = "Original file"
        RULES[target] = dict(prepared=prepared, dataset=dataset, target=target, data_type=TYPES[kind], grain=grain,
            source=source, inputs=raw, archive=archive, code=code, formula=formula,
            parents=deps, context=context, status="implemented")


# Direct fields still record the source name, target type and parsing operation.
def direct(name, kind, source=None):
    return (name,kind,source or name,"Copy as "+TYPES[kind]+". No aggregation.")


# The synthetic flag is enforced by the destination DDL, not supplied by the CSV.
SYN = ("synthetic","b","SQL default","TRUE, enforced by DEFAULT and CHECK on the target.")
WEB = "Online Retail.xlsx / active sheet"
WCODE = "operations.py / web"
table("online","crm.web_customers","Distinct non-null customer",WEB,"online.zip",WCODE,[
    ("customer_id","t","CustomerID","DISTINCT CustomerID converted to text. Omit nulls.")])
table("online","catalog.web_products","Distinct SKU",WEB,"online.zip",WCODE,[
    ("stock_code","t","StockCode","DISTINCT StockCode converted to text.")])
table("online","ecommerce.invoices","One invoice",WEB,"online.zip",WCODE,[
    direct("invoice","t","InvoiceNo"),direct("customer_id","t","CustomerID"),
    ("cancelled","b","InvoiceNo","UPPER(LEFT(InvoiceNo,1)) = 'C'. Negative quantity alone does not set this flag.")],
    "Distinct invoice and customer combinations. Preserve anonymous invoices. Join lines on invoice.")
table("online","ecommerce.lines","One worksheet line",WEB,"online.zip",WCODE,[
    ("source_row","i","Worksheet position","Count from 2, including the header."),
    direct("invoice","t","InvoiceNo"),direct("stock_code","t","StockCode"),
    direct("description","t","Description"),direct("quantity","i","Quantity"),
    direct("invoiced_at","ts","InvoiceDate"),direct("price_gbp","n","UnitPrice"),direct("country","t","Country")],
    "Preserve signed quantities and corrections. InvoiceDate has no declared time zone. UnitPrice is GBP.")
POS = "Mendeley / transactions.csv"
PCODE = "operations.py / retail and ingest.py / catalog_lookup, expand_items"
table("pos","catalog.pos_products","One catalog item","Mendeley / products.csv","products.csv",PCODE,[
    direct("product_id","i","ProductId"),direct("product_name","t","ProductName"),
    direct("variant","t","Variant"),direct("category","t","Category"),
    direct("listed_price","n","Price"),direct("description","t","Description")])
table("pos","retail.outlets","Distinct outlet",POS,"transactions.csv",PCODE,[
    ("outlet","t","Outlet","DISTINCT Outlet after item parsing succeeds.")])
table("pos","retail.receipts","One receipt",POS,"transactions.csv",PCODE,[
    direct("receipt","t","ReceiptNumber"),direct("outlet","t","Outlet"),
    ("sold_at","ts","Date, Time","Parse Date + space + Time as a timestamp."),
    direct("net","n","NetSales"),direct("tax","n","Tax"),
    ("total","n","TotalAmount","Copy reported receipt amount. Compare net + tax separately."),
    direct("payment_method","t","PaymentMethod"),direct("loyalty","b","UseLoyaltyCard")],
    "Require exact item count and known labels. Never sum a receipt amount after a one-to-many item join.")
table("pos","retail.items","One receipt and position",POS,"transactions.csv",PCODE,[
    direct("receipt","t","ReceiptNumber"),
    ("position","i","Items, TotalItem","Split Items on comma plus space. Require length = TotalItem. Number from 1."),
    ("product_id","i","Items, TotalItem","Match each label to ProductName plus optional space and parenthesized Variant. Return that ProductId.",
     "catalog.pos_products.product_name","catalog.pos_products.variant","catalog.pos_products.product_id")],
    "Reject unknown labels. An ambiguous catalog blocks the lookup. Require a stored parent receipt.")
table("wholesale","wholesale.clients","One anonymous annual profile","Wholesale customers data.csv",
      "wholesale.zip","operations.py / wholesale",[
    ("source_row","i","CSV data position","Number from 1 excluding header."),
    *[direct(k,"i",v) for k,v in zip("channel region fresh milk grocery frozen detergents_paper delicatessen".split(),
        "Channel Region Fresh Milk Grocery Frozen Detergents_Paper Delicassen".split())]],
    "Channel 1 or 2. Region 1 to 3. Category fields are annual monetary amounts in source units.")

IND = "local_india.py / project and operations.py / load_csv"
ordinal = "One-based position excluding header. Source ID must be unique and present. Row order is part of the key."
table("india_customers","crm.india_customers","One customer key","indian_ecom/customers.csv","india/customers.csv",IND,[
    ("customer_key","i","Customer_ID",ordinal), direct("tier","t","Customer_Tier")])
table("india_customers","privacy.india_masks","One customer and preparation date","indian_ecom/customers.csv",
      "india_masks/masks.csv","local_india.py / masks, age_group",[
    ("customer_key","i","Customer row position","Use the same one-based position as the tier projection.","crm.india_customers.customer_key"),
    ("as_of","d","Windows preparation date","date.today() when masks are prepared, independent of the Airflow logical day."),
    ("age_group","t","Date_of_Birth, preparation date","Completed years = year difference minus 1 if this birthday is still ahead. Bands under 18, 18-24, 25-34, 35-44, 45-54, 55-64, 65+. Invalid dates or age outside 0-120 go to quarantine.","privacy.india_masks.as_of"),
    *[(key+"_mask","t","Constant redaction for "+original,"Always "+mask+". Never reads or retains original characters for this mask.")
      for key,original,mask in [("name","Customer_Name","***"),("email","Email","***@***"),
                                ("phone","Phone","***"),("birth","Date_of_Birth","****-**-**")]]],
    "No recoverable PII is written. SQL metadata is visible to readers but direct mask rows require operator access.")
table("india_customers","crm.india_age_groups","Latest snapshot per customer","privacy.india_masks","",
      "setup/003_operations.sql / crm.india_age_groups",[
    (key,kind,"Same-named field","DISTINCT ON (customer_key) ORDER BY customer_key, as_of DESC. Select "+key+".",
     *dict.fromkeys("privacy.india_masks."+k for k in (key,"customer_key","as_of")))
    for key,kind in [("customer_key","i"),("as_of","d"),("age_group","t")]])
table("india_products","catalog.india_products","One product key","indian_ecom/products.csv","india/products.csv",IND,[
    ("product_key","i","Product_ID",ordinal),direct("category","t","Category"),direct("brand","t","Brand"),
    ("selling_price","n","Selling_Price","Finite Decimal. Supplied price, not derived from the discount."),
    ("stock_quantity","i","Stock_Quantity","Parse integer. Snapshot only.")])
table("india_products","catalog.india_brands","Distinct brand","indian_ecom/products.csv","india/products.csv",
      "operations.py / insert_rows",[
    ("brand","t","Brand","DISTINCT brand from valid staged products before inserting products. Includes staged product deltas.")])
table("india_sales","ecommerce.india_sales","One remapped order","indian_ecom/sales.csv","india/sales.csv",IND,[
    ("order_key","i","Order_ID",ordinal),
    ("customer_key","i","Customer_ID","Look up customers.csv by Customer_ID and emit its position.","crm.india_customers.customer_key"),
    ("product_key","i","Product_ID","Look up products.csv by Product_ID and emit its position.","catalog.india_products.product_key"),
    direct("ordered_on","d","Order_Date"),direct("delivery_date","d","Delivery_Date"),
    ("quantity","i","Quantity","Parse integer. Require quantity > 0."),
    ("unit_price","n","Unit_Price","Parse finite Decimal. Use the order price, not current catalog price."),
    ("total_amount","n","Total_Amount","Parse finite Decimal directly. Independent source check: Order_Value = Quantity * Unit_Price, Total_Amount = Order_Value + Shipping_Cost - Coupon_Discount. Shipping and discount stay in the host file."),
    direct("payment_mode","t","Payment_Mode"),direct("order_status","t","Order_Status")],
    "Do not combine currencies or treat every status as earned revenue. Missing source IDs stop host preparation.")

MARK = "local_domains.py / market and operations.py / load_csv"
MONEY = "Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine."
ROW = "ROW_NUMBER() OVER () in the file scan. Do not use this as a cross-revision identifier."
table("global_sales","market.global_sales","One global file row","global_ecom/ecommerce_dataset_+1m.csv",
      "market/global_sales.csv",MARK,[
    ("line_no","i","Scan position",ROW),
    ("order_group","i","order_id","DENSE_RANK ordered by order_id as text. Repeated references share one group."),
    ("ordered_at","ts","order_date","Cast to timestamp without timezone."),
    *[direct(k,"t") for k in ("order_status","category","brand")],direct("stock","i","stock_quantity"),
    direct("quantity","i"),("amount_usd","n","total_price_usd",MONEY),
    *[direct(k,"t") for k in ("payment_status","shipping_method","delivery_status","campaign_source")],
    ("ticket_flag","b","support_ticket_created","Exact comparison to 'Yes'. A missing source value remains NULL.")])
table("purchases","market.purchases","One purchase line","cust.zip / EcommData_CSV.csv","market/purchases.csv",MARK,[
    ("line_no","i","Scan position",ROW),("buyer_key","i","Customer ID","DENSE_RANK ordered by Customer ID as text."),
    ("purchased_on","d","Purchase Date","Parse day.month.year using %d.%m.%Y."),
    direct("category","t","Category"),("amount_usd","n","Purchase Amount (USD)","Replace decimal comma with dot. "+MONEY),
    direct("subscription","t","Subscription Status"),direct("shipping","t","Shipping Type"),
    direct("promotion","t","Promo Code Used"),direct("churn","t","Churn")])
table("indo","market.indo_orders","One order key","indo.zip / orders.csv","market/indo_orders.csv",MARK,[
    ("order_key","i","order_id","DENSE_RANK by order_id as text."),
    ("buyer_key","i","pelanggan_id, pelanggan.csv.pelanggan_id","LEFT JOIN pelanggan by pelanggan_id. DENSE_RANK by matched ID."),
    direct("ordered_on","d","tanggal"),("amount","n","total",MONEY),direct("status","t"),
    ("item_rows","i","order_id, detil_order.csv.order_id","Count detail rows with the same order ID. Do not sum jumlah.")])
table("indo","market.indo_items","One detail line","indo.zip / detil_order.csv","market/indo_items.csv",MARK,[
    ("line_no","i","detil_id","ROW_NUMBER ordered by detil_id as text."),
    ("order_key","i","order_id","Match orders.csv on order_id and return the same rank.","market.indo_orders.order_key"),
    ("category","t","produk_id, produk.csv.produk_id, produk.csv.kategori","LEFT JOIN produk on produk_id. Keep kategori. Target requires a match."),
    direct("quantity","i","jumlah"),("subtotal","n","subtotal",MONEY)])
table("practice","market.practice","One synthetic transaction","synthetic/transactions.csv","market/practice.csv",MARK,[
    ("line_no","i","transaction_id","ROW_NUMBER ordered by transaction_id as text."),
    ("buyer_key","i","user_id, users.user_id","DENSE_RANK by matched users.user_id."),
    ("category","t","product_id, products.category","Use the matched product category."),
    ("amount","n","amount",MONEY),direct("time_ms","l","transaction_date"),
    ("known_user","b","user_id, users.user_id","Matched users.user_id IS NOT NULL."),
    ("known_product","b","product_id, products.product_id","Matched products.product_id IS NOT NULL."),SYN],
    "LEFT JOIN products.csv on product_id and users.csv on user_id. Times are source milliseconds.")


GROC = "local_domains.py / grocery and host_checks.py / vetted"
table("grocery","grocery.products","One catalog product","Instacart / products.csv + prior and train",
      "grocery/products.csv",GROC,[
    direct("product_key","i","products.product_id"),direct("product_name","t","products.product_name"),
    ("aisle","t","products.aisle_id, aisles.aisle_id, aisles.aisle","LEFT JOIN aisles on aisle_id. Require aisle."),
    ("department","t","products.department_id, departments.department_id, departments.department","LEFT JOIN departments on department_id. Require department."),
    ("item_rows","i","prior and train product_id","COUNT(*) by integer product_id. Default 0 for no items."),
    ("reorders","i","prior and train product_id, reordered","SUM(reordered::int) by product_id. Default 0. Require 0 to item_rows."),
    ("training_rows","i","train file membership, product_id","COUNT(*) FILTER (WHERE part='train') by product_id. Default 0.")],
    "UNION ALL order_products__prior.csv and order_products__train.csv. Validate integer fields before grouping. LEFT JOIN counts to products on product_id. Exclude held-out test baskets.")
table("grocery","grocery.order_groups","One split, weekday, hour and order sequence","Instacart / orders.csv",
      "grocery/order_groups.csv",GROC,[
    direct("eval_set","t"),direct("weekday_no","i","order_dow"),direct("hour_no","i","order_hour_of_day"),
    direct("sequence_no","i","order_number"),
    ("source_rows","i","eval_set, order_dow, order_hour_of_day, order_number","COUNT(*) per combination, including test headers.")],
    "Validate numeric fields and GROUP BY all four dimensions. These are order headers, not item lines.")
table("claims","claims.monthly","One feed and period","CMS SynPUF sample_1 and daily_claims/*.csv",
      "claims/monthly.csv","local_domains.py / claims and host_checks.py / vetted",[
    ("kind","t","Filename","Use beneficiary, inpatient, outpatient or the full daily file stem."),
    ("period","t","Summary filename year or CLM_FROM_DT","Summary year from file. Claims parse YYYYMMDD or YYYY-MM-DD, then format YYYY-MM. Missing date becomes unknown."),
    ("source_rows","i","Rows, origin and CLM_FROM_DT","COUNT(*) per feed and period. Summary counts are beneficiary-year rows."),
    ("amount","n","CLM_PMT_AMT, CLM_FROM_DT, feed","SUM of non-null payments cast individually to DECIMAL(18,2). NULL for summaries or all-null groups."),
    ("missing_amount","i","CLM_PMT_AMT, CLM_FROM_DT, feed","Count null payment conversions after validation. Summary uses 0."),SYN],
    "UNION ALL grouped feeds. Current host validation excludes malformed non-null dates and amounts before aggregation. Missing values are retained. Daily and historical feeds are separate.")
table("mobility","mobility.trips","One day, hour, pickup zone and payment type","yellow_tripdata_2026-05.parquet",
      "mobility/trips.csv","local_domains.py / mobility",[
    ("pickup_day","d","tpep_pickup_datetime","Cast to date only for [2026-05-01, 2026-06-01). Otherwise NULL."),
    ("pickup_hour","i","tpep_pickup_datetime","Extract source hour even for out-of-month timestamps."),
    direct("pickup_zone","i","PULocationID"),direct("payment_type","i"),
    ("source_rows","i","All rows in group","COUNT(*) including exceptions."),
    ("miles","n","trip_distance","SUM(trip_distance::DECIMAL(18,3)). Round each input before summing."),
    ("amount_usd","n","total_amount","SUM(total_amount::DECIMAL(18,2)). Round each input before summing.")],
    "GROUP BY the first four fields. Null dimensions share a group. Exclude null days for May-only reports.")

SC = "ingest.py / scenario and operations.py / demo"
EV = "ingest.py / events and operations.py / demo"
table("demo","demo.accounts","One invented link","scenario generator","scenario.json",SC,[
    ("account_id","t","Index i = 0..23","SYN- plus i+1 padded to three digits."),
    *[(key,k,"Sample position","Use ordered key at i, first 24 in ascending order.",parent) for key,k,parent in [
        ("web_customer","t","crm.web_customers.customer_id"),("pos_receipt","t","retail.receipts.receipt"),
        ("client_row","i","wholesale.clients.source_row"),("india_order","i","ecommerce.india_sales.order_key")]],SYN],
    "Pair unrelated samples by position once. Optional India key is null if absent. The archived bridge is frozen. This is never an identity match.")
table("demo","demo.orders","One fictional order","scenario generator","scenario.json",SC,[
    ("order_id","t","orders constants","O17 and O18."),
    ("account_id","t","orders constants","O17 uses SYN-001 and O18 uses SYN-002.","demo.accounts.account_id"),SYN])
table("demo","finance.refunds","One fictional refund","scenario generator","scenario.json",SC,[
    ("refund_id","t","refunds constants","F01, F02, F03."),
    ("order_id","t","refunds constants","O17, O18, O18 respectively.","demo.orders.order_id"),
    ("amount_usd","n","refunds constants","30.00, 20.00, 10.00 respectively. No FX conversion."),
    ("state","t","refunds constants","completed, completed, pending respectively."),
    ("completed_at","tz","refunds constants","May 2 and May 31 at noon UTC in 2026, then NULL for pending."),SYN],
    "One order can have several refunds. State and completion timestamp must agree.")
table("demo","services.offerings","One fictional service","OFFERS list","scenario.json",SC,[
    ("offering","t","OFFERS[index][0]","Delivery, Installation, Extended warranty, Returns."),
    ("fee_usd","n","OFFERS[index][1]","5, 35, 20, 0 USD respectively. Listed fee only."),SYN])
key = "ISO date + hyphen + i+1 padded to three digits."
table("demo","services.bookings","One account and day","events generator","events-*.json",EV,[
    ("booking_id","t","Day, index i","Prefix B- to "+key),
    ("account_id","t","Index i","SYN- plus i+1 padded to three digits.","demo.accounts.account_id"),
    ("offering","t","Day, index i, OFFERS","OFFERS[(i + day.toordinal()) % 4][0].","services.offerings.offering"),
    ("service_day","d","as_of and lookback_days","One generated date per requested day. Full mode also replays known prior demo days."),SYN],
    "Index i runs from 0 through 23 each simulated day.")
table("demo","support.tickets","One generated case","events generator","events-*.json",EV,[
    ("ticket_id","t","Day, index i","Prefix T- to "+key),
    ("booking_id","t","Day, index i","Reference booking with same suffix.","services.bookings.booking_id"),
    ("issue","t","Day, index i, ISSUES","ISSUES[(i + day.toordinal()) % 4] in order: Late shipment, Reschedule visit, Coverage question, Missing return label."),
    ("opened_at","tz","Day, index i","At 08:00 UTC plus i % 8 hours on that day."),
    ("resolved_at","tz","Index i, generated opening time","NULL if i % 3 = 0. Else opened_at + (1 + i % 5) hours.","support.tickets.opened_at"),SYN],
    "Create case only when (floor(i / 4) + day.toordinal()) % 2 = 1. Eight resolved and four open per generated day.")

# Grouping columns are part of the calculation even when the aggregate expression omits them.
for relation, measures, dimensions in [
    ("mobility.trips", "source_rows miles amount_usd", "pickup_day pickup_hour pickup_zone payment_type"),
    ("grocery.products", "item_rows reorders training_rows", "product_key"),
    ("grocery.order_groups", "source_rows", "eval_set weekday_no hour_no sequence_no"),
    ("claims.monthly", "source_rows amount missing_amount", "kind period"),
]:
    for measure in measures.split():
        RULES[relation+"."+measure]["parents"].extend(relation+"."+dim for dim in dimensions.split())


# Proposed result fields describe business choices. Never create analytics relations here.
def proposed(dataset, name, kind, grain, formula, *parents):
    table(dataset,"analytics."+name.split(".")[0],grain,"Proposed definition","",
          "No deployed analytical model",[(name.split(".")[1],kind,"See upstream fields",formula,*parents)])
    RULES["analytics."+name]["status"]="proposed"


proposed("demo","refunds.completed_usd","n","UTC calendar month by completed_at",
         "SUM(amount_usd) for state = 'completed' AND completed_at >= start AND completed_at < next month AND synthetic IS TRUE. Count each refund once. Empty sum = 0.",
         "finance.refunds.amount_usd","finance.refunds.state","finance.refunds.completed_at","finance.refunds.synthetic","finance.refunds.refund_id")
proposed("demo","support.resolution_hours","n","One resolved ticket",
         "EXTRACT(EPOCH FROM (resolved_at - opened_at)) / 3600.0. Leave open cases NULL.",
         "support.tickets.resolved_at","support.tickets.opened_at","support.tickets.ticket_id")
proposed("demo","services.listed_fees_usd","n","Service day",
         "Join bookings to offerings on offering, once per booking. SUM(fee_usd) by service_day. This is list value, not collected revenue.",
         "services.bookings.booking_id","services.bookings.offering","services.bookings.service_day",
         "services.offerings.offering","services.offerings.fee_usd")
proposed("india_sales","india.delivered_amount","n","Order date in original units",
         "SUM(total_amount) for order_status = 'Delivered' by ordered_on, once per order_key. Use the reported total including shipping and discounts.",
         "ecommerce.india_sales.order_key","ecommerce.india_sales.ordered_on","ecommerce.india_sales.total_amount","ecommerce.india_sales.order_status")
proposed("india_sales","india.delivered_orders","i","Order date",
         "COUNT(DISTINCT order_key) for order_status = 'Delivered' by ordered_on.",
         "ecommerce.india_sales.order_key","ecommerce.india_sales.ordered_on","ecommerce.india_sales.order_status")
proposed("india_sales","india.delivered_aov","n","Order date in original units",
         "ROUND(delivered_amount / NULLIF(delivered_orders,0),2). No orders means undefined.",
         "analytics.india.delivered_amount","analytics.india.delivered_orders")
proposed("india_customers","india.customers_by_band","i","Latest available snapshot by age band",
         "COUNT(DISTINCT customer_key) grouped by age_group. Check as_of for stale bands.",
         "crm.india_age_groups.customer_key","crm.india_age_groups.age_group","crm.india_age_groups.as_of")
proposed("india_products","india.stock_by_brand","n","Brand within one stock snapshot",
         "SUM(stock_quantity) by brand, once per product_key. Do not join sales lines.",
         "catalog.india_products.product_key","catalog.india_products.stock_quantity","catalog.india_products.brand")
proposed("online","web.signed_line_gbp","n","One web line",
         "quantity * price_gbp. Keep the original sign for credits and adjustments.",
         "ecommerce.lines.quantity","ecommerce.lines.price_gbp","ecommerce.lines.source_row")
proposed("pos","stores.receipt_total","n","Outlet and source calendar date",
         "SUM(total) by outlet and sold_at::date, once per receipt. Never multiply by item count.",
         "retail.receipts.total","retail.receipts.receipt","retail.receipts.outlet","retail.receipts.sold_at")
proposed("wholesale","wholesale.category_spend","n","One annual client profile",
         "fresh + milk + grocery + frozen + detergents_paper + delicatessen in source units.",
         *["wholesale.clients."+k for k in "fresh milk grocery frozen detergents_paper delicatessen".split()])
proposed("global_sales","market.ticket_rate_pct","n","Global lines with known ticket flag",
         "100.0 * COUNT(*) FILTER (WHERE ticket_flag) / NULLIF(COUNT(ticket_flag),0). Exclude unknown flags. Line rate, not distinct orders.",
         "market.global_sales.ticket_flag","market.global_sales.line_no")
proposed("purchases","market.purchase_mean_usd","n","All purchase rows",
         "AVG(amount_usd) over non-null purchases. Each purchase has equal weight.",
         "market.purchases.amount_usd","market.purchases.line_no")
proposed("indo","market.order_variance","n","One Indo order",
         "Aggregate items by order_key first. LEFT JOIN to orders on order_key. Subtract SUM(subtotal) from amount. Flag missing items separately.",
         "market.indo_items.subtotal","market.indo_items.order_key","market.indo_orders.order_key","market.indo_orders.amount")
proposed("practice","market.linked_amount","n","Synthetic transactions only",
         "SUM(amount) where synthetic AND known_user AND known_product.",
         "market.practice.amount","market.practice.known_user","market.practice.known_product","market.practice.synthetic")
proposed("grocery","grocery.reorder_pct","n","All represented prior and train items",
         "100.0 * SUM(reorders) / NULLIF(SUM(item_rows),0). Round only for display. Do not average product percentages.",
         "grocery.products.reorders","grocery.products.item_rows")
proposed("claims","claims.mean_paid","n","One claim feed and period",
         "SUM(amount) / NULLIF(SUM(source_rows - missing_amount),0). Exclude beneficiary summaries and unknown periods. Keep feed types separate.",
         *["claims.monthly."+k for k in "kind period amount source_rows missing_amount".split()])
proposed("mobility","taxi.mean_trip_usd","n","Pickup day",
         "SUM(amount_usd) / NULLIF(SUM(source_rows),0) by non-null pickup_day. Require complete amounts before interpreting the mean.",
         "mobility.trips.amount_usd","mobility.trips.source_rows","mobility.trips.pickup_day")


# Walk every branch separately so a shared filter appears under each calculation that uses it.
def walk(target, rules=RULES, path=()):
    if target in path or target not in rules:
        raise ValueError("Cycle or missing definition: " + " -> ".join((*path, target)))
    spec = rules[target]
    yield len(path), spec
    for parent in spec["parents"]:
        if spec["status"] == "implemented" and rules.get(parent, {}).get("status") == "proposed":
            raise ValueError("Live field depends on proposal: " + target)
        yield from walk(parent, rules, (*path, target))


# Fail closed on missing relationships or schema drift before changing the active release.
def validate(datasets, columns=None):
    owners = {table: key for key, tables in datasets.items() for table in tables}
    owners["crm.india_age_groups"] = "india_customers"
    live = {}
    for target, spec in RULES.items():
        if not all(spec[k] for k in ("grain", "source", "inputs", "formula", "code", "prepared")):
            raise ValueError("Incomplete rule: " + target)
        list(walk(target))
        if spec["status"] == "implemented":
            if owners.get(target.rsplit(".", 1)[0]) != spec["dataset"]:
                raise ValueError("Wrong dataset: " + target)
            live[target] = spec["data_type"]
    if set(owners) != {k.rsplit(".", 1)[0] for k in live}:
        raise ValueError("Missing dataset table")
    if columns is not None and columns != live:
        raise ValueError("Schema drift: " + str(sorted(set(columns.items()) ^ set(live.items()))))


# Stable content identifier independent of dictionary insertion order or file line endings.
def revision():
    return hashlib.sha256(json.dumps(RULES, sort_keys=True).encode()).hexdigest()
