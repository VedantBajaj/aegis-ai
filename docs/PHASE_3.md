# Phase 3 operator guide

**Unexpected value?** [Trace a value](TRACE_A_VALUE.md) before reloading. The [column catalog](COLUMN_LINEAGE.md) shows sources, formulas, filters and code. A full replay skips existing keys.

Use this guide to run a single dataset, investigate a failure or adjust its schedule. For data definitions, source rights and lineage see [the dataset catalog](DATASETS.md). For code navigation see the [Phase 3 field guide](learning/AEGIS_AI_Phase_03_Data_Ingestion_and_Airflow.pdf).

## 1. Open the system

Use PowerShell in `D:\AEGIS-AI`. Open [native Apache Airflow](http://127.0.0.1:8081/). The username is `admin`. If needed, run `./scripts/copy-airflow-password.ps1`, paste into the local login and clear your clipboard. Keep the local standalone logs private.

If stopped, start the services. Use the flags only on this machine with authorized local inputs. No startup is needed for a normal reload.

```powershell
Set-Location D:\AEGIS-AI
./scripts/start-storage.ps1
./scripts/start-ingestion.ps1 -IncludeIndia -IncludeLocalFeeds
```

Without those flags the private workflows are disabled. On the first start the script needs internet, Python 3.12 and Docker Desktop. It pins public files by checksum and installs DuckDB locally for the optional extracts. The host prepares files, MinIO archives them, PostgreSQL stores business rows and Airflow manages execution. Airflow stores its own metadata in SQLite on a persistent volume. This standalone setup is for local development.

## 2. Query the database

The business database is `aegis` inside the Docker container `aegis-storage-postgres-1`. Leave Windows PostgreSQL on port 5432 alone. The query script uses the container's existing Unix socket. It publishes no ports and needs no password pasted into the terminal. Anyone with Docker administration access is already privileged.

```powershell
./scripts/query.ps1 -Sql "SELECT count(*) FROM ecommerce.india_sales"
./scripts/query.ps1 -Sql "SELECT age_group,count(*) FROM crm.india_age_groups GROUP BY 1 ORDER BY 1"
./scripts/query.ps1 -Sql "SELECT dag_id,state,stage,error_reason FROM ops.dag_status ORDER BY 1"
./scripts/query.ps1
```

The last command opens interactive psql as `aegis_reader`. Use `\dn` to list schemas, `\dt retail.*` to list store tables, `\d+ retail.receipts` for columns and `\q` to quit. Finish SQL statements with a semicolon. The standard account reads business tables and operational metadata. It cannot update controls or read the separate mask table.

For authorized administration, start `./scripts/query.ps1 -Operator`. It uses `aegis_operator` with permissions to change controls and review status and inspect irreversible masks. Do not put credentials in SQL or DAG parameters.

Use the Airflow UI for scheduler metadata. MinIO holds files, and Qdrant currently holds Phase 2 check vectors. Neither is a SQL database. These optional PowerShell checks count the first page of archived files (up to 1,000) and the points in the test collection, using the existing private Docker network.

```powershell
docker exec aegis-storage-airflow-1 python -c "from ingest import archive,BUCKET; print(archive().list_objects_v2(Bucket=BUCKET,Prefix='snapshots/')['KeyCount'])"
docker compose -p aegis-storage -f compose.storage.yaml -f compose.ingestion.yaml run --no-deps --rm -T --entrypoint python check -c "from storage import vector,result; print(result(vector('GET'))['points_count'])"
```

## 3. Reload just one dataset

**Example — wholesale clients.** A user wants to verify the original 440 profiles after a suspected failed import. No other dataset needs to run.

1. Check `SELECT * FROM ops.dag_status WHERE dag_id='wholesale_full';` in psql. If already running, inspect that run first.
2. In Airflow, open **Dags**, search for **wholesale_full**, confirm it is unpaused and choose **Trigger**. Use the default settings for all available history, or pass the optional JSON below. Do not trigger both the UI and PowerShell versions of the same request.
3. Open **Runs**, select the new run, then **Graph**. Check **archive**, then **load_and_validate**. A retry has the same run ID and a new attempt number. The task log is the first place to check if a worker could not start.
4. Verify the run and count using the queries below. A successful replay can insert zero rows because the stable keys already exist.

```json
{"as_of":"2026-12-30","max_rejects":0}
```

Use these PowerShell commands to submit, wait and check the result.

```powershell
./scripts/reload-dataset.ps1 -Dataset wholesale -Mode full -AsOf 2026-12-30 -MaxRejects 0 -Wait
./scripts/query.ps1 -Sql "SELECT count(*) FROM wholesale.clients"
./scripts/query.ps1 -Sql "SELECT * FROM ops.dag_status WHERE dag_id='wholesale_full'"
```

Omit `-Wait` to return the run ID immediately. The 30-minute wait limit stops polling only. Check the same run before resubmitting. Substitute any dataset name from the catalog. For example, `-Dataset india_sales` reloads sales without reloading customers. Load referenced customers and products first on a new installation.

## 4. Choose daily, historical or repair work

| Need | How to run | Result |
| --- | --- | --- |
| Normal daily | `wholesale_daily` | Checks the baseline and unprocessed deliveries for the logical UTC day. Already committed files skip the row load. |
| Recover a missed date | `./scripts/reload-dataset.ps1 -Dataset india_sales -AsOf 2026-12-20 -Wait` | Checks only that delivery day plus the baseline. |
| Recover seven days | Add `-LookbackDays 7` | Includes the selected day and the previous six days. |
| Replay all available history | Trigger `<dataset>_full` manually | Rereads the baseline and all retained delivery folders through the selected day. Recreates missing keys and leaves existing keys in place. |
| Generate a fictional week | `./scripts/reload-dataset.ps1 -Dataset demo -AsOf 2026-05-07 -LookbackDays 7 -Wait` | Creates any missing service days for May 1–7. This example adds synthetic data. |

**A full load is an insert-only historical replay.** It does not truncate a table, delete extra rows or overwrite an existing key with changed values. A corrected value for a key that was already accepted requires a reviewed data correction. The date filter applies to delivery folders, not the original baseline's sale dates. Full demo runs include previously recorded simulated dates through the end date plus the requested window. Catchup is off and no source is a live sales API.

## 5. Provide a new daily file

1. Prepare an authorized, privacy-filtered CSV outside the incoming tree. Use the exact destination column names and order, excluding the automatic `synthetic` column. Run `\d ecommerce.india_sales` for the contract. Keep stable remapped keys and use ISO dates. Never put original customer files here.
2. Place the finished file atomically under `artifacts/phase3/incoming/deltas/<dataset>/<YYYY-MM-DD>/<schema>.<table>.csv`. Example path for sales is `artifacts/phase3/incoming/deltas/india_sales/2026-12-30/ecommerce.india_sales.csv`. Each folder can contain one CSV per allowed destination. Use the exact lowercase names. Only approved tables are processed. The demo is generated internally.
3. Trigger the daily DAG with that date or wait for its schedule. Check the new file in `ops.lineage`, then its receipt in `ops.loaded`. Keep committed deliveries in place. A different checksum at the same committed delivery path is rejected. Deliver a rejected row with a new date and the same missing business key.
4. A dated delivery is already in destination format. It does not rerun the host's raw CSV preparation. Baseline customer IDs are assigned by row position. Never reorder an existing baseline or infer matching IDs across sources.

## 6. Change a schedule, stop or resume a DAG

Use operator psql. Each mode has its own control row. This reversible example changes the time, parameters and enable switch in a transaction, then cancels the edit. For a lasting change use COMMIT in place of ROLLBACK.

```sql
BEGIN;
UPDATE ops.dag_control
SET daily_utc = '07:35', enabled = false,
    parameters = '{"lookback_days":7,"max_rejects":2}'
WHERE dag_id = 'wholesale_daily';
SELECT * FROM ops.dag_control WHERE dag_id = 'wholesale_daily';
ROLLBACK;
```

- All schedule times are UTC. The DAG processor refreshes the schedules on its next successful parse. Full runs always have a null schedule. Native pause is a second switch. Both switches must allow execution. Setting enabled to false blocks new tasks and the next stage. It does not kill an active database transaction.
- To resume, run `UPDATE ops.dag_control SET enabled=true WHERE dag_id='wholesale_daily';` and unpause the DAG if necessary. See `ops.control_history` for previous settings.
- Allowed parameters are `as_of` (ISO date), `lookback_days` (1–366) and `max_rejects` (0–1,000,000). Defaults are logical UTC date, 1 day and 1,000 rejects. Trigger parameters override control defaults. Avoid pinning `as_of` in daily defaults because the date will stop advancing. No arbitrary SQL, file paths or credentials are allowed.

## 7. Trace and troubleshoot

Use the following queries in reader psql. Filter by both DAG and run ID because several workflows may share a scheduled timestamp.

```sql
SELECT * FROM ops.dag_status WHERE dag_id='india_sales_daily';
SELECT attempt_id, run_id, try_no, stage, status, error_code, error_reason, details
FROM ops.run_log WHERE dag_id='india_sales_daily'
ORDER BY attempt_id DESC LIMIT 10;

SELECT r.run_id, s.logged_at, s.stage, s.status, s.reason
FROM ops.stage_log s JOIN ops.run_log r USING(attempt_id)
WHERE r.dag_id='india_sales_daily' ORDER BY s.event_id DESC LIMIT 20;

SELECT r.dag_id, r.run_id, l.origin, l.source_file, l.sha256,
       l.archive_key, l.transform, l.destination
FROM ops.lineage l JOIN ops.run_log r USING(attempt_id)
WHERE l.destination='ecommerce.india_sales' ORDER BY r.attempt_id DESC LIMIT 10;

SELECT issue_id, dataset, source_file, record_no, field_name, reason, review_status
FROM ops.quarantine WHERE review_status='open' ORDER BY issue_id DESC LIMIT 30;
```

| Symptom | Action |
| --- | --- |
| No attempt, disabled or missing date | Check the control row, native pause, local flags, time zone and scheduler. Manual runs can be triggered even if their task then skips. |
| Archive fails | Check the prepared file, manifest, checksum and MinIO health. Do not bypass checksums. |
| Load fails | Check the failed stage, parent records, field order, reject limit and PostgreSQL health. Uncommitted business writes roll back. |
| Successful run with rejects | Review the safe pointer, correct only the rejected input and supply a new dated file. With operator access, mark the issue reviewed or corrected after verification. |
| Airflow shows a failure with no SQL event | Check Airflow task logs. SQL logging begins inside Python. A scheduler, API or database outage before that point needs Airflow's own history. A killed worker may leave a running entry. |
| Rerun inserts zero | This is normal when committed files or existing keys are replayed. Check the file hash, row counts and data first. |

Operators can run `UPDATE ops.quarantine SET review_status='reviewed' WHERE issue_id=42;` after substituting the actual issue ID. The rejected value is deliberately absent. Use the fingerprint and record number to locate the approved source. CSV numbers count logical records including the header. A malformed header, broken file structure or missing parent is a batch-level issue.

## 8. Verification and maintenance

Run `./scripts/verify-ingestion.ps1` on the baseline after the enabled daily DAGs finish. The tests assert the original sample counts, so legitimate additional deliveries may require updating fixture expectations. Add `-RequireRetry` to check for a recorded successful retry on this installation. Rebuilding Airflow briefly interrupts the UI. To stop only Airflow, run `docker compose -p aegis-storage -f compose.storage.yaml -f compose.ingestion.yaml stop airflow`. Keep volumes and matching private secrets. Never commit source files, credentials or logs.

### Local acceptance on 2026-12-30

Airflow recorded 29 successful runs across 28 DAGs. Every dataset completed its scheduled and manual historical workflow. All 14 full replays together inserted zero additional rows on the populated baseline. A second daily wholesale run skipped the committed input. Airflow recovered a startup timeout on the online archive task. At verification the active lineage tables contained 21 file receipts and 120 input-to-table references.

The final check passed 19 container tests and three Windows preparation tests. The mixed-row test accepted two valid records, isolated one invalid amount and verified duplicate protection within a rolled-back test transaction. The operator transaction changed a time, parameters and enable switch, confirmed the audit record and rolled back. All 40,000 Indian customers had masked records and a usable age band. No real data was used in the malformed-row fixture.
