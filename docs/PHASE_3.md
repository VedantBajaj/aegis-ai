# Phase 3 · Enterprise commerce ingestion

The daily `enterprise_ingestion` DAG archives snapshots in Phase 2 MinIO, loads PostgreSQL and creates a fictional service day. The dashboard still shows mock orders. Neither the model nor Qdrant receives transaction data. This is a local learning deployment.

## Run and inspect

From PowerShell in `D:\AEGIS-AI` with Docker Desktop and Python 3.12, start storage if needed, then choose the public or local-inclusive launch.

```powershell
./scripts/start-storage.ps1
./scripts/start-ingestion.ps1
```

For **this machine's authorized local bundles**, use `./scripts/start-ingestion.ps1 -IncludeIndia -IncludeLocalFeeds` instead of the second line. The flags are independent. The first download and Docker build need internet. `-PrepareOnly` verifies inputs and provisions storage without launching a new scheduler. A previous running scheduler keeps its existing configuration.

1. Open [Apache Airflow](http://127.0.0.1:8081/). Run `./scripts/copy-airflow-password.ps1` to copy the generated password for `admin` to your Windows clipboard. Paste it only into the local sign-in and clear the clipboard afterward. Treat clipboard history, the Airflow volume and standalone logs as private.
2. Choose **Dags → enterprise_ingestion**. Check the selected run in Graph or Grid. Airflow starts unpaused, runs at midnight UTC with catchup off and allows one task at a time to conserve memory. A green scheduler health check can precede the first completed DAG.
3. Run `./scripts/verify-ingestion.ps1` after success. For a new manual run, use Trigger in Airflow. The task date comes from logical date or run-after time. Selecting the same day must leave existing rows unchanged.
4. To stop only ingestion, run `docker compose -p aegis-storage -f compose.storage.yaml -f compose.ingestion.yaml stop airflow`. Keep the named volumes and matching files in the ignored `artifacts/phase2/secrets` and `artifacts/phase3/secrets` folders.

## Follow the data through the files

| File | What it controls |
| --- | --- |
| `pipelines/sources.json`, `fetch.py` | Public URLs, licenses, archive members and expected SHA-256 values. `fetch` downloads missing files, `validate` rejects changes. |
| `pipelines/local_india.py` | `FIELDS` is the allowlist. `project` replaces local keys and validates links. `prepare` publishes an immutable local copy under ignored incoming files. |
| `compose.ingestion.yaml`, `pipelines/Dockerfile` | Run pinned Airflow with its development SQLite metadata on a named volume. The native web port is bound to 127.0.0.1. The storage network stays private. No custom dashboard. |
| `pipelines/setup/provision.py`, `001_domains.sql` | `provision_sql` applies a checksummed schema once. `provision_archive` limits the loader to a separate MinIO bucket. Administrative storage keys go only to the one-shot provisioning job. |
| `pipelines/dags/enterprise.py` | `enterprise` connects the six tasks. `stage` must pass before the four loads. `daily_demo` waits for all four. With the optional source disabled, its task returns disabled and succeeds. |
| `pipelines/ingest.py` | `archive_inputs` saves content-addressed files. `load_source` dispatches to `online`, `pos`, `wholesale` or `india`. `commit_batch` locks one key, skips identical inputs and commits the data and receipt together. |
| Same module | `scenario` builds the demo links, orders and refunds. `events` generates bookings and cases by UTC date. `generated` archives the synthetic JSON before insertion. `run_demo` freezes the bridge after its initial load. |
| `scripts/verify-ingestion.ps1`, `pipelines/tests/test_ingestion.py` | Check the running scheduler, task history, archive, SQL rows, role boundaries, rollback and deterministic replay. |

## Who owns which data

A domain is a PostgreSQL schema with a read-only group named `team_<schema>`. These groups have no login. Assigning actual staff access is separate. The ingestion account reads and inserts across domains. Each source has its own keys.

| Team schema | Record meaning and limits |
| --- | --- |
| ecommerce | `invoices` and `lines` keep cancellations, signed quantities and GBP prices. Missing customer IDs stay null. Optional `india_sales` links local orders to customer and product keys. |
| retail | `outlets`, `receipts` and `items` describe three outlets. Receipt totals stay at receipt level. Exact name plus variant resolves each item. An outlet receipt may include delivery. |
| crm | `web_customers` and optional `india_customers` belong to separate systems. Local customer records retain only a remapped ID and tier. |
| catalog | `web_products`, `pos_products`, optional `india_products` and `india_brands`. Stock is a snapshot, not a movement history. |
| wholesale | `clients` stores one anonymous profile per source row with annual category spend. Do not count these as invoices. |
| demo | `accounts` joins 24 samples by position solely for training. These are invented relationships. `orders` contains two fictional orders. |
| services | Four synthetic `offerings` cover delivery, installation, extended warranty and returns. Each demo day has 24 `bookings`. |
| support | Twelve synthetic `tickets` link to bookings per day. Eight have a resolution time and four remain open. |
| finance | Three fictional USD `refunds` reference the two demo orders. Pending and completed states remain distinct. |
| ingest | `versions`, `batches` and `files` retain migration digest, first committing run, counts, source rights, object key and checksum. Airflow records attempts separately. |

Synthetic tables enforce `synthetic=true`. No matching of identities across unrelated businesses is claimed. The initial bridge references Indian orders only if loaded at creation. Changing the flag neither purges prior local records nor rewrites existing links. Never sum amounts across sources with different or unspecified units.

## Source credits and handling

The following public snapshots use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). AEGIS normalizes keys and types, separates tables and adds explicitly synthetic training records. No author endorsement is implied.

- Daqing Chen (2015), [Online Retail](https://archive.ics.uci.edu/dataset/352/online+retail), UCI, DOI 10.24432/C5BW33. UK invoice lines from 2010–2011.
- M. Cardoso (2013), [Wholesale customers](https://archive.ics.uci.edu/dataset/292/wholesale+customers), UCI, DOI 10.24432/C5030X. Annual amounts in source units.
- Mychael Maoeretz Engel, Ford Lumban Gaol, Aditya Kurniawan and Widodo Budiharto (2025), [Anonymous Transactional Dataset v1](https://data.mendeley.com/datasets/kcgf45y24m/1), Mendeley Data, DOI 10.17632/kcgf45y24m.1. Indonesian outlet receipts and catalog. No currency conversion.

The user approved local processing of selected commerce, grocery, synthetic claims and taxi sources. External redistribution rights are unverified. Original customer IDs, names, contact details, birthdays, addresses and review text are excluded. Remapped records are still private. No data files, raw or projected, belong in Git. Only aggregate counts appear in verification.

## Optional local DAG

`-IncludeLocalFeeds` installs DuckDB 1.4.4 under ignored project tools. `pipelines/local_domains.py` prepares four private extracts on Windows. The originals stay in their own directories. On later starts `prepare` verifies cached extracts, without rescanning the original directories for newer files. Introduce new versions deliberately. Do not edit a committed snapshot.

`pipelines/dags/local_feeds.py` schedules **local_domain_ingestion** at 00:15 UTC. Wait for both DAGs to finish before verifying. `pipelines/extended.py` maps allowlisted tables to the four roles defined through `pipelines/setup/002_local.sql` and the provisioner. Each task archives its own files, checks the CSV header and row count and commits separately. A green task may indicate a verified replay. Inspect its return status and the first run in `ingest.batches`.

| Domain | Local files and meaning |
| --- | --- |
| market | From `D:\data_analysis_prac`, keep 1,000,123 global commerce rows with 991,930 order groups. The support flag records the presence of a ticket, without ticket text. Keep 102,771 customer purchase rows from `cust.zip`, 226 orders and 420 lines from `indo.zip` and 30,000 explicitly synthetic transactions from the practice tables. Treat keys as local to each set. Duplicate ZIP and workbook copies are excluded. |
| grocery | All six CSVs in `D:\instacart\archive` contribute. The 49,688 catalog rows retain department, aisle and counts covering 33,819,106 item rows, including 1,384,617 training rows. Order groups cover 3,421,083 order headers including test orders. Counts do not preserve individual baskets. |
| claims | Read only the CMS SynPUF sample and four daily synthetic CSVs under `D:\healthcare-claims-data-platform\data`. Keep monthly counts and amounts with separate feed names. 66,773 inpatient rows, 790,790 outpatient rows, 343,644 beneficiary-year rows and 3,000 daily rows. The 11,325 claim rows without usable start dates retain an unknown period. No clinical or beneficiary columns are exported. |
| mobility | Use the May 2026 yellow taxi Parquet in `D:\NYC_TAXI` once. Group 4,090,836 trips by day, pickup hour, zone and payment type. Fourteen rows outside the month or lacking a usable date retain null pickup day. The CSV copy is excluded. |

These independent domains do not assert relationships between healthcare beneficiaries, taxi riders and retail customers. Only the demo schema creates fictional links. The local DuckDB work reduces the volume of sensitive detail before it reaches Docker.

## Recovery and acceptance

A retry can arrive after a successful commit. To demonstrate this once on a fresh installation, wait for initial success, then run the following. Skip the trigger if that run ID or logical date already exists.

```powershell
docker exec aegis-storage-airflow-1 airflow dags trigger -r retry_probe_phase3 -l 2026-05-02T00:00:00+00:00 enterprise_ingestion
# After the DAG finishes
./scripts/verify-ingestion.ps1 -RequireRetry
```

Only manual IDs beginning with `retry_probe_` inject the failure after committing the daily batch. Attempt two runs after a ten-second delay and recognizes the same batch. The static inputs are pinned snapshots, not live sales feeds. Every new day adds only synthetic events. A changed checksum, broken link or schema mismatch requires input review. Preserve the old snapshot and use a new migration for a deliberate revision. An archived object may exist without a committed batch after a failure. Check the SQL receipt before treating an object as loaded.

[Airflow standalone](https://airflow.apache.org/docs/apache-airflow/stable/start.html) is for local development. Production scheduling, backups, real identity federation, analytical models and assistant access are outside this phase.

### Observed locally on 2026-12-29

The enterprise DAG and retry drill passed all six tasks. The drill committed its day on try one and succeeded on try two. The four local domain tasks passed too. Verification passed 15/15 tests with both options enabled. The two dates contained 48 bookings and 24 tickets total. Source reconciliation found 541,909 online lines on 25,900 invoices, 53,820 store receipts with 61,973 items, 440 wholesale profiles and 250,000 authorized Indian orders across 40,000 customers, 2,000 products and 33 brands. All Indian orders joined their customer and product. 135,080 web lines retained unknown customers.

The archive checksums matched. The ingestion user was denied access to the Phase 2 checks bucket. All 14 group roles passed SQL boundaries. A deliberately orphaned refund rolled back its transaction. Five Phase 2 tests and storage probes also passed. The Phase 1 order endpoint still returned its labeled mock summary.

The standalone API temporarily timed out on the enterprise replay and was still starting when the first market task ran. Both recovered automatically on attempt two. Allow the health check to finish before manually triggering work. Review Graph and task logs if retries are exhausted. Keep the local standalone logs private.
