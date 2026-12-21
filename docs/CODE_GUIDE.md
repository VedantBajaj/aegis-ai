# AEGIS AI Phase 1 code guide

Open `D:\AEGIS-AI` in VS Code. Pick a task below, open the linked file and press **Ctrl+F** for the name in the middle column. **Ctrl+Shift+F** finds every place that uses a name across the project.

## Where do I make a change?

| I want to change… | Search for | Open |
| --- | --- | --- |
| Dashboard headings, sidebar or metric cards | `Home`, `Metric`, `metrics-grid` | [page.tsx](../frontend/app/page.tsx) |
| Colors, card spacing or mobile layout | `:root`, `.metric-card`, `@media` | [globals.css](../frontend/app/globals.css) |
| The sample order count or revenue | `summary` | [api.py](../backend/app/api.py) |
| Average order value or currency formatting | `average`, `money` | [page.tsx](../frontend/app/page.tsx) |
| Suggested questions or the Send button | `suggestions`, `choose`, `submit` | [model-panel.tsx](../frontend/app/model-panel.tsx) |
| What the AI is told before each question | `SYSTEM_PROMPT`, `_payload` | [model.py](../backend/app/model.py) |
| When to retry or how short the next answer should be | `chat`, `_payload`, `TIMEOUT_BACKOFF_SECONDS` | [model.py](../backend/app/model.py) |
| A user-facing error message | `errors`, `providerMessage`, `errorMessage` | [api.ts](../frontend/app/lib/api.ts) |
| Model ID or timeout for each attempt | `LM_STUDIO_MODEL`, `MODEL_TIMEOUT_SECONDS` | Private root `.env`, using [.env.example](../.env.example) for the names |
| Which browser URLs can call the API | `CORS_ORIGINS`, `CORSMiddleware` | [config.py](../backend/app/config.py) and [api.py](../backend/app/api.py) |
| Ports, startup order, memory limits or health checks | `ports`, `depends_on`, `mem_limit`, `healthcheck` | [compose.yaml](../compose.yaml) |

**Two pages have the same name.** Edit [frontend/app/page.tsx](../frontend/app/page.tsx) for the live dashboard. [frontend/src/app/page.tsx](../frontend/src/app/page.tsx) is the earlier two-card example with its own `MetricCard`, `Home` and `refreshOrders`. Next.js uses the root `app` directory in this project.

## Follow a click

| Browser action | Functions in order | What you see |
| --- | --- | --- |
| **Refresh data** | `refreshOrders` → GET `/api/orders/summary` → `summary` → `parseSummary` → `Metric` | FastAPI supplies 150 mock orders and $12,500.50. React divides revenue by orders to show $83.34. A failed refresh keeps the last valid values marked stale. |
| **Check model** | `check` → GET `/ready` → `ModelAdapter.ready` → `models` → `connectionFrom` | The status panel reports whether LM Studio lists the selected model. This check generates no text. |
| **Send question** | `submit` → POST `/api/chat` → `ChatRequest` → `ModelAdapter.chat` → `_payload` → `request` → `_answer` → `parseReply` | One answer appears on success. On failure the draft stays editable. The model receives just the current question and the system instructions. |

## Function index

### Frontend · the browser

| File | What each function does |
| --- | --- |
| [app/layout.tsx](../frontend/app/layout.tsx) | `RootLayout` wraps the page in HTML. The file also sets the tab title and imports the global stylesheet. |
| [app/page.tsx](../frontend/app/page.tsx) | `Home` owns the order snapshot and model status. `money` formats USD. `Metric` renders a card. `refreshOrders` fetches and validates the sample. `addActivity` keeps the latest eight events. |
| [app/model-panel.tsx](../frontend/app/model-panel.tsx) | `ModelPanel` owns the draft and six displayed exchanges. `check` looks up availability. `submit` sends one question and handles the result. `copy` writes the selected answer to the clipboard. `choose` fills the draft. The `useEffect` scrolls the log when a message changes. |
| [app/lib/api.ts](../frontend/app/lib/api.ts) | `record` checks for an object. `parseSummary` and `parseReply` check actual network data. `providerMessage` translates known API errors. `connectionFrom` sets model status. `errorMessage` handles browser and validation failures. `API_BASE` points to FastAPI. |
| [app/ui.tsx](../frontend/app/ui.tsx) | `Icon` selects an SVG from `paths`. `Brand` draws the logo used in the sidebar, banner and footer. |

### Backend · Python and FastAPI

| File | What each function does |
| --- | --- |
| [main.py](../backend/main.py) | Uvicorn imports `main:app`. The file calls `create_app()` once for the process. |
| [app/config.py](../backend/app/config.py) | `Settings` reads process variables. `__post_init__` rejects invalid model URLs and timeouts outside 1–120 seconds. |
| [app/api.py](../backend/app/api.py) | `create_app` registers the routes. `request_log` assigns a request ID and records timing. `model_error` returns safe error codes. `health` checks the API, `ready` checks the model, `summary` returns sample orders, `models` lists IDs and `chat` passes the question to the adapter. |
| [app/model.py](../backend/app/model.py) | `ModelError.__init__` stores the error code and status. `ModelAdapter.__init__` creates the lock. `request` makes one HTTP call. `models` validates the catalog, `ready` checks the ID, `_payload` prepares instructions, `_answer` checks the output and `chat` controls the attempts. |

**When changing a field**, check both sides. For example, the question length appears in `ChatRequest` in Python and the textarea in `ModelPanel`. The response fields in `ChatResponse` and `OrderSummary` correspond to `ModelReply` and `OrderSummary` in TypeScript. Update their runtime validators and tests together.

## How automatic retry works

FastAPI checks the catalog once, then allows **at most two generation attempts per submission**. The browser sends one POST. The backend holds the same lock across both attempts, including the pause. Another question arriving during that time receives HTTP 429.

| First result | What the backend does next |
| --- | --- |
| Complete answer | Returns it immediately. |
| Generation timeout or provider HTTP 408/504 | Waits 0.5 seconds, then asks for a brief direct answer. |
| Response exceeds 2,000,000 bytes | Discards it, asks for a shorter answer and halves the output token cap, with a minimum of one token. A 512-token request becomes 256. |
| Model says it ran out of tokens | Discards the partial answer and asks for a shorter complete answer. Keeps the original cap so the answer has room to finish. |
| Failed readiness, unavailable server, invalid credentials, malformed JSON, empty answer or other error | Stops and reports the problem. Repeating these requests could waste local capacity. |

For both size problems, `_payload` sets a word target of one quarter of the retry token allowance, rounded down, with a minimum of one word. A cutoff at 48 tokens asks for at most 12 words on retry. This guides the model. The actual token and byte limits still apply.

On a successful retry, the answer shows **Retried once**. If the retry fails, the API returns the final error with `retried: true`. The dashboard explains that it already tried again. No third call runs automatically.

The default timeout is 60 seconds per generation call. Both calls and the pause share a 122-second limit. Increasing the per-call timeout leaves less time for the second attempt. The model lookup has a separate five-second limit. The browser waits 130 seconds. If you change these limits, check `model.py`, `submit` and the PowerShell smoke test together.

## Docker and supporting files

| File | Responsibility |
| --- | --- |
| [compose.yaml](../compose.yaml) | Publishes the dashboard on 3000 and API on 8000, both on loopback. Docker checks `/health` so sample orders remain available during an AI outage. LM Studio runs on Windows at port 1234. |
| [backend/Dockerfile](../backend/Dockerfile) and [requirements.txt](../backend/requirements.txt) | Install Python packages and run Uvicorn. [backend/.dockerignore](../backend/.dockerignore) excludes local files such as the virtual environment. |
| [frontend/Dockerfile](../frontend/Dockerfile) and [next.config.ts](../frontend/next.config.ts) | Build the standalone Next.js server and copy its runtime files into the final image. [frontend/.dockerignore](../frontend/.dockerignore) excludes local dependencies and build output. |
| [package.json](../frontend/package.json) and [package-lock.json](../frontend/package-lock.json) | Define frontend commands and packages. npm maintains the lockfile. [tsconfig.json](../frontend/tsconfig.json) and [eslint.config.mjs](../frontend/eslint.config.mjs) control type and code checks. |
| [scripts/start-native.ps1](../scripts/start-native.ps1) | Starts one Windows service without Docker. For the API, it maps the default Docker host alias to `127.0.0.1`. Stop the corresponding container before native startup to free its port. |
| [.gitignore](../.gitignore) | Keeps the private `.env`, generated files and local evidence out of Git. Only the public FastAPI address belongs in browser configuration. |

## Which test should I run?

| Change | Test file and useful search terms |
| --- | --- |
| API or retry rules | [test_platform.py](../backend/tests/test_platform.py) starts a temporary API and simulated provider in `asyncSetUp`. `request` sends real HTTP and `asyncTearDown` cleans up. Search for `test_timeout_then_success`, `test_oversized_then_success`, `test_qwen_answer_budget`, `test_mixed_failures_stop_after_two_calls`, `test_non_retryable_failures`, `test_generation_deadline` and `test_parallel_generation_is_bounded`. |
| Browser data validation | [api.test.mjs](../frontend/tests/api.test.mjs) uses named Node tests. Search for `retried`, `parseReply` or `parseSummary`. No running app is required. |
| Buttons, layout, errors or chat | [check-dashboard.py](../scripts/check-dashboard.py) runs `check` at desktop and mobile sizes. It uses real successful requests and intercepts selected failures. `check_retry_feedback` supplies two simulated final results to test the labels. |
| Docker or model connection | [verify-phase1.ps1](../scripts/verify-phase1.ps1) checks direct inference, readiness, mock orders, API generation and dashboard HTML. Its direct model call bypasses the adapter. |
| Actual model shutdown | Local-only `artifacts/phase1/verify-provider-outage.py` uses `run`, `lms`, `server_running`, `can_connect`, `check_health`, `click_response` and `record`. This interrupts the host model server. Keep it separate from routine tests. |

<details>
<summary>Find a specific Python test by name</summary>

All 19 are in [backend/tests/test_platform.py](../backend/tests/test_platform.py). The nested `models` and `chat` functions imitate LM Studio. Set `self.sequence` in a test to choose what happens on successive attempts. For example, `["timeout", "ok"]` means the first call times out and the second succeeds.

| Topic | Test functions |
| --- | --- |
| API and order data | `test_health_and_mock_contract`, `test_readiness_failure_and_recovery`, `test_cors_allowlist` |
| Chat inputs and outputs | `test_chat_success_and_provider_contract`, `test_validation_rejects_empty_excess_and_unknown_fields`, `test_bad_model_responses` |
| Time and concurrency | `test_timeout_then_success`, `test_timeout_returns_controlled_error`, `test_generation_deadline`, `test_parallel_generation_is_bounded` |
| Shorter answers | `test_qwen_answer_budget`, `test_oversized_then_success`, `test_truncated_answer_is_not_a_success` |
| Error handling | `test_mixed_failures_stop_after_two_calls`, `test_non_retryable_failures`, `test_provider_errors_do_not_leak`, `test_connection_refused` |
| Configuration | `test_invalid_configuration`, `test_secret_excluded_from_repr` |

</details>

Run these from the project root in PowerShell. The first group uses the existing development dependencies.

```powershell
Push-Location backend
./.venv/Scripts/python.exe -m unittest discover -s tests -v
Pop-Location
Push-Location frontend
node --test tests/api.test.mjs
npm run lint
./node_modules/.bin/tsc.cmd --noEmit
Pop-Location
```

Docker packages the source into images. Rebuild after edits to see the new code. The live checks require LM Studio, the configured model and Python Playwright with Chromium.

```powershell
docker compose up -d --build --wait
./scripts/verify-phase1.ps1 -ModelBase http://127.0.0.1:1234/v1 -Model qwen/qwen3-4b
python scripts/check-dashboard.py
```

See [setup instructions](PHASE_1.md) for prerequisites and [Phase 1 status](PHASE_1_STATUS.md) for recorded results.
