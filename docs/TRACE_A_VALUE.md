# Trace a value from a report to its source

Start in PowerShell at `D:\AEGIS-AI`. The [field catalog](COLUMN_LINEAGE.md) covers the 14 Phase 3 datasets. Search for a full column name or use the commands below. The [dataset catalog](DATASETS.md) locates the host files and explains access restrictions. See [operations](PHASE_3.md) for connections, manual runs and quarantine review.

**Implemented** means a PostgreSQL table or view exists. **Proposed** means a calculation we can test against the current data. The `analytics.*` names are design references only. No analytical tables have been deployed. The dashboard still uses sample data.

## 1. Start with the number that looks wrong

For delivered average order value, first agree on what counts. Here we use the order date, exact status `Delivered`, and one total per order. We include shipping and discounts. We do not subtract refunds from an unrelated dataset.

```powershell
# No Docker required for the offline lookup
py -3.12 scripts/column-lineage.py analytics.india.delivered_aov

# With Docker running, open read-only PostgreSQL
./scripts/query.ps1
```

Paste SQL at the PostgreSQL prompt. Exit with `\q`.

```sql
SELECT depth, target, status, inputs, formula
FROM ops.trace_column('analytics.india.delivered_aov')
ORDER BY path;

SELECT ordered_on, count(DISTINCT order_key) AS delivered_orders,
       sum(total_amount) AS delivered_amount,
       round(sum(total_amount) / nullif(count(DISTINCT order_key), 0), 2) AS delivered_aov
FROM ecommerce.india_sales
WHERE order_status = 'Delivered' AND ordered_on = DATE '2024-06-01'
GROUP BY ordered_on;
```

The verified baseline for that day has **241 orders** and **6,704,620.83** in reported totals, giving **27,820.00** to two decimal places. Grouping by delivery date or joining item lines before summing changes the question. No matching rows means no group. If a date series supplies an empty group, leave the average undefined.

| Step | What to verify |
|---|---|
| Average | Divide the sum by the distinct count after filtering. Round once, at the end. |
| Numerator | `ecommerce.india_sales.total_amount` comes from `Total_Amount` in the prepared `india/sales.csv`. |
| Denominator | `order_key` is the original data record position starting at 1. The header is excluded. It replaces `Order_ID`. |
| Filter and date | `Order_Status` maps to `order_status`. `Order_Date` is parsed as an ISO date for `ordered_on`. |
| Original file | The host projection reads `indian_ecom/sales.csv`. The loader copies the reported total. The independent calculation below checks it. |

A shared date or status appears on both branches. Use `path` for the complete route. Use `SELECT *` on the trace to see grain (what one row represents), file, intermediate field, context and code. A misspelled field returns no SQL rows. Search the catalog for the exact name.

## 2. Isolate the first discrepancy

```sql
SELECT order_key, quantity, unit_price, quantity * unit_price AS merchandise,
       total_amount, total_amount - quantity * unit_price AS adjustment
FROM ecommerce.india_sales
WHERE total_amount <> quantity * unit_price
ORDER BY order_key LIMIT 10;
```

Return to PowerShell. These read-only checks require the approved local Indian baseline in its original order, the cached projection and Docker PostgreSQL.

```powershell
py -3.12 scripts/check-india-totals.py --order-key 4
py -3.12 scripts/check-india-totals.py
```

The script checks the prepared file checksum against a committed receipt. It compares the original merchandise value with `Quantity × Unit_Price`, then checks `Total_Amount = Order_Value + Shipping_Cost − Coupon_Discount`. Finally it compares quantity, price and total through preparation and storage. Shipping and discount remain in the original file. A nonzero exit flags a missing row or a disagreement. A different merchandise value alone can be legitimate.

On the verified baseline all **250,000** orders passed. **64,244** totals differed from merchandise alone. The first such remapped key is 4. The script checks baseline keys only and ignores extra deliveries. It cannot certify that an original host file is unchanged or recover a deleted source. Never use a position from a reordered file to identify a person.

## 3. Find the file and the run

```sql
SELECT DISTINCT f.target, f.delivery, f.source_file, f.sha256, f.archive_key,
       f.dag_id, f.run_id, f.attempt_id, f.loaded_at, f.lineage_revision
FROM ops.trace_column('analytics.india.delivered_aov') t
JOIN ops.column_files f USING (target)
ORDER BY f.loaded_at DESC;

SELECT source_file, record_no, field_name, reason, review_status
FROM ops.quarantine WHERE dataset = 'india_sales'
ORDER BY found_at DESC LIMIT 20;
```

- `ops.column_files` shows the first committed receipt per dataset, filename and checksum for a direct input. Follow the trace to include lookup files and view inputs. Use `ops.lineage` joined to `ops.run_log` by `attempt_id` for retries and subsequent replays. Older archives may also appear in `ingest.files`.
- The baseline SHA covers the archived bytes. For local projections these are **prepared** bytes. The original private files stay on the host. An accepted file can insert zero rows because existing keys are skipped. A receipt cannot prove which file originally inserted an individual row. Grouped feeds preserve summaries. To investigate individual contributors, recompute the same group locally from the authorized source revision.
- A `normalized` receipt uses `deltas/<dataset>/YYYY-MM-DD/<schema>.<table>.csv`. Each field is already in target order, with target names checked case-insensitively. The system supplies `synthetic` where defined. Baseline joins and raw calculations are bypassed. Staged Indian products still populate distinct brands. The demo uses its generator only.
- `operations.py` stages rows in PostgreSQL, converts empty CSV fields to null and checks types and constraints. Invalid data can be isolated by record number. A missing relationship can fail the load. Review both stage logs and quarantine. Never fix an accepted value by replaying a changed file under an existing key.
- For Indian customers, `Date_of_Birth` is used locally with the preparation date. A mask contains no birthday. Trace `crm.india_age_groups.age_group` for the actual latest-snapshot rule. Read-only users see metadata without access to the private table.

## 4. Check another formula or find affected reports

```sql
SELECT round(100.0 * sum(reorders) / nullif(sum(item_rows), 0), 4) AS reorder_pct
FROM grocery.products;

SELECT coalesce(sum(amount_usd), 0) AS completed_usd
FROM finance.refunds
WHERE synthetic AND state = 'completed'
  AND completed_at >= TIMESTAMPTZ '2026-05-01 00:00:00+00'
  AND completed_at <  TIMESTAMPTZ '2026-06-01 00:00:00+00';

SELECT DISTINCT c.target AS affected_metric
FROM ops.column_lineage c CROSS JOIN LATERAL ops.trace_column(c.target) t
WHERE c.status = 'proposed' AND t.target = 'ecommerce.india_sales.total_amount';
```

The grocery check gives **59.0062%** from 19,955,360 reordered items out of 33,819,106. Averaging percentages by product would give small and large products equal weight. The fictional May refunds give **USD 50.00** across two completed refunds. The pending USD 10.00 stays out. Changing the Indian total affects the proposed delivered amount and average, while the order count stays independent.

## 5. Maintain the definitions

1. Change the transformation and its regression test together. Update [column_rules.py](../pipelines/setup/column_rules.py) with the raw input, intermediate name, target type, formula, row meaning, joins, filters, grouping keys and upstream fields. Use `proposed` for future metrics. For new persisted columns also add a numbered SQL migration and register it in [provision.py](../pipelines/setup/provision.py). Preserve existing migrations.
2. Review the changes and regenerate the reference. The loader fingerprint detects changed files, even comments. Human review is still needed to confirm the formulas describe the code.
3. Publish the metadata and run verification. Use the usual startup command from the operator guide when the Airflow code or image changes. The following provision command assumes running storage and existing local secrets.

```powershell
py -3.12 scripts/column-lineage.py --write
git diff -- docs/COLUMN_LINEAGE.md
py -3.12 scripts/column-lineage.py --check
. ./scripts/storage-common.ps1
Invoke-StorageCompose -f compose.ingestion.yaml run --rm --no-deps -T provision
./scripts/verify-ingestion.ps1
```

Publication compares all registered business schemas, including the privacy table and CRM view, against PostgreSQL. Missing fields, changed types, dangling dependencies and cycles block activation. A new definition digest creates a snapshot. An unchanged digest reuses the same revision. New task attempts record the catalog active at their start. Earlier attempts have a null version. A revision identifies reviewed definitions, not the binary or the code that originally made a cached file.

```sql
SELECT r.attempt_id, r.started_at, r.lineage_revision, c.spec->>'formula' AS rule_at_start
FROM ops.run_log r
LEFT JOIN ops.column_rules c ON c.revision = r.lineage_revision
 AND c.target = 'ecommerce.india_sales.total_amount'
WHERE r.dag_id IN ('india_sales_full','india_sales_daily')
ORDER BY r.started_at DESC LIMIT 10;
```
