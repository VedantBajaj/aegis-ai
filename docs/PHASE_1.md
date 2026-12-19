# Phase 1 local platform

This milestone provides the API/UI foundation and an LM Studio adapter. Orders remain explicitly mock data. No database, RAG, SQL generation, pipeline recovery, or agent execution is implemented in Phase 1.

## Start with Docker Desktop

Requirements: a running Linux Docker Desktop engine, Compose, and LM Studio on the Windows host. Load a chat model and start its OpenAI-compatible server. Get the exact model ID from its `/v1/models` endpoint. A listed model can still be unsuitable for chat; the inference smoke test is required.

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env # only when .env does not already exist
notepad .env
# Set LM_STUDIO_MODEL to the exact loaded chat model ID.
# Set LM_STUDIO_API_KEY if server authentication is enabled.
docker version
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Open http://127.0.0.1:3000. API documentation is at http://127.0.0.1:8000/docs.

The browser calls the loopback-published API. The API container calls `host.docker.internal:1234`, not its own localhost. If this connection fails, check LM Studio bind settings, Docker host routing, authentication and firewall scope. Do not expose LM Studio to an unrestricted network. The API and UI are a local development setup without application authentication; keep loopback port bindings. CORS is not authorization.

Compose health checks use liveness so the dashboard remains usable when the model is offline. `/ready` independently returns 503 until the configured model is listed. Readiness lists models; it does not perform inference on every probe. Single-process API generation is bounded to one request at a time; excess concurrent requests receive 429. Do not add workers without revisiting that bound.

## Native development

For this prepared checkout, `.env` has the user-supplied LM Studio address and model ID. Start the API and frontend in two separate PowerShell terminals from the repository root:

```powershell
./scripts/start-native.ps1 -Service api
# Second terminal:
./scripts/start-native.ps1 -Service frontend
```

This wrapper explicitly reads supported keys from `.env`. If using the Compose example with `host.docker.internal`, change the URL to the address reachable from Windows for native mode. The setup below is for a fresh checkout.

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
npm run build
# From repo root, with a real model running:
$env:LM_STUDIO_MODEL = 'YOUR_ACTUAL_CHAT_MODEL_ID'
./scripts/verify-phase1.ps1
docker compose down
docker compose up -d
./scripts/verify-phase1.ps1
```

Backend tests start actual HTTP API and model-stub listeners on ephemeral loopback ports. They verify schema validation, success, readiness failure/recovery, timeout, malformed/oversized provider output, sanitized errors, unavailable server, CORS and concurrency. Stub tests do not prove real inference. The standard-library unittest runner avoids adding a test-only dependency; pytest can also collect these tests if installed.

Browser acceptance: refresh orders, confirm the mock label, stop the API, refresh again and confirm that last values are marked stale. Restart the API and retry. Use Check model, then Ask local model. Stop LM Studio and confirm a visible failure with no fabricated answer; restart it and retry. Record the actual model, quantization, context, hardware settings and repeated cold/warm latency before claiming an inference benchmark.

## Design choices and limits

- Modular FastAPI app: routes/schema in `app/api.py`, config in `app/config.py`, provider calls in `app/model.py`. Keep future assistants behind independent authorization boundaries.
- Host inference avoids copying model weights into API containers. Async aiohttp calls have bounded timeouts and responses, no implicit retries or redirects, and no tool execution.
- Request logs contain generated request IDs, route, status and latency. They omit prompts, credentials and provider response bodies. Model errors are sanitized.
- Dependencies are pinned to installed versions used for tests. A clean network install and Linux container build still need verification; version pins alone are not proof of reproducibility. Docker base image tags are not digest-pinned.
- API/UI runtime memory is limited to 512 MiB each in Compose. Build-time memory and host model memory are separate. Tune only after measuring the machine.
- Local development only: production authentication, comprehensive request-rate/body limits, persistent storage and hardening belong to later phases.

See `PHASE_1_STATUS.md` for observed results and remaining acceptance gates.
