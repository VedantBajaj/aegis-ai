# Start only Phase 2. The existing dashboard and LM Studio stay independent.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'storage-common.ps1')
Initialize-StorageCredentials
Invoke-StorageCompose config --quiet
Invoke-StorageCompose build minio check
Invoke-StorageCompose up -d --no-build --wait --wait-timeout 150 postgres qdrant minio
Invoke-StorageCompose run --rm --no-deps -T migrate
Write-Output 'Storage is ready. Run scripts/verify-storage.ps1 to test all three stores.'
