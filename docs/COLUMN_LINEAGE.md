# Phase 3 column lineage

164 implemented fields across 30 tables and views. 18 proposed calculations. The analytics names are specifications only. They are not database tables.

[How to investigate a number](TRACE_A_VALUE.md) · [Dataset locations](DATASETS.md) · [Reload instructions](PHASE_3.md)

Find a full field name with Ctrl+F. Grain means what one row represents. Read the baseline input, the rule, the intermediate file or position and the target. Follow dependencies for joins, filters, dates and keys. For a normalized delta, use the delivered target fields directly. See the investigation guide for exceptions.

## Table index

- [catalog.india_brands](#catalogindia_brands) · implemented · 1 fields
- [catalog.india_products](#catalogindia_products) · implemented · 5 fields
- [catalog.pos_products](#catalogpos_products) · implemented · 6 fields
- [catalog.web_products](#catalogweb_products) · implemented · 1 fields
- [claims.monthly](#claimsmonthly) · implemented · 6 fields
- [crm.india_age_groups](#crmindia_age_groups) · implemented · 3 fields
- [crm.india_customers](#crmindia_customers) · implemented · 2 fields
- [crm.web_customers](#crmweb_customers) · implemented · 1 fields
- [demo.accounts](#demoaccounts) · implemented · 6 fields
- [demo.orders](#demoorders) · implemented · 3 fields
- [ecommerce.india_sales](#ecommerceindia_sales) · implemented · 10 fields
- [ecommerce.invoices](#ecommerceinvoices) · implemented · 3 fields
- [ecommerce.lines](#ecommercelines) · implemented · 8 fields
- [finance.refunds](#financerefunds) · implemented · 6 fields
- [grocery.order_groups](#groceryorder_groups) · implemented · 5 fields
- [grocery.products](#groceryproducts) · implemented · 7 fields
- [market.global_sales](#marketglobal_sales) · implemented · 14 fields
- [market.indo_items](#marketindo_items) · implemented · 5 fields
- [market.indo_orders](#marketindo_orders) · implemented · 6 fields
- [market.practice](#marketpractice) · implemented · 8 fields
- [market.purchases](#marketpurchases) · implemented · 9 fields
- [mobility.trips](#mobilitytrips) · implemented · 7 fields
- [privacy.india_masks](#privacyindia_masks) · implemented · 7 fields
- [retail.items](#retailitems) · implemented · 3 fields
- [retail.outlets](#retailoutlets) · implemented · 1 fields
- [retail.receipts](#retailreceipts) · implemented · 8 fields
- [services.bookings](#servicesbookings) · implemented · 5 fields
- [services.offerings](#servicesofferings) · implemented · 3 fields
- [support.tickets](#supporttickets) · implemented · 6 fields
- [wholesale.clients](#wholesaleclients) · implemented · 9 fields
- [analytics.claims](#analyticsclaims) · proposed · 1 fields
- [analytics.grocery](#analyticsgrocery) · proposed · 1 fields
- [analytics.india](#analyticsindia) · proposed · 5 fields
- [analytics.market](#analyticsmarket) · proposed · 4 fields
- [analytics.refunds](#analyticsrefunds) · proposed · 1 fields
- [analytics.services](#analyticsservices) · proposed · 1 fields
- [analytics.stores](#analyticsstores) · proposed · 1 fields
- [analytics.support](#analyticssupport) · proposed · 1 fields
- [analytics.taxi](#analyticstaxi) · proposed · 1 fields
- [analytics.web](#analyticsweb) · proposed · 1 fields
- [analytics.wholesale](#analyticswholesale) · proposed · 1 fields

## catalog.india_brands

**india_products** · Distinct brand. Source `indian_ecom/products.csv`. Archive input `india/products.csv`. Code under `pipelines/` in `operations.py / insert_rows`.

### `catalog.india_brands.brand`

- Input `Brand` → intermediate `Brand` → `text`
- Rule `DISTINCT brand from valid staged products before inserting products. Includes staged product deltas.`


## catalog.india_products

**india_products** · One product key. Source `indian_ecom/products.csv`. Archive input `india/products.csv`. Code under `pipelines/` in `local_india.py / project and operations.py / load_csv`.

### `catalog.india_products.product_key`

- Input `Product_ID` → intermediate `Product_ID` → `integer`
- Rule `One-based position excluding header. Source ID must be unique and present. Row order is part of the key.`

### `catalog.india_products.category`

- Input `Category` → intermediate `Category` → `text`
- Rule `Copy as text. No aggregation.`

### `catalog.india_products.brand`

- Input `Brand` → intermediate `Brand` → `text`
- Rule `Copy as text. No aggregation.`

### `catalog.india_products.selling_price`

- Input `Selling_Price` → intermediate `Selling_Price` → `numeric`
- Rule `Finite Decimal. Supplied price, not derived from the discount.`

### `catalog.india_products.stock_quantity`

- Input `Stock_Quantity` → intermediate `Stock_Quantity` → `integer`
- Rule `Parse integer. Snapshot only.`


## catalog.pos_products

**pos** · One catalog item. Source `Mendeley / products.csv`. Archive input `products.csv`. Code under `pipelines/` in `operations.py / retail and ingest.py / catalog_lookup, expand_items`.

### `catalog.pos_products.product_id`

- Input `ProductId` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `catalog.pos_products.product_name`

- Input `ProductName` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `catalog.pos_products.variant`

- Input `Variant` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `catalog.pos_products.category`

- Input `Category` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `catalog.pos_products.listed_price`

- Input `Price` → intermediate `Original file` → `numeric`
- Rule `Copy as numeric. No aggregation.`

### `catalog.pos_products.description`

- Input `Description` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`


## catalog.web_products

**online** · Distinct SKU. Source `Online Retail.xlsx / active sheet`. Archive input `online.zip`. Code under `pipelines/` in `operations.py / web`.

### `catalog.web_products.stock_code`

- Input `StockCode` → intermediate `Original file` → `text`
- Rule `DISTINCT StockCode converted to text.`


## claims.monthly

**claims** · One feed and period. Source `CMS SynPUF sample_1 and daily_claims/*.csv`. Archive input `claims/monthly.csv`. Code under `pipelines/` in `local_domains.py / claims and host_checks.py / vetted`.

UNION ALL grouped feeds. Current host validation excludes malformed non-null dates and amounts before aggregation. Missing values are retained. Daily and historical feeds are separate.

### `claims.monthly.kind`

- Input `Filename` → intermediate `kind` → `text`
- Rule `Use beneficiary, inpatient, outpatient or the full daily file stem.`

### `claims.monthly.period`

- Input `Summary filename year or CLM_FROM_DT` → intermediate `period` → `text`
- Rule `Summary year from file. Claims parse YYYYMMDD or YYYY-MM-DD, then format YYYY-MM. Missing date becomes unknown.`

### `claims.monthly.source_rows`

- Input `Rows, origin and CLM_FROM_DT` → intermediate `source_rows` → `integer`
- Rule `COUNT(*) per feed and period. Summary counts are beneficiary-year rows.`
- Depends on [`claims.monthly.kind`](#claimsmonthlykind), [`claims.monthly.period`](#claimsmonthlyperiod)

### `claims.monthly.amount`

- Input `CLM_PMT_AMT, CLM_FROM_DT, feed` → intermediate `amount` → `numeric`
- Rule `SUM of non-null payments cast individually to DECIMAL(18,2). NULL for summaries or all-null groups.`
- Depends on [`claims.monthly.kind`](#claimsmonthlykind), [`claims.monthly.period`](#claimsmonthlyperiod)

### `claims.monthly.missing_amount`

- Input `CLM_PMT_AMT, CLM_FROM_DT, feed` → intermediate `missing_amount` → `integer`
- Rule `Count null payment conversions after validation. Summary uses 0.`
- Depends on [`claims.monthly.kind`](#claimsmonthlykind), [`claims.monthly.period`](#claimsmonthlyperiod)

### `claims.monthly.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## crm.india_age_groups

**india_customers** · Latest snapshot per customer. Source `privacy.india_masks`. Archive input `view only`. Code under `pipelines/` in `setup/003_operations.sql / crm.india_age_groups`.

### `crm.india_age_groups.customer_key`

- Input `Same-named field` → intermediate `No file` → `integer`
- Rule `DISTINCT ON (customer_key) ORDER BY customer_key, as_of DESC. Select customer_key.`
- Depends on [`privacy.india_masks.customer_key`](#privacyindia_maskscustomer_key), [`privacy.india_masks.as_of`](#privacyindia_masksas_of)

### `crm.india_age_groups.as_of`

- Input `Same-named field` → intermediate `No file` → `date`
- Rule `DISTINCT ON (customer_key) ORDER BY customer_key, as_of DESC. Select as_of.`
- Depends on [`privacy.india_masks.as_of`](#privacyindia_masksas_of), [`privacy.india_masks.customer_key`](#privacyindia_maskscustomer_key)

### `crm.india_age_groups.age_group`

- Input `Same-named field` → intermediate `No file` → `text`
- Rule `DISTINCT ON (customer_key) ORDER BY customer_key, as_of DESC. Select age_group.`
- Depends on [`privacy.india_masks.age_group`](#privacyindia_masksage_group), [`privacy.india_masks.customer_key`](#privacyindia_maskscustomer_key), [`privacy.india_masks.as_of`](#privacyindia_masksas_of)


## crm.india_customers

**india_customers** · One customer key. Source `indian_ecom/customers.csv`. Archive input `india/customers.csv`. Code under `pipelines/` in `local_india.py / project and operations.py / load_csv`.

### `crm.india_customers.customer_key`

- Input `Customer_ID` → intermediate `Customer_ID` → `integer`
- Rule `One-based position excluding header. Source ID must be unique and present. Row order is part of the key.`

### `crm.india_customers.tier`

- Input `Customer_Tier` → intermediate `Customer_Tier` → `text`
- Rule `Copy as text. No aggregation.`


## crm.web_customers

**online** · Distinct non-null customer. Source `Online Retail.xlsx / active sheet`. Archive input `online.zip`. Code under `pipelines/` in `operations.py / web`.

### `crm.web_customers.customer_id`

- Input `CustomerID` → intermediate `Original file` → `text`
- Rule `DISTINCT CustomerID converted to text. Omit nulls.`


## demo.accounts

**demo** · One invented link. Source `scenario generator`. Archive input `scenario.json`. Code under `pipelines/` in `ingest.py / scenario and operations.py / demo`.

Pair unrelated samples by position once. Optional India key is null if absent. The archived bridge is frozen. This is never an identity match.

### `demo.accounts.account_id`

- Input `Index i = 0..23` → intermediate `rows.accounts[*][0]` → `text`
- Rule `SYN- plus i+1 padded to three digits.`

### `demo.accounts.web_customer`

- Input `Sample position` → intermediate `rows.accounts[*][1]` → `text`
- Rule `Use ordered key at i, first 24 in ascending order.`
- Depends on [`crm.web_customers.customer_id`](#crmweb_customerscustomer_id)

### `demo.accounts.pos_receipt`

- Input `Sample position` → intermediate `rows.accounts[*][2]` → `text`
- Rule `Use ordered key at i, first 24 in ascending order.`
- Depends on [`retail.receipts.receipt`](#retailreceiptsreceipt)

### `demo.accounts.client_row`

- Input `Sample position` → intermediate `rows.accounts[*][3]` → `integer`
- Rule `Use ordered key at i, first 24 in ascending order.`
- Depends on [`wholesale.clients.source_row`](#wholesaleclientssource_row)

### `demo.accounts.india_order`

- Input `Sample position` → intermediate `rows.accounts[*][4]` → `integer`
- Rule `Use ordered key at i, first 24 in ascending order.`
- Depends on [`ecommerce.india_sales.order_key`](#ecommerceindia_salesorder_key)

### `demo.accounts.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## demo.orders

**demo** · One fictional order. Source `scenario generator`. Archive input `scenario.json`. Code under `pipelines/` in `ingest.py / scenario and operations.py / demo`.

### `demo.orders.order_id`

- Input `orders constants` → intermediate `rows.orders[*][0]` → `text`
- Rule `O17 and O18.`

### `demo.orders.account_id`

- Input `orders constants` → intermediate `rows.orders[*][1]` → `text`
- Rule `O17 uses SYN-001 and O18 uses SYN-002.`
- Depends on [`demo.accounts.account_id`](#demoaccountsaccount_id)

### `demo.orders.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## ecommerce.india_sales

**india_sales** · One remapped order. Source `indian_ecom/sales.csv`. Archive input `india/sales.csv`. Code under `pipelines/` in `local_india.py / project and operations.py / load_csv`.

Do not combine currencies or treat every status as earned revenue. Missing source IDs stop host preparation.

### `ecommerce.india_sales.order_key`

- Input `Order_ID` → intermediate `Order_ID` → `integer`
- Rule `One-based position excluding header. Source ID must be unique and present. Row order is part of the key.`

### `ecommerce.india_sales.customer_key`

- Input `Customer_ID` → intermediate `Customer_ID` → `integer`
- Rule `Look up customers.csv by Customer_ID and emit its position.`
- Depends on [`crm.india_customers.customer_key`](#crmindia_customerscustomer_key)

### `ecommerce.india_sales.product_key`

- Input `Product_ID` → intermediate `Product_ID` → `integer`
- Rule `Look up products.csv by Product_ID and emit its position.`
- Depends on [`catalog.india_products.product_key`](#catalogindia_productsproduct_key)

### `ecommerce.india_sales.ordered_on`

- Input `Order_Date` → intermediate `Order_Date` → `date`
- Rule `Copy as date. No aggregation.`

### `ecommerce.india_sales.delivery_date`

- Input `Delivery_Date` → intermediate `Delivery_Date` → `date`
- Rule `Copy as date. No aggregation.`

### `ecommerce.india_sales.quantity`

- Input `Quantity` → intermediate `Quantity` → `integer`
- Rule `Parse integer. Require quantity > 0.`

### `ecommerce.india_sales.unit_price`

- Input `Unit_Price` → intermediate `Unit_Price` → `numeric`
- Rule `Parse finite Decimal. Use the order price, not current catalog price.`

### `ecommerce.india_sales.total_amount`

- Input `Total_Amount` → intermediate `Total_Amount` → `numeric`
- Rule `Parse finite Decimal directly. Independent source check: Order_Value = Quantity * Unit_Price, Total_Amount = Order_Value + Shipping_Cost - Coupon_Discount. Shipping and discount stay in the host file.`

### `ecommerce.india_sales.payment_mode`

- Input `Payment_Mode` → intermediate `Payment_Mode` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.india_sales.order_status`

- Input `Order_Status` → intermediate `Order_Status` → `text`
- Rule `Copy as text. No aggregation.`


## ecommerce.invoices

**online** · One invoice. Source `Online Retail.xlsx / active sheet`. Archive input `online.zip`. Code under `pipelines/` in `operations.py / web`.

Distinct invoice and customer combinations. Preserve anonymous invoices. Join lines on invoice.

### `ecommerce.invoices.invoice`

- Input `InvoiceNo` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.invoices.customer_id`

- Input `CustomerID` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.invoices.cancelled`

- Input `InvoiceNo` → intermediate `Original file` → `boolean`
- Rule `UPPER(LEFT(InvoiceNo,1)) = 'C'. Negative quantity alone does not set this flag.`


## ecommerce.lines

**online** · One worksheet line. Source `Online Retail.xlsx / active sheet`. Archive input `online.zip`. Code under `pipelines/` in `operations.py / web`.

Preserve signed quantities and corrections. InvoiceDate has no declared time zone. UnitPrice is GBP.

### `ecommerce.lines.source_row`

- Input `Worksheet position` → intermediate `Original file` → `integer`
- Rule `Count from 2, including the header.`

### `ecommerce.lines.invoice`

- Input `InvoiceNo` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.lines.stock_code`

- Input `StockCode` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.lines.description`

- Input `Description` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `ecommerce.lines.quantity`

- Input `Quantity` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `ecommerce.lines.invoiced_at`

- Input `InvoiceDate` → intermediate `Original file` → `timestamp without time zone`
- Rule `Copy as timestamp without time zone. No aggregation.`

### `ecommerce.lines.price_gbp`

- Input `UnitPrice` → intermediate `Original file` → `numeric`
- Rule `Copy as numeric. No aggregation.`

### `ecommerce.lines.country`

- Input `Country` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`


## finance.refunds

**demo** · One fictional refund. Source `scenario generator`. Archive input `scenario.json`. Code under `pipelines/` in `ingest.py / scenario and operations.py / demo`.

One order can have several refunds. State and completion timestamp must agree.

### `finance.refunds.refund_id`

- Input `refunds constants` → intermediate `rows.refunds[*][0]` → `text`
- Rule `F01, F02, F03.`

### `finance.refunds.order_id`

- Input `refunds constants` → intermediate `rows.refunds[*][1]` → `text`
- Rule `O17, O18, O18 respectively.`
- Depends on [`demo.orders.order_id`](#demoordersorder_id)

### `finance.refunds.amount_usd`

- Input `refunds constants` → intermediate `rows.refunds[*][2]` → `numeric`
- Rule `30.00, 20.00, 10.00 respectively. No FX conversion.`

### `finance.refunds.state`

- Input `refunds constants` → intermediate `rows.refunds[*][3]` → `text`
- Rule `completed, completed, pending respectively.`

### `finance.refunds.completed_at`

- Input `refunds constants` → intermediate `rows.refunds[*][4]` → `timestamp with time zone`
- Rule `May 2 and May 31 at noon UTC in 2026, then NULL for pending.`

### `finance.refunds.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## grocery.order_groups

**grocery** · One split, weekday, hour and order sequence. Source `Instacart / orders.csv`. Archive input `grocery/order_groups.csv`. Code under `pipelines/` in `local_domains.py / grocery and host_checks.py / vetted`.

Validate numeric fields and GROUP BY all four dimensions. These are order headers, not item lines.

### `grocery.order_groups.eval_set`

- Input `eval_set` → intermediate `eval_set` → `text`
- Rule `Copy as text. No aggregation.`

### `grocery.order_groups.weekday_no`

- Input `order_dow` → intermediate `weekday_no` → `integer`
- Rule `Copy as integer. No aggregation.`

### `grocery.order_groups.hour_no`

- Input `order_hour_of_day` → intermediate `hour_no` → `integer`
- Rule `Copy as integer. No aggregation.`

### `grocery.order_groups.sequence_no`

- Input `order_number` → intermediate `sequence_no` → `integer`
- Rule `Copy as integer. No aggregation.`

### `grocery.order_groups.source_rows`

- Input `eval_set, order_dow, order_hour_of_day, order_number` → intermediate `source_rows` → `integer`
- Rule `COUNT(*) per combination, including test headers.`
- Depends on [`grocery.order_groups.eval_set`](#groceryorder_groupseval_set), [`grocery.order_groups.weekday_no`](#groceryorder_groupsweekday_no), [`grocery.order_groups.hour_no`](#groceryorder_groupshour_no), [`grocery.order_groups.sequence_no`](#groceryorder_groupssequence_no)


## grocery.products

**grocery** · One catalog product. Source `Instacart / products.csv + prior and train`. Archive input `grocery/products.csv`. Code under `pipelines/` in `local_domains.py / grocery and host_checks.py / vetted`.

UNION ALL order_products__prior.csv and order_products__train.csv. Validate integer fields before grouping. LEFT JOIN counts to products on product_id. Exclude held-out test baskets.

### `grocery.products.product_key`

- Input `products.product_id` → intermediate `product_key` → `integer`
- Rule `Copy as integer. No aggregation.`

### `grocery.products.product_name`

- Input `products.product_name` → intermediate `product_name` → `text`
- Rule `Copy as text. No aggregation.`

### `grocery.products.aisle`

- Input `products.aisle_id, aisles.aisle_id, aisles.aisle` → intermediate `aisle` → `text`
- Rule `LEFT JOIN aisles on aisle_id. Require aisle.`

### `grocery.products.department`

- Input `products.department_id, departments.department_id, departments.department` → intermediate `department` → `text`
- Rule `LEFT JOIN departments on department_id. Require department.`

### `grocery.products.item_rows`

- Input `prior and train product_id` → intermediate `item_rows` → `integer`
- Rule `COUNT(*) by integer product_id. Default 0 for no items.`
- Depends on [`grocery.products.product_key`](#groceryproductsproduct_key)

### `grocery.products.reorders`

- Input `prior and train product_id, reordered` → intermediate `reorders` → `integer`
- Rule `SUM(reordered::int) by product_id. Default 0. Require 0 to item_rows.`
- Depends on [`grocery.products.product_key`](#groceryproductsproduct_key)

### `grocery.products.training_rows`

- Input `train file membership, product_id` → intermediate `training_rows` → `integer`
- Rule `COUNT(*) FILTER (WHERE part='train') by product_id. Default 0.`
- Depends on [`grocery.products.product_key`](#groceryproductsproduct_key)


## market.global_sales

**global_sales** · One global file row. Source `global_ecom/ecommerce_dataset_+1m.csv`. Archive input `market/global_sales.csv`. Code under `pipelines/` in `local_domains.py / market and operations.py / load_csv`.

### `market.global_sales.line_no`

- Input `Scan position` → intermediate `line_no` → `integer`
- Rule `ROW_NUMBER() OVER () in the file scan. Do not use this as a cross-revision identifier.`

### `market.global_sales.order_group`

- Input `order_id` → intermediate `order_group` → `integer`
- Rule `DENSE_RANK ordered by order_id as text. Repeated references share one group.`

### `market.global_sales.ordered_at`

- Input `order_date` → intermediate `ordered_at` → `timestamp without time zone`
- Rule `Cast to timestamp without timezone.`

### `market.global_sales.order_status`

- Input `order_status` → intermediate `order_status` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.category`

- Input `category` → intermediate `category` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.brand`

- Input `brand` → intermediate `brand` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.stock`

- Input `stock_quantity` → intermediate `stock` → `integer`
- Rule `Copy as integer. No aggregation.`

### `market.global_sales.quantity`

- Input `quantity` → intermediate `quantity` → `integer`
- Rule `Copy as integer. No aggregation.`

### `market.global_sales.amount_usd`

- Input `total_price_usd` → intermediate `amount_usd` → `numeric`
- Rule `Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine.`

### `market.global_sales.payment_status`

- Input `payment_status` → intermediate `payment_status` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.shipping_method`

- Input `shipping_method` → intermediate `shipping_method` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.delivery_status`

- Input `delivery_status` → intermediate `delivery_status` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.campaign_source`

- Input `campaign_source` → intermediate `campaign_source` → `text`
- Rule `Copy as text. No aggregation.`

### `market.global_sales.ticket_flag`

- Input `support_ticket_created` → intermediate `ticket_flag` → `boolean`
- Rule `Exact comparison to 'Yes'. A missing source value remains NULL.`


## market.indo_items

**indo** · One detail line. Source `indo.zip / detil_order.csv`. Archive input `market/indo_items.csv`. Code under `pipelines/` in `local_domains.py / market and operations.py / load_csv`.

### `market.indo_items.line_no`

- Input `detil_id` → intermediate `line_no` → `integer`
- Rule `ROW_NUMBER ordered by detil_id as text.`

### `market.indo_items.order_key`

- Input `order_id` → intermediate `order_key` → `integer`
- Rule `Match orders.csv on order_id and return the same rank.`
- Depends on [`market.indo_orders.order_key`](#marketindo_ordersorder_key)

### `market.indo_items.category`

- Input `produk_id, produk.csv.produk_id, produk.csv.kategori` → intermediate `category` → `text`
- Rule `LEFT JOIN produk on produk_id. Keep kategori. Target requires a match.`

### `market.indo_items.quantity`

- Input `jumlah` → intermediate `quantity` → `integer`
- Rule `Copy as integer. No aggregation.`

### `market.indo_items.subtotal`

- Input `subtotal` → intermediate `subtotal` → `numeric`
- Rule `Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine.`


## market.indo_orders

**indo** · One order key. Source `indo.zip / orders.csv`. Archive input `market/indo_orders.csv`. Code under `pipelines/` in `local_domains.py / market and operations.py / load_csv`.

### `market.indo_orders.order_key`

- Input `order_id` → intermediate `order_key` → `integer`
- Rule `DENSE_RANK by order_id as text.`

### `market.indo_orders.buyer_key`

- Input `pelanggan_id, pelanggan.csv.pelanggan_id` → intermediate `buyer_key` → `integer`
- Rule `LEFT JOIN pelanggan by pelanggan_id. DENSE_RANK by matched ID.`

### `market.indo_orders.ordered_on`

- Input `tanggal` → intermediate `ordered_on` → `date`
- Rule `Copy as date. No aggregation.`

### `market.indo_orders.amount`

- Input `total` → intermediate `amount` → `numeric`
- Rule `Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine.`

### `market.indo_orders.status`

- Input `status` → intermediate `status` → `text`
- Rule `Copy as text. No aggregation.`

### `market.indo_orders.item_rows`

- Input `order_id, detil_order.csv.order_id` → intermediate `item_rows` → `integer`
- Rule `Count detail rows with the same order ID. Do not sum jumlah.`


## market.practice

**practice** · One synthetic transaction. Source `synthetic/transactions.csv`. Archive input `market/practice.csv`. Code under `pipelines/` in `local_domains.py / market and operations.py / load_csv`.

LEFT JOIN products.csv on product_id and users.csv on user_id. Times are source milliseconds.

### `market.practice.line_no`

- Input `transaction_id` → intermediate `line_no` → `integer`
- Rule `ROW_NUMBER ordered by transaction_id as text.`

### `market.practice.buyer_key`

- Input `user_id, users.user_id` → intermediate `buyer_key` → `integer`
- Rule `DENSE_RANK by matched users.user_id.`

### `market.practice.category`

- Input `product_id, products.category` → intermediate `category` → `text`
- Rule `Use the matched product category.`

### `market.practice.amount`

- Input `amount` → intermediate `amount` → `numeric`
- Rule `Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine.`

### `market.practice.time_ms`

- Input `transaction_date` → intermediate `time_ms` → `bigint`
- Rule `Copy as bigint. No aggregation.`

### `market.practice.known_user`

- Input `user_id, users.user_id` → intermediate `known_user` → `boolean`
- Rule `Matched users.user_id IS NOT NULL.`

### `market.practice.known_product`

- Input `product_id, products.product_id` → intermediate `known_product` → `boolean`
- Rule `Matched products.product_id IS NOT NULL.`

### `market.practice.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## market.purchases

**purchases** · One purchase line. Source `cust.zip / EcommData_CSV.csv`. Archive input `market/purchases.csv`. Code under `pipelines/` in `local_domains.py / market and operations.py / load_csv`.

### `market.purchases.line_no`

- Input `Scan position` → intermediate `line_no` → `integer`
- Rule `ROW_NUMBER() OVER () in the file scan. Do not use this as a cross-revision identifier.`

### `market.purchases.buyer_key`

- Input `Customer ID` → intermediate `buyer_key` → `integer`
- Rule `DENSE_RANK ordered by Customer ID as text.`

### `market.purchases.purchased_on`

- Input `Purchase Date` → intermediate `purchased_on` → `date`
- Rule `Parse day.month.year using %d.%m.%Y.`

### `market.purchases.category`

- Input `Category` → intermediate `Category` → `text`
- Rule `Copy as text. No aggregation.`

### `market.purchases.amount_usd`

- Input `Purchase Amount (USD)` → intermediate `amount_usd` → `numeric`
- Rule `Replace decimal comma with dot. Cast to DECIMAL(18,2) before export. Invalid conversions become INVALID for quarantine.`

### `market.purchases.subscription`

- Input `Subscription Status` → intermediate `subscription` → `text`
- Rule `Copy as text. No aggregation.`

### `market.purchases.shipping`

- Input `Shipping Type` → intermediate `shipping` → `text`
- Rule `Copy as text. No aggregation.`

### `market.purchases.promotion`

- Input `Promo Code Used` → intermediate `promotion` → `text`
- Rule `Copy as text. No aggregation.`

### `market.purchases.churn`

- Input `Churn` → intermediate `Churn` → `text`
- Rule `Copy as text. No aggregation.`


## mobility.trips

**mobility** · One day, hour, pickup zone and payment type. Source `yellow_tripdata_2026-05.parquet`. Archive input `mobility/trips.csv`. Code under `pipelines/` in `local_domains.py / mobility`.

GROUP BY the first four fields. Null dimensions share a group. Exclude null days for May-only reports.

### `mobility.trips.pickup_day`

- Input `tpep_pickup_datetime` → intermediate `pickup_day` → `date`
- Rule `Cast to date only for [2026-05-01, 2026-06-01). Otherwise NULL.`

### `mobility.trips.pickup_hour`

- Input `tpep_pickup_datetime` → intermediate `pickup_hour` → `integer`
- Rule `Extract source hour even for out-of-month timestamps.`

### `mobility.trips.pickup_zone`

- Input `PULocationID` → intermediate `pickup_zone` → `integer`
- Rule `Copy as integer. No aggregation.`

### `mobility.trips.payment_type`

- Input `payment_type` → intermediate `payment_type` → `integer`
- Rule `Copy as integer. No aggregation.`

### `mobility.trips.source_rows`

- Input `All rows in group` → intermediate `source_rows` → `integer`
- Rule `COUNT(*) including exceptions.`
- Depends on [`mobility.trips.pickup_day`](#mobilitytripspickup_day), [`mobility.trips.pickup_hour`](#mobilitytripspickup_hour), [`mobility.trips.pickup_zone`](#mobilitytripspickup_zone), [`mobility.trips.payment_type`](#mobilitytripspayment_type)

### `mobility.trips.miles`

- Input `trip_distance` → intermediate `miles` → `numeric`
- Rule `SUM(trip_distance::DECIMAL(18,3)). Round each input before summing.`
- Depends on [`mobility.trips.pickup_day`](#mobilitytripspickup_day), [`mobility.trips.pickup_hour`](#mobilitytripspickup_hour), [`mobility.trips.pickup_zone`](#mobilitytripspickup_zone), [`mobility.trips.payment_type`](#mobilitytripspayment_type)

### `mobility.trips.amount_usd`

- Input `total_amount` → intermediate `amount_usd` → `numeric`
- Rule `SUM(total_amount::DECIMAL(18,2)). Round each input before summing.`
- Depends on [`mobility.trips.pickup_day`](#mobilitytripspickup_day), [`mobility.trips.pickup_hour`](#mobilitytripspickup_hour), [`mobility.trips.pickup_zone`](#mobilitytripspickup_zone), [`mobility.trips.payment_type`](#mobilitytripspayment_type)


## privacy.india_masks

**india_customers** · One customer and preparation date. Source `indian_ecom/customers.csv`. Archive input `india_masks/masks.csv`. Code under `pipelines/` in `local_india.py / masks, age_group`.

No recoverable PII is written. SQL metadata is visible to readers but direct mask rows require operator access.

### `privacy.india_masks.customer_key`

- Input `Customer row position` → intermediate `customer_key` → `integer`
- Rule `Use the same one-based position as the tier projection.`
- Depends on [`crm.india_customers.customer_key`](#crmindia_customerscustomer_key)

### `privacy.india_masks.as_of`

- Input `Windows preparation date` → intermediate `as_of` → `date`
- Rule `date.today() when masks are prepared, independent of the Airflow logical day.`

### `privacy.india_masks.age_group`

- Input `Date_of_Birth, preparation date` → intermediate `age_group` → `text`
- Rule `Completed years = year difference minus 1 if this birthday is still ahead. Bands under 18, 18-24, 25-34, 35-44, 45-54, 55-64, 65+. Invalid dates or age outside 0-120 go to quarantine.`
- Depends on [`privacy.india_masks.as_of`](#privacyindia_masksas_of)

### `privacy.india_masks.name_mask`

- Input `Constant redaction for Customer_Name` → intermediate `name_mask` → `text`
- Rule `Always ***. Never reads or retains original characters for this mask.`

### `privacy.india_masks.email_mask`

- Input `Constant redaction for Email` → intermediate `email_mask` → `text`
- Rule `Always ***@***. Never reads or retains original characters for this mask.`

### `privacy.india_masks.phone_mask`

- Input `Constant redaction for Phone` → intermediate `phone_mask` → `text`
- Rule `Always ***. Never reads or retains original characters for this mask.`

### `privacy.india_masks.birth_mask`

- Input `Constant redaction for Date_of_Birth` → intermediate `birth_mask` → `text`
- Rule `Always ****-**-**. Never reads or retains original characters for this mask.`


## retail.items

**pos** · One receipt and position. Source `Mendeley / transactions.csv`. Archive input `transactions.csv`. Code under `pipelines/` in `operations.py / retail and ingest.py / catalog_lookup, expand_items`.

Reject unknown labels. An ambiguous catalog blocks the lookup. Require a stored parent receipt.

### `retail.items.receipt`

- Input `ReceiptNumber` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `retail.items.position`

- Input `Items, TotalItem` → intermediate `Original file` → `integer`
- Rule `Split Items on comma plus space. Require length = TotalItem. Number from 1.`

### `retail.items.product_id`

- Input `Items, TotalItem` → intermediate `Original file` → `integer`
- Rule `Match each label to ProductName plus optional space and parenthesized Variant. Return that ProductId.`
- Depends on [`catalog.pos_products.product_name`](#catalogpos_productsproduct_name), [`catalog.pos_products.variant`](#catalogpos_productsvariant), [`catalog.pos_products.product_id`](#catalogpos_productsproduct_id)


## retail.outlets

**pos** · Distinct outlet. Source `Mendeley / transactions.csv`. Archive input `transactions.csv`. Code under `pipelines/` in `operations.py / retail and ingest.py / catalog_lookup, expand_items`.

### `retail.outlets.outlet`

- Input `Outlet` → intermediate `Original file` → `text`
- Rule `DISTINCT Outlet after item parsing succeeds.`


## retail.receipts

**pos** · One receipt. Source `Mendeley / transactions.csv`. Archive input `transactions.csv`. Code under `pipelines/` in `operations.py / retail and ingest.py / catalog_lookup, expand_items`.

Require exact item count and known labels. Never sum a receipt amount after a one-to-many item join.

### `retail.receipts.receipt`

- Input `ReceiptNumber` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `retail.receipts.outlet`

- Input `Outlet` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `retail.receipts.sold_at`

- Input `Date, Time` → intermediate `Original file` → `timestamp without time zone`
- Rule `Parse Date + space + Time as a timestamp.`

### `retail.receipts.net`

- Input `NetSales` → intermediate `Original file` → `numeric`
- Rule `Copy as numeric. No aggregation.`

### `retail.receipts.tax`

- Input `Tax` → intermediate `Original file` → `numeric`
- Rule `Copy as numeric. No aggregation.`

### `retail.receipts.total`

- Input `TotalAmount` → intermediate `Original file` → `numeric`
- Rule `Copy reported receipt amount. Compare net + tax separately.`

### `retail.receipts.payment_method`

- Input `PaymentMethod` → intermediate `Original file` → `text`
- Rule `Copy as text. No aggregation.`

### `retail.receipts.loyalty`

- Input `UseLoyaltyCard` → intermediate `Original file` → `boolean`
- Rule `Copy as boolean. No aggregation.`


## services.bookings

**demo** · One account and day. Source `events generator`. Archive input `events-*.json`. Code under `pipelines/` in `ingest.py / events and operations.py / demo`.

Index i runs from 0 through 23 each simulated day.

### `services.bookings.booking_id`

- Input `Day, index i` → intermediate `rows.bookings[*][0]` → `text`
- Rule `Prefix B- to ISO date + hyphen + i+1 padded to three digits.`

### `services.bookings.account_id`

- Input `Index i` → intermediate `rows.bookings[*][1]` → `text`
- Rule `SYN- plus i+1 padded to three digits.`
- Depends on [`demo.accounts.account_id`](#demoaccountsaccount_id)

### `services.bookings.offering`

- Input `Day, index i, OFFERS` → intermediate `rows.bookings[*][2]` → `text`
- Rule `OFFERS[(i + day.toordinal()) % 4][0].`
- Depends on [`services.offerings.offering`](#servicesofferingsoffering)

### `services.bookings.service_day`

- Input `as_of and lookback_days` → intermediate `rows.bookings[*][3]` → `date`
- Rule `One generated date per requested day. Full mode also replays known prior demo days.`

### `services.bookings.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## services.offerings

**demo** · One fictional service. Source `OFFERS list`. Archive input `scenario.json`. Code under `pipelines/` in `ingest.py / scenario and operations.py / demo`.

### `services.offerings.offering`

- Input `OFFERS[index][0]` → intermediate `rows.offerings[*][0]` → `text`
- Rule `Delivery, Installation, Extended warranty, Returns.`

### `services.offerings.fee_usd`

- Input `OFFERS[index][1]` → intermediate `rows.offerings[*][1]` → `numeric`
- Rule `5, 35, 20, 0 USD respectively. Listed fee only.`

### `services.offerings.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## support.tickets

**demo** · One generated case. Source `events generator`. Archive input `events-*.json`. Code under `pipelines/` in `ingest.py / events and operations.py / demo`.

Create case only when (floor(i / 4) + day.toordinal()) % 2 = 1. Eight resolved and four open per generated day.

### `support.tickets.ticket_id`

- Input `Day, index i` → intermediate `rows.tickets[*][0]` → `text`
- Rule `Prefix T- to ISO date + hyphen + i+1 padded to three digits.`

### `support.tickets.booking_id`

- Input `Day, index i` → intermediate `rows.tickets[*][1]` → `text`
- Rule `Reference booking with same suffix.`
- Depends on [`services.bookings.booking_id`](#servicesbookingsbooking_id)

### `support.tickets.issue`

- Input `Day, index i, ISSUES` → intermediate `rows.tickets[*][2]` → `text`
- Rule `ISSUES[(i + day.toordinal()) % 4] in order: Late shipment, Reschedule visit, Coverage question, Missing return label.`

### `support.tickets.opened_at`

- Input `Day, index i` → intermediate `rows.tickets[*][3]` → `timestamp with time zone`
- Rule `At 08:00 UTC plus i % 8 hours on that day.`

### `support.tickets.resolved_at`

- Input `Index i, generated opening time` → intermediate `rows.tickets[*][4]` → `timestamp with time zone`
- Rule `NULL if i % 3 = 0. Else opened_at + (1 + i % 5) hours.`
- Depends on [`support.tickets.opened_at`](#supportticketsopened_at)

### `support.tickets.synthetic`

- Input `SQL default` → intermediate `SQL default` → `boolean`
- Rule `TRUE, enforced by DEFAULT and CHECK on the target.`


## wholesale.clients

**wholesale** · One anonymous annual profile. Source `Wholesale customers data.csv`. Archive input `wholesale.zip`. Code under `pipelines/` in `operations.py / wholesale`.

Channel 1 or 2. Region 1 to 3. Category fields are annual monetary amounts in source units.

### `wholesale.clients.source_row`

- Input `CSV data position` → intermediate `Original file` → `integer`
- Rule `Number from 1 excluding header.`

### `wholesale.clients.channel`

- Input `Channel` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.region`

- Input `Region` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.fresh`

- Input `Fresh` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.milk`

- Input `Milk` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.grocery`

- Input `Grocery` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.frozen`

- Input `Frozen` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.detergents_paper`

- Input `Detergents_Paper` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`

### `wholesale.clients.delicatessen`

- Input `Delicassen` → intermediate `Original file` → `integer`
- Rule `Copy as integer. No aggregation.`


## analytics.claims

**Proposed only** · No deployed analytical model.

### `analytics.claims.mean_paid`

- claims · One claim feed and period · `numeric`
- Rule `SUM(amount) / NULLIF(SUM(source_rows - missing_amount),0). Exclude beneficiary summaries and unknown periods. Keep feed types separate.`
- Depends on [`claims.monthly.kind`](#claimsmonthlykind), [`claims.monthly.period`](#claimsmonthlyperiod), [`claims.monthly.amount`](#claimsmonthlyamount), [`claims.monthly.source_rows`](#claimsmonthlysource_rows), [`claims.monthly.missing_amount`](#claimsmonthlymissing_amount)


## analytics.grocery

**Proposed only** · No deployed analytical model.

### `analytics.grocery.reorder_pct`

- grocery · All represented prior and train items · `numeric`
- Rule `100.0 * SUM(reorders) / NULLIF(SUM(item_rows),0). Round only for display. Do not average product percentages.`
- Depends on [`grocery.products.reorders`](#groceryproductsreorders), [`grocery.products.item_rows`](#groceryproductsitem_rows)


## analytics.india

**Proposed only** · No deployed analytical model.

### `analytics.india.delivered_amount`

- india_sales · Order date in original units · `numeric`
- Rule `SUM(total_amount) for order_status = 'Delivered' by ordered_on, once per order_key. Use the reported total including shipping and discounts.`
- Depends on [`ecommerce.india_sales.order_key`](#ecommerceindia_salesorder_key), [`ecommerce.india_sales.ordered_on`](#ecommerceindia_salesordered_on), [`ecommerce.india_sales.total_amount`](#ecommerceindia_salestotal_amount), [`ecommerce.india_sales.order_status`](#ecommerceindia_salesorder_status)

### `analytics.india.delivered_orders`

- india_sales · Order date · `integer`
- Rule `COUNT(DISTINCT order_key) for order_status = 'Delivered' by ordered_on.`
- Depends on [`ecommerce.india_sales.order_key`](#ecommerceindia_salesorder_key), [`ecommerce.india_sales.ordered_on`](#ecommerceindia_salesordered_on), [`ecommerce.india_sales.order_status`](#ecommerceindia_salesorder_status)

### `analytics.india.delivered_aov`

- india_sales · Order date in original units · `numeric`
- Rule `ROUND(delivered_amount / NULLIF(delivered_orders,0),2). No orders means undefined.`
- Depends on [`analytics.india.delivered_amount`](#analyticsindiadelivered_amount), [`analytics.india.delivered_orders`](#analyticsindiadelivered_orders)

### `analytics.india.customers_by_band`

- india_customers · Latest available snapshot by age band · `integer`
- Rule `COUNT(DISTINCT customer_key) grouped by age_group. Check as_of for stale bands.`
- Depends on [`crm.india_age_groups.customer_key`](#crmindia_age_groupscustomer_key), [`crm.india_age_groups.age_group`](#crmindia_age_groupsage_group), [`crm.india_age_groups.as_of`](#crmindia_age_groupsas_of)

### `analytics.india.stock_by_brand`

- india_products · Brand within one stock snapshot · `numeric`
- Rule `SUM(stock_quantity) by brand, once per product_key. Do not join sales lines.`
- Depends on [`catalog.india_products.product_key`](#catalogindia_productsproduct_key), [`catalog.india_products.stock_quantity`](#catalogindia_productsstock_quantity), [`catalog.india_products.brand`](#catalogindia_productsbrand)


## analytics.market

**Proposed only** · No deployed analytical model.

### `analytics.market.ticket_rate_pct`

- global_sales · Global lines with known ticket flag · `numeric`
- Rule `100.0 * COUNT(*) FILTER (WHERE ticket_flag) / NULLIF(COUNT(ticket_flag),0). Exclude unknown flags. Line rate, not distinct orders.`
- Depends on [`market.global_sales.ticket_flag`](#marketglobal_salesticket_flag), [`market.global_sales.line_no`](#marketglobal_salesline_no)

### `analytics.market.purchase_mean_usd`

- purchases · All purchase rows · `numeric`
- Rule `AVG(amount_usd) over non-null purchases. Each purchase has equal weight.`
- Depends on [`market.purchases.amount_usd`](#marketpurchasesamount_usd), [`market.purchases.line_no`](#marketpurchasesline_no)

### `analytics.market.order_variance`

- indo · One Indo order · `numeric`
- Rule `Aggregate items by order_key first. LEFT JOIN to orders on order_key. Subtract SUM(subtotal) from amount. Flag missing items separately.`
- Depends on [`market.indo_items.subtotal`](#marketindo_itemssubtotal), [`market.indo_items.order_key`](#marketindo_itemsorder_key), [`market.indo_orders.order_key`](#marketindo_ordersorder_key), [`market.indo_orders.amount`](#marketindo_ordersamount)

### `analytics.market.linked_amount`

- practice · Synthetic transactions only · `numeric`
- Rule `SUM(amount) where synthetic AND known_user AND known_product.`
- Depends on [`market.practice.amount`](#marketpracticeamount), [`market.practice.known_user`](#marketpracticeknown_user), [`market.practice.known_product`](#marketpracticeknown_product), [`market.practice.synthetic`](#marketpracticesynthetic)


## analytics.refunds

**Proposed only** · No deployed analytical model.

### `analytics.refunds.completed_usd`

- demo · UTC calendar month by completed_at · `numeric`
- Rule `SUM(amount_usd) for state = 'completed' AND completed_at >= start AND completed_at < next month AND synthetic IS TRUE. Count each refund once. Empty sum = 0.`
- Depends on [`finance.refunds.amount_usd`](#financerefundsamount_usd), [`finance.refunds.state`](#financerefundsstate), [`finance.refunds.completed_at`](#financerefundscompleted_at), [`finance.refunds.synthetic`](#financerefundssynthetic), [`finance.refunds.refund_id`](#financerefundsrefund_id)


## analytics.services

**Proposed only** · No deployed analytical model.

### `analytics.services.listed_fees_usd`

- demo · Service day · `numeric`
- Rule `Join bookings to offerings on offering, once per booking. SUM(fee_usd) by service_day. This is list value, not collected revenue.`
- Depends on [`services.bookings.booking_id`](#servicesbookingsbooking_id), [`services.bookings.offering`](#servicesbookingsoffering), [`services.bookings.service_day`](#servicesbookingsservice_day), [`services.offerings.offering`](#servicesofferingsoffering), [`services.offerings.fee_usd`](#servicesofferingsfee_usd)


## analytics.stores

**Proposed only** · No deployed analytical model.

### `analytics.stores.receipt_total`

- pos · Outlet and source calendar date · `numeric`
- Rule `SUM(total) by outlet and sold_at::date, once per receipt. Never multiply by item count.`
- Depends on [`retail.receipts.total`](#retailreceiptstotal), [`retail.receipts.receipt`](#retailreceiptsreceipt), [`retail.receipts.outlet`](#retailreceiptsoutlet), [`retail.receipts.sold_at`](#retailreceiptssold_at)


## analytics.support

**Proposed only** · No deployed analytical model.

### `analytics.support.resolution_hours`

- demo · One resolved ticket · `numeric`
- Rule `EXTRACT(EPOCH FROM (resolved_at - opened_at)) / 3600.0. Leave open cases NULL.`
- Depends on [`support.tickets.resolved_at`](#supportticketsresolved_at), [`support.tickets.opened_at`](#supportticketsopened_at), [`support.tickets.ticket_id`](#supportticketsticket_id)


## analytics.taxi

**Proposed only** · No deployed analytical model.

### `analytics.taxi.mean_trip_usd`

- mobility · Pickup day · `numeric`
- Rule `SUM(amount_usd) / NULLIF(SUM(source_rows),0) by non-null pickup_day. Require complete amounts before interpreting the mean.`
- Depends on [`mobility.trips.amount_usd`](#mobilitytripsamount_usd), [`mobility.trips.source_rows`](#mobilitytripssource_rows), [`mobility.trips.pickup_day`](#mobilitytripspickup_day)


## analytics.web

**Proposed only** · No deployed analytical model.

### `analytics.web.signed_line_gbp`

- online · One web line · `numeric`
- Rule `quantity * price_gbp. Keep the original sign for credits and adjustments.`
- Depends on [`ecommerce.lines.quantity`](#ecommercelinesquantity), [`ecommerce.lines.price_gbp`](#ecommercelinesprice_gbp), [`ecommerce.lines.source_row`](#ecommercelinessource_row)


## analytics.wholesale

**Proposed only** · No deployed analytical model.

### `analytics.wholesale.category_spend`

- wholesale · One annual client profile · `numeric`
- Rule `fresh + milk + grocery + frozen + detergents_paper + delicatessen in source units.`
- Depends on [`wholesale.clients.fresh`](#wholesaleclientsfresh), [`wholesale.clients.milk`](#wholesaleclientsmilk), [`wholesale.clients.grocery`](#wholesaleclientsgrocery), [`wholesale.clients.frozen`](#wholesaleclientsfrozen), [`wholesale.clients.detergents_paper`](#wholesaleclientsdetergents_paper), [`wholesale.clients.delicatessen`](#wholesaleclientsdelicatessen)

## Maintenance

Generated by `scripts/column-lineage.py --write` from [column_rules.py](../pipelines/setup/column_rules.py). Review the transformations before regenerating.

- Definition revision `e73933bb6160a0c90acd14371031a13040127f6d8d4dff4ee91fefa4fee6d042`
- Reviewed loader fingerprint `2b8341a381321bbcbc5604da34cc9ab7444f71aeb55337be2973cc1559eeb8c3`
