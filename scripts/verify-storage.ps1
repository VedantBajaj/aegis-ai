# Use one ID before and after the optional interruption so stale data cannot pass.
param([switch]$Recreate)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'storage-common.ps1')

# Confirm every requested store is healthy and has no published host ports.
function Get-StorageContainers {
    $ids = @{}
    foreach ($service in 'postgres','qdrant','minio') {
        $id = Invoke-StorageCompose ps -q $service
        if (!$id) { throw "Missing $service. Start storage first." }
        $status = docker inspect --format '{{.State.Health.Status}} {{len .HostConfig.PortBindings}}' $id
        if ($LASTEXITCODE -ne 0 -or $status -ne 'healthy 0') { throw "Unexpected readiness or ports for $service." }
        $ids[$service] = $id
    }
    return $ids
}

$before = Get-StorageContainers
Invoke-StorageCompose run --rm --no-deps -T --entrypoint python check -m unittest -v test_storage
$run = [guid]::NewGuid().ToString()
Invoke-StorageCompose run --rm --no-deps -T check write $run
Invoke-StorageCompose run --rm --no-deps -T check denied
if ($Recreate) {
    # Keep the named volumes. Do not run migrations or writes before the read.
    Invoke-StorageCompose up -d --no-build --force-recreate --wait --wait-timeout 150 postgres qdrant minio
    $after = Get-StorageContainers
    foreach ($name in $before.Keys) {
        if ($before[$name] -eq $after[$name]) { throw "$name was not recreated." }
    }
    Invoke-StorageCompose run --rm --no-deps -T check read $run
    Write-Output 'PASS all three containers replaced with data intact'
}
