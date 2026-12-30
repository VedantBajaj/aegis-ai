# Dataset catalog and lineage

For individual fields see the [column catalog](COLUMN_LINEAGE.md). The [investigation guide](TRACE_A_VALUE.md) shows how to trace inputs, reproduce an amount, find the file and run, and review definition history.

Fourteen **logical datasets** each have `<name>_daily` and `<name>_full`. One dataset can depend on several files. For example, a receipt needs both its transaction and product catalog. The current names and allowed destination tables are in [registry.py](../pipelines/registry.py). Use [the operator guide](PHASE_3.md) for reloads, parameters and SQL.

## Sources and destinations

Counts describe the original local baseline. Scheduled demo days and approved deliveries can grow it. A slash between source files means those inputs participate in one logical load.

| DAG prefix | Origin and preparation | PostgreSQL destination and row identity |
| --- | --- | --- |
| online | UCI Online Retail, `online.zip` → Online Retail.xlsx. Preserve cancelled invoices, credits, GBP and 135,080 lines without customer IDs. | `crm.web_customers` 4,372, `catalog.web_products` 4,070, `ecommerce.invoices` 25,900 and `ecommerce.lines` 541,909. Identity is the workbook row within the pinned revision. |
| pos | Mendeley v1, `products.csv` / `transactions.csv`. Match unique product name plus variant. Receipt totals stay at receipt level. An outlet need not mean walk-in. | `catalog.pos_products` 96, `retail.outlets` 3, `retail.receipts` 53,820 and `retail.items` 61,973. Item key is receipt plus position. |
| wholesale | UCI `wholesale.zip`. Annual category spend in the source's units. | `wholesale.clients` 440 anonymous client profiles keyed by source row. |
| india_customers | `indian_ecom/customers.csv` → tier, remapped customer number, age band and fixed redactions. | `crm.india_customers` 40,000 customer keys. `privacy.india_masks` has one row per key and preparation date. `crm.india_age_groups` is the latest age band per customer. |
| india_products | `indian_ecom/products.csv` → stock, category, brand and selling price. | `catalog.india_brands` 33 brand names and `catalog.india_products` 2,000 remapped product keys. |
| india_sales | `indian_ecom/sales.csv` with customer and product lookup maps. Excludes reviews and addresses. Load parents first. | `ecommerce.india_sales` 250,000 remapped order keys with dates, quantity, payment mode, amounts and status. |
| global_sales | `global_ecom/ecommerce_dataset_+1m.csv` → order group, campaign, stock, delivery and ticket indicator. No feedback text. | `market.global_sales` 1,000,123 lines keyed by position. 991,930 distinct order groups. Repeated references are intentional. |
| purchases | `cust.zip/EcommData_CSV.csv` → decimal comma and day-month-year conversion. | `market.purchases` 102,771 purchase records by line, 3,900 remapped buyer keys. |
| indo | `indo.zip` → orders, detil_order, pelanggan and produk. Join by source keys and retain category, status and quantities. | `market.indo_orders` 226 remapped orders plus 420 `market.indo_items` lines. |
| practice | `synthetic/transactions.csv` / products / users. Join internally without name, email or birth date. | `market.practice` 30,000 explicitly synthetic rows by line, including source epoch milliseconds. |
| grocery | Instacart products / aisles / departments / prior items / training items / orders. Count product occurrences and reorders separately from grouped order headers. | `grocery.products` 49,688 products summarizing 33,819,106 items. `grocery.order_groups` 34,184 split, weekday, hour and sequence combinations covering 3,421,083 headers. No individual baskets or prices. |
| claims | CMS SynPUF sample 1 plus four local synthetic daily files. Monthly counts and amounts per feed. Missing start dates stay in an unknown period. | `claims.monthly` 88 feed/period groups. 66,773 inpatient rows, 790,790 outpatient rows, 343,644 beneficiary-year records and 3,000 daily rows. No clinical codes, beneficiary IDs or demographics. |
| mobility | `yellow_tripdata_2026-05.parquet`. Use the Parquet version once. Aggregate fares and distance by pickup day, hour, zone and payment type. | `mobility.trips` 250,846 groups covering 4,090,836 trips. 14 out-of-window or missing dates use a null day. Nulls participate in key uniqueness. |
| demo | AEGIS generator v1. Freeze 24 invented account links using web customers, POS receipts, wholesale clients and optional Indian orders. No health or taxi links. | `demo.accounts`, `demo.orders`, `finance.refunds`, `services.offerings`, `services.bookings`, `support.tickets`. Four offerings, two orders, three refunds, 24 bookings and 12 cases per generated day. Every row has a synthetic flag. |

## Where files live

- Practice files live under `D:\data_analysis_prac`. Grocery reads `D:\instacart\archive`. Synthetic healthcare reads only `D:\healthcare-claims-data-platform\data\external\cms_synpuf\sample_1` and `data\landing\daily_claims` under that project. Taxi reads `D:\NYC_TAXI`. Local source use is authorized for this machine only. External redistribution rights have not been established.
- `artifacts/phase3/incoming` holds public files and prepared local projections. Docker mounts it read-only as `/incoming`. Raw local directories remain outside Docker. `local_domains.py` verifies cached extracts on subsequent starts. The local projections do not automatically discover new source revisions. Add normalized dated deliveries or prepare a reviewed new baseline.
- MinIO stores input bytes at `aegis-ingestion/snapshots/<sha256>/<file>`. PostgreSQL stores typed data in `aegis`. Docker volumes are `aegis-storage_objects`, `aegis-storage_pgdata` and `aegis-storage_airflowhome`. They are persistent, not independent backups. No commerce data goes to Qdrant, the model or the sample dashboard.

## Public attribution

These three sources use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). AEGIS separates tables, normalizes types and keys, and labels fictional links. No author endorsement is implied. See [sources.json](../pipelines/sources.json) for approved downloads and fingerprints.

- Daqing Chen (2015), [Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail), UCI, DOI 10.24432/C5BW33.
- M. Cardoso (2013), [Wholesale customers](https://archive.ics.uci.edu/dataset/292/wholesale+customers), UCI, DOI 10.24432/C5030X.
- Mychael Maoeretz Engel, Ford Lumban Gaol, Aditya Kurniawan and Widodo Budiharto (2025), [Anonymous Transactional Dataset v1](https://data.mendeley.com/datasets/kcgf45y24m/1), Mendeley Data, DOI 10.17632/kcgf45y24m.1.

## Privacy and lineage boundaries

The Indian customer key is assigned by original row order. The host calculates completed years on the preparation date. The bands are under 18, 18–24, 25–34, 35–44, 45–54, 55–64 and 65+. A birthday or group from the source is never trusted as a precomputed age. Invalid birthdays generate a safe marker, then a quarantine locator. Redaction is irreversible. No original contact characters or exact dates are retained in the masks. To refresh bands, run the Indian preparation again before the next customer load. The view shows the latest loaded snapshot, not a continuously changing age.

Keep each system's identifiers separate. Web customer codes are publisher-supplied pseudonymous identifiers. Local replacement keys do not anonymize every possible combination of fields. Source amounts can have different units and may never be added without a documented conversion.

Each attempt records its input file, approved origin, SHA-256, archive key, transformation and target table in `ops.lineage`. Join by `attempt_id` to `ops.run_log`. Join `ops.loaded` by dataset, source file and checksum to identify the first successful commit. Archive success alone does not prove a load succeeded. This is file-to-table lineage. It does not reconstruct individual records from an aggregate. Existing `ingest.batches` and `ingest.files` retain legacy history. The active DAGs use `ops.*`.

The 14 read-only domain groups have no individual staff logins. The operator can change workflow controls and inspect redacted values. Preserve the original private files only in their authorized source locations. An input drop must already obey the destination's privacy policy. No arbitrary raw files, credentials or patient data belong in the delivery directory or Git.
