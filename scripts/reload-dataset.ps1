# Request one native Airflow run. Defaults to daily, with optional non-secret overrides.
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-z_]+$')][string]$Dataset,
    [ValidateSet('daily','full')][string]$Mode='daily',
    [ValidatePattern('^\d{4}-\d{2}-\d{2}$')][string]$AsOf,
    [ValidateRange(1,366)][int]$LookbackDays,
    [ValidateRange(0,1000000)][int]$MaxRejects,
    [switch]$Wait
)
$ErrorActionPreference = 'Stop'
$conf = @{}
if ($AsOf) {
    [void][datetime]::ParseExact($AsOf, 'yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture)
    $conf.as_of = $AsOf
}
if ($PSBoundParameters.ContainsKey('LookbackDays')) { $conf.lookback_days = $LookbackDays }
if ($PSBoundParameters.ContainsKey('MaxRejects')) { $conf.max_rejects = $MaxRejects }
$payload = $conf | ConvertTo-Json -Compress
$flag = if ($Wait) { 'wait' } else { 'submit' }
$payload | docker exec -i aegis-storage-airflow-1 python /opt/phase3/reload_dataset.py $Dataset $Mode $flag
if ($LASTEXITCODE) { throw 'Reload failed. Inspect Airflow and ops.latest.' }
