# Start one service directly on Windows. Resolve paths relative to this file
# so running the script from a different working directory still finds .env.
param([ValidateSet('api','frontend')][string]$Service = 'api')
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$config = Join-Path $repo '.env'
# Only import keys required by the selected process. The browser-facing
# service needs the public API address and never needs the model token.
$allowed = if ($Service -eq 'api') {
    @('LM_STUDIO_BASE_URL','LM_STUDIO_MODEL','LM_STUDIO_API_KEY','MODEL_TIMEOUT_SECONDS','CORS_ORIGINS')
} else {
    @('NEXT_PUBLIC_API_BASE_URL')
}
if (Test-Path -LiteralPath $config) {
    foreach ($line in Get-Content -LiteralPath $config) {
        if ($line -match '^([A-Z_]+)=(.*)$' -and $Matches[1] -in $allowed) {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim(), 'Process')
        }
    }
}
if ($Service -eq 'api') {
    # The Compose alias reaches the Windows host. Native Uvicorn is already there.
    if ($env:LM_STUDIO_BASE_URL -eq 'http://host.docker.internal:1234/v1') {
        $env:LM_STUDIO_BASE_URL = 'http://127.0.0.1:1234/v1'
    }
    Set-Location (Join-Path $repo 'backend')
    if (-not (Test-Path '.venv/Scripts/python.exe')) { throw 'Create the backend venv and install requirements first; see docs/PHASE_1.md.' }
    & .venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
} else {
    Set-Location (Join-Path $repo 'frontend')
    & npm.cmd run dev -- --hostname 127.0.0.1
}
if ($LASTEXITCODE -ne 0) { throw "$Service exited with code $LASTEXITCODE" }
