# Phase 1 local platform

This milestone provides the API/UI foundation and an LM Studio adapter. Orders remain explicitly mock data. No database, RAG, SQL generation, pipeline recovery, or agent execution is implemented in Phase 1.

## Start with Docker Desktop

Requirements include a running Linux Docker Desktop engine, Compose, and LM Studio on the Windows host. Load a chat model. Keep **Serve on Local Network** off and start the HTTP server on loopback. Get the exact model ID from `/v1/models`. A listed model still needs an inference smoke test.

From the repository root in PowerShell:

```powershell
lms server status
# When stopped, start with a local-only binding
lms server start --port 1234 --bind 127.0.0.1
Get-NetTCPConnection -State Listen -LocalPort 1234 | Select-Object LocalAddress,LocalPort
# Confirm only 127.0.0.1 is listed. If running on all interfaces, stop the
# server with lms server stop when clients can be interrupted, then start as above.
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
notepad .env
# Set LM_STUDIO_MODEL to the exact loaded chat model ID.
# Set LM_STUDIO_API_KEY if server authentication is enabled.
docker version
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Open http://127.0.0.1:3000. API documentation is at http://127.0.0.1:8000/docs.

Use one frontend at a time. If Compose already owns 3000, rebuild it with `docker compose up -d --build --wait frontend`. A second dev server on 3001 has a different browser origin and the default API rejects it. Native dev now pins 3000 and exits on a conflict. To switch both services to native mode, first run `docker compose stop` in this project.

The browser calls the loopback-published API. The API container uses `LM_STUDIO_BASE_URL` from the local configuration, defaulting to `http://host.docker.internal:1234/v1`. Container localhost refers to the container itself. Check the server binding, Docker host routing, authentication and firewall scope if the host is unreachable. Restrict LM Studio to trusted clients. Keep the unauthenticated UI and API bound to loopback. CORS controls browser access only.

Compose health checks use liveness so the dashboard remains usable when the model is offline. `/ready` independently returns 503 until the configured model is listed. Readiness lists models; it does not perform inference on every probe. Single-process API generation is bounded to one request at a time; excess concurrent requests receive 429. Do not add workers without revisiting that bound.

## Native development

For this checkout, `.env` uses the Docker Desktop host alias and the configured model ID. Start the API and frontend in two separate PowerShell terminals from the repository root:

```powershell
./scripts/start-native.ps1 -Service api
# Second terminal:
./scripts/start-native.ps1 -Service frontend
```

The wrapper reads supported keys from `.env`. For the native API it maps the default Compose URL `http://host.docker.internal:1234/v1` to `http://127.0.0.1:1234/v1` in the process environment. Custom URLs remain unchanged. The setup below is for a fresh checkout.

Python 3.12 and Node 24 were used for this implementation. Use a working Python installation, not an unresolvable Windows Store alias. From the repository root:

```powershell
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
$env:LM_STUDIO_BASE_URL = 'http://127.0.0.1:1234/v1'
$env:LM_STUDIO_MODEL = 'YOUR_ACTUAL_CHAT_MODEL_ID'
# If needed, set LM_STUDIO_API_KEY in the process environment; never commit it.
Set-Location backend
.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal, from the repository root:

```powershell
Set-Location frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```

Native Python reads process environment variables; it does not automatically load the Compose `.env`. Browser `NEXT_PUBLIC_API_BASE_URL` is public and is baked into production builds; rebuild after changing it. Backend tokens stay on the backend. No font downloads are needed during the frontend build.

## Checks

```powershell
# From backend:
.venv/Scripts/python.exe -m unittest discover -s tests -v
# From frontend:
npm run lint
./node_modules/.bin/tsc.cmd --noEmit
node --test tests/api.test.mjs
npm run build
# From repo root, with a real model running:
$env:LM_STUDIO_BASE_URL = 'http://127.0.0.1:1234/v1' # replace with the Windows-reachable URL
$env:LM_STUDIO_MODEL = 'YOUR_ACTUAL_CHAT_MODEL_ID'
./scripts/verify-phase1.ps1
docker compose stop
docker compose up -d --wait
./scripts/verify-phase1.ps1
# Optional browser suite, using Python with Playwright and Chromium installed
python scripts/check-dashboard.py
```

Backend tests start actual HTTP API and model-stub listeners on ephemeral loopback ports. They verify schema validation, success, readiness failure/recovery, timeout, malformed/oversized provider output, sanitized errors, unavailable server, CORS and concurrency. Stub tests do not prove real inference. The standard-library unittest runner avoids adding a test-only dependency; pytest can also collect these tests if installed.

The smoke script uses process variables or explicit `-ModelBase` and `-Model` arguments. Use the same model and server as the API. The script and adapter append `/no_think` only for `qwen/qwen3-4b` because this model exhausted a 64-token test before producing an answer. The direct check fails on a cutoff. The API retries a cutoff once with a shorter-answer instruction. The original guide's generic 64-token example may fail with this model.

The browser suite uses Python Playwright (tested with 1.55.0 and Chromium). If needed, install it in a separate test environment with `python -m pip install playwright==1.55.0` and `python -m playwright install chromium`. It checks 1440 × 900 and 390 × 844, injects failure responses, then uses real services for recovery and chat. Screenshots go to ignored `artifacts/phase1/`.

For a real outage drill, select **Refresh data**, run `docker compose stop api`, and refresh again in the same tab. Confirm stale values. Run `docker compose up -d --wait api` and refresh to recover. Select **Check model** and **Send question** separately. To test an actual provider outage when LM Studio can be interrupted, stop its server and check the failure and retained prompt. Restart it and retry. Record settings and repeated cold/warm measurements before claiming a benchmark.

## Design choices and limits

- Modular FastAPI app: routes/schema in `app/api.py`, config in `app/config.py`, provider calls in `app/model.py`. Keep future assistants behind independent authorization boundaries.
- The API makes at most one automatic retry for generation timeouts, oversized responses or token cutoffs. Both attempts share a 122-second budget and one generation lock. See the [code guide](CODE_GUIDE.md#how-automatic-retry-works) for the retry rules.
- Request logs contain generated request IDs, route, status and latency. They omit prompts, credentials and provider response bodies. Model errors are sanitized.
- Dependencies are pinned to installed versions used for tests. A clean network install and Linux container build still need verification; version pins alone are not proof of reproducibility. Docker base image tags are not digest-pinned.
- API/UI runtime memory is limited to 512 MiB each in Compose. Build-time memory and host model memory are separate. Tune only after measuring the machine.
- Local development only: production authentication, comprehensive request-rate/body limits, persistent storage and hardening belong to later phases.

See `PHASE_1_STATUS.md` for observed results and remaining acceptance gates.
