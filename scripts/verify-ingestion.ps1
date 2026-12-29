# Run the checked-out tests against the running image, preserving the scheduler and its history.
param([switch]$RequireRetry)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'storage-common.ps1')
$overlay = Join-Path $PSScriptRoot '../compose.ingestion.yaml'
$flag = if ($RequireRetry) { '1' } else { '0' }
$id = Invoke-StorageCompose -f $overlay ps -q airflow
if (!$id -or (docker port $id 8080/tcp) -ne '127.0.0.1:8081') { throw 'Check Airflow port mapping.' }
$health = Invoke-RestMethod http://127.0.0.1:8081/api/v2/monitor/health -TimeoutSec 10
if ($health.scheduler.status -ne 'healthy') { throw 'Airflow scheduler is unhealthy.' }
Get-Content (Join-Path $PSScriptRoot '../pipelines/tests/test_ingestion.py') -Raw |
    docker exec -i -e "VERIFY_RETRY=$flag" $id python -
if ($LASTEXITCODE) { throw 'Phase 3 verification failed.' }
