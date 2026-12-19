param(
    [string]$ApiBase = 'http://127.0.0.1:8000',
    [string]$UiBase = 'http://127.0.0.1:3000',
    [string]$ModelBase = 'http://127.0.0.1:1234/v1',
    [string]$Model = $env:LM_STUDIO_MODEL
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Model)) { throw 'Set LM_STUDIO_MODEL to an actual loaded chat model ID.' }
$headers = @{}
if ($env:LM_STUDIO_API_KEY) { $headers.Authorization = 'Bearer ' + $env:LM_STUDIO_API_KEY }
$models = Invoke-RestMethod "$ModelBase/models" -Headers $headers -TimeoutSec 10
if ($Model -notin $models.data.id) { throw 'Configured model was not listed by LM Studio.' }
$payload = @{ model=$Model; messages=@(@{ role='user'; content='Explain SQL in one sentence.' }); max_tokens=64; stream=$false } | ConvertTo-Json -Depth 5
$watch = [System.Diagnostics.Stopwatch]::StartNew()
$direct = Invoke-RestMethod "$ModelBase/chat/completions" -Method Post -Headers $headers -ContentType 'application/json' -Body $payload -TimeoutSec 120
$watch.Stop()
if ([string]::IsNullOrWhiteSpace($direct.choices[0].message.content)) { throw 'Host inference returned no content.' }
Write-Output "Host inference PASS ($($watch.ElapsedMilliseconds) ms; model: $Model)"
if ((Invoke-RestMethod "$ApiBase/health" -TimeoutSec 10).status -ne 'alive') { throw 'API liveness failed.' }
if ((Invoke-RestMethod "$ApiBase/ready" -TimeoutSec 10).status -ne 'ready') { throw 'API readiness failed.' }
$summary = Invoke-RestMethod "$ApiBase/api/orders/summary" -TimeoutSec 10
if ($summary.source -ne 'mock' -or $summary.total_orders -ne 150 -or $summary.total_revenue -ne 12500.5) { throw 'Mock summary contract failed.' }
$reply = Invoke-RestMethod "$ApiBase/api/chat" -Method Post -ContentType 'application/json' -Body (@{question='Explain SQL in one sentence.';max_tokens=64}|ConvertTo-Json) -TimeoutSec 130
if ([string]::IsNullOrWhiteSpace($reply.answer) -or $reply.source -ne 'local_model' -or $reply.model -ne $Model) { throw 'API model response failed.' }
if ((Invoke-WebRequest $UiBase -UseBasicParsing -TimeoutSec 15).StatusCode -ne 200) { throw 'UI failed.' }
Write-Output 'API liveness/readiness, mock schema, model inference and UI HTTP checks PASS.'
Write-Output 'When the API is running in Compose, its successful inference verifies the container-to-host model path.'
Write-Output 'Still perform the browser failure/recovery and Compose restart checks in docs/PHASE_1.md.'
