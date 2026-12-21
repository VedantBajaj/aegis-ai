# Test a running stack from Windows. Use a direct provider call first to help
# distinguish a model problem from a Docker routing or backend problem.
param(
    [string]$ApiBase = 'http://127.0.0.1:8000',
    [string]$UiBase = 'http://127.0.0.1:3000',
    [string]$ModelBase = $env:LM_STUDIO_BASE_URL,
    [string]$Model = $env:LM_STUDIO_MODEL
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($ModelBase)) { $ModelBase = 'http://127.0.0.1:1234/v1' }
$ModelBase = $ModelBase.TrimEnd('/')
if ([string]::IsNullOrWhiteSpace($Model)) { throw 'Set LM_STUDIO_MODEL to an actual loaded chat model ID.' }
$headers = @{}
if ($env:LM_STUDIO_API_KEY) { $headers.Authorization = 'Bearer ' + $env:LM_STUDIO_API_KEY }
$models = Invoke-RestMethod "$ModelBase/models" -Headers $headers -TimeoutSec 10
if ($Model -notin $models.data.id) { throw 'Configured model was not listed by LM Studio.' }
# Use the same short question twice. Only the direct request needs the Qwen
# control suffix here because the adapter adds it for the API request.
$question = 'Explain SQL in one sentence.'
$directQuestion = if ($Model -ceq 'qwen/qwen3-4b') { "$question`n/no_think" } else { $question }
$payload = @{ model=$Model; messages=@(@{ role='user'; content=$directQuestion }); max_tokens=64; stream=$false; temperature=0.2 } | ConvertTo-Json -Depth 5
$watch = [System.Diagnostics.Stopwatch]::StartNew()
$direct = Invoke-RestMethod "$ModelBase/chat/completions" -Method Post -Headers $headers -ContentType 'application/json' -Body $payload -TimeoutSec 120
$watch.Stop()
if ([string]::IsNullOrWhiteSpace($direct.choices[0].message.content) -or $direct.choices[0].finish_reason -eq 'length') { throw 'Host inference returned no complete answer.' }
Write-Output "Host inference PASS ($($watch.ElapsedMilliseconds) ms; model: $Model)"
# Liveness, model availability and sample correctness are separate checks.
if ((Invoke-RestMethod "$ApiBase/health" -TimeoutSec 10).status -ne 'alive') { throw 'API liveness failed.' }
if ((Invoke-RestMethod "$ApiBase/ready" -TimeoutSec 10).status -ne 'ready') { throw 'API readiness failed.' }
$summary = Invoke-RestMethod "$ApiBase/api/orders/summary" -TimeoutSec 10
if ($summary.source -ne 'mock' -or $summary.total_orders -ne 150 -or $summary.total_revenue -ne 12500.5) { throw 'Mock summary contract failed.' }
# Leave room for the API's catalog probe and both generation attempts.
$reply = Invoke-RestMethod "$ApiBase/api/chat" -Method Post -ContentType 'application/json' -Body (@{question=$question;max_tokens=64}|ConvertTo-Json) -TimeoutSec 130
if ([string]::IsNullOrWhiteSpace($reply.answer) -or $reply.source -ne 'local_model' -or $reply.model -ne $Model) { throw 'API model response failed.' }
Write-Output "API generation PASS ($($reply.latency_ms) ms, retried=$($reply.retried))"
$ui = Invoke-WebRequest $UiBase -UseBasicParsing -TimeoutSec 15
if ($ui.StatusCode -ne 200 -or $ui.Content -notmatch 'AI playground') { throw 'Expected the redesigned dashboard. Rebuild the frontend.' }
Write-Output 'API liveness/readiness, mock schema, model inference and UI HTTP checks PASS.'
Write-Output 'When the API is running in Compose, its successful inference verifies the container-to-host model path.'
Write-Output 'Still perform the browser failure/recovery and Compose restart checks in docs/PHASE_1.md.'
