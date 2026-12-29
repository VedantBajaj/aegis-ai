# Run interactively only when signing in to the native Airflow UI.
# This sends the generated local login to the Windows clipboard without displaying it.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'storage-common.ps1')
$overlay = Join-Path $PSScriptRoot '../compose.ingestion.yaml'
$login = Invoke-StorageCompose -f $overlay exec -T airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated | ConvertFrom-Json | Select-Object -ExpandProperty admin
if (!$login -or $login -is [array]) { throw 'Could not identify the Airflow login.' }
Set-Clipboard -Value $login
Remove-Variable login
Write-Host 'Paste the password for admin at http://127.0.0.1:8081/ and clear your clipboard afterwards.'
