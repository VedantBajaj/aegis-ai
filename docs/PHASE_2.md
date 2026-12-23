# Phase 2 | Data infrastructure and persistence

Read the [learning guide](learning/AEGIS_AI_Phase_02_Data_Infrastructure_and_Persistence.pdf) for the architecture and acceptance criteria. This phase uses synthetic checks only. The dashboard retains its sample order totals. FastAPI and LM Studio receive no database credentials.

## Run locally

Use PowerShell from the repository root with Docker Desktop running Linux containers. The script uses a separate Compose project named `aegis-storage`. It does not use a native Windows PostgreSQL server. Leave the Phase 1 stack running if you want to use the dashboard.

```powershell
./scripts/start-storage.ps1
docker compose -f compose.storage.yaml ps
./scripts/verify-storage.ps1
```

The first run downloads images and builds MinIO from source. Allow time and free space on the Docker disk for Go and its build cache. The installed Go compiler stays in the build stage. Subsequent starts reuse Docker's cache. The PostgreSQL data directory uses the layout for major version 17. Plan a database upgrade before changing the major image tag.

To verify persistence, choose a time when a short interruption to these three services is acceptable.

```powershell
./scripts/verify-storage.ps1 -Recreate
```

The script creates a fresh UUID, writes synthetic fixtures, verifies them, checks access denial and replaces only the storage containers. It checks all three IDs changed before reading the original fixtures again. Each test retains a small row, two points and an object for later inspection. To read an existing run, paste the UUID from a successful check when prompted.

```powershell
$run = Read-Host 'Run UUID'
docker compose -f compose.storage.yaml run --rm --no-deps -T check read $run
```

Stop storage with `docker compose -f compose.storage.yaml stop`. Rerun the startup script to resume. Preserve the volumes and credential files together. Removing a named volume discards its records. A successful recreation check does not cover backup and restore.

## Where to make changes

| File | Role |
| --- | --- |
| [compose.storage.yaml](../compose.storage.yaml) | Declares the private network, service health checks, memory limits, secret mounts and three named volumes. |
| [storage-common.ps1](../scripts/storage-common.ps1) | `Invoke-StorageCompose` targets the storage project. `Initialize-StorageCredentials` creates independent random secret files once and rejects a partial set. |
| [start-storage.ps1](../scripts/start-storage.ps1) | Builds the local images, waits for the three services and runs the migration job. |
| [storage.py](../storage/client/storage.py) | `connect`, `vector` and `objects` talk to the stores. `migrate` checks history with `pending`. `write`, `read` and `denied` check the data and permissions. |
| [First migration](../storage/client/migrations/001_storage_checks.sql) | Creates the receipt table and grants the probe SQL role SELECT and INSERT. Add the next numbered file to change the schema. Editing an applied migration fails the checksum check. |
| [verify-storage.ps1](../scripts/verify-storage.ps1) | `Get-StorageContainers` requires healthy services and zero published ports. The script runs [client unit tests](../storage/client/test_storage.py) and live checks. |
| [Client image](../storage/client/Dockerfile) | Installs [client dependencies](../storage/client/requirements.txt) and runs short-lived Python jobs as a non-root user. |
| [MinIO image](../storage/minio/Dockerfile) | Builds the [upstream release](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z) in Docker and copies the binary to the runtime image. |

## Access boundaries and troubleshooting

- The service names `postgres`, `qdrant` and `minio` resolve inside the internal network only. There are no published storage ports. The dashboard, API and model stay outside. Credentials and traffic stay within the local Docker trust boundary. The internal connections use plaintext.
- PostgreSQL uses separate owner and probe credentials. The isolated test job has full local Qdrant and MinIO test-store keys so it can create the test collection and bucket. Keep these keys away from future user-facing clients. The [MinIO community repository](https://github.com/minio/minio) is archived. Reassess maintenance and access controls before connecting production data.
- Keep `artifacts/phase2/secrets/` private and backed up. Never commit it. Restoring only some of the files can lock out the client. PostgreSQL reads initial credentials when the database is first created. Rotating a password requires updating the corresponding database role.
- If startup fails, check `docker compose -f compose.storage.yaml ps -a`. Check Docker capacity and service health before retrying. Use `docker compose -f compose.storage.yaml config --quiet` to validate configuration without printing values.
- A successful HTTP readiness probe alone cannot prove correct data. A failed login counts as a negative test only when the server rejects the credentials. A timeout or connection error fails verification.

## Observed results on 2026-12-23

| Check | Observed on Docker Desktop |
| --- | --- |
| Setup | PostgreSQL 17.12, Qdrant v1.21.0 and the MinIO source build became healthy. Docker reported an internal network and no published ports for all three stores. Windows PostgreSQL remained running on its original port. |
| Migrations | The first run applied one migration. Repeat runs applied zero, including after restarting Docker Desktop. |
| Access | All three stores rejected deliberately incorrect credentials. The SQL probe could not delete receipts, create schema objects or write migration history. |
| Persistence | Five unit tests passed. The live test checked one row, two ranked vectors and exact object bytes. All three container IDs changed. The original UUID passed the same reads without reseeding. |
| Failure and recovery | Stopping Qdrant caused a read to exit 1 with a name resolution error. The API still served health and mock orders. Restarting Qdrant restored the original checks without a write. |
| Phase 1 regression | 19 backend and eight frontend tests passed. After Docker restarted, the live smoke test passed direct and API generation, health, readiness, sample orders and dashboard HTTP. |

These tests cover local storage and service isolation. Real ingestion, semantic retrieval, backups, production security and capacity testing remain outside this milestone.
