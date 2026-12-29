# Start an isolated local Airflow deployment. Only import Indian data on explicit request.
param([switch]$IncludeIndia, [switch]$IncludeLocalFeeds, [switch]$PrepareOnly)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'storage-common.ps1')
Push-Location (Join-Path $PSScriptRoot '..')
try {
    py -3.12 pipelines/fetch.py
    if ($LASTEXITCODE) {throw 'Source verification failed'}
    if ($IncludeIndia) {
        py -3.12 pipelines/local_india.py
        if ($LASTEXITCODE) {throw 'Local projection failed'}
    }
    if ($IncludeLocalFeeds) {
        if (!(Test-Path -LiteralPath artifacts/phase3/tools/duckdb)) {
            py -3.12 -m pip install --only-binary=:all: --no-cache-dir --target artifacts/phase3/tools duckdb==1.4.4
            if ($LASTEXITCODE) {throw 'Local reader installation failed'}
        }
        py -3.12 pipelines/local_domains.py
        if ($LASTEXITCODE) {throw 'Local domain preparation failed'}
    }
    if (!(Test-Path -LiteralPath artifacts/phase2/secrets/pg_owner)) {throw 'Run scripts/start-storage.ps1 first.'}
    $path=Join-Path (Get-Location) 'artifacts/phase3/secrets'
    if (!(Test-Path -LiteralPath $path)) {
        [IO.Directory]::CreateDirectory($path) | Out-Null
        Protect-StorageDirectory $path
        $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            foreach ($name in @('pg_ingest','object_ingest')) {
                $bytes=[byte[]]::new(24)
                $rng.GetBytes($bytes)
                $value=[BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
                $stream=[IO.File]::Open((Join-Path $path $name),[IO.FileMode]::CreateNew)
                try { $stream.Write([Text.Encoding]::ASCII.GetBytes($value),0,$value.Length) }
                finally { $stream.Dispose() }
            }
        } finally { $rng.Dispose() }
    }
    $env:AEGIS_INCLUDE_INDIA=if ($IncludeIndia) {'1'} else {'0'}
    $env:AEGIS_LOCAL_FEEDS=if ($IncludeLocalFeeds) {'1'} else {'0'}
    $files=@('-f','compose.ingestion.yaml')
    Invoke-StorageCompose @files config --quiet
    Invoke-StorageCompose @files up --wait --no-build -d postgres minio
    Invoke-StorageCompose @files run --rm --no-deps -T provision
    if (!$PrepareOnly) {
        Invoke-StorageCompose @files build airflow
        Invoke-StorageCompose @files up --no-build -d --wait --wait-timeout 240 airflow
    }
} finally {
    Remove-Item Env:AEGIS_INCLUDE_INDIA -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_LOCAL_FEEDS -ErrorAction SilentlyContinue
    Pop-Location
}
