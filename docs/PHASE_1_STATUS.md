# Phase 1 implementation checkpoint — 2026-12-20

**IN PROGRESS.** The local dashboard, API, Compose restart and real inference checks passed. Phase 2 has neither approval nor implementation in this checkpoint.

## Current workspace and decisions

- The primary checkout is `D:\AEGIS-AI` on `main`. Implementation baseline `051f88d` followed `fae77b8`. A new 36-byte file was created, read back exactly and removed. The old C: migration note is obsolete. The unrelated execution labs remain outside this checkpoint.
- The original six-file redesign passed a reverse patch check before editing. Docker served an older frontend on 3000 and FastAPI on 8000. A second native Next.js server served the redesign on 3001. Chat preflight returned 200 for 3000 and 400 for 3001.
- Rebuilt the Compose services and stopped only the identified duplicate dev server. Native startup now pins 3000. A conflict test returned EADDRINUSE with exit 1. The origin allowlist is unchanged. Use [the dashboard](http://127.0.0.1:3000/) or [AI playground](http://127.0.0.1:3000/#assistant).
- The model URL in the running API matched the supplied Windows endpoint. Local configuration stays in ignored `.env`. The host LM Studio process listened on all IPv4 interfaces on 1234. Firewall reachability was not tested. The UI and API publish on loopback only.

## Project Progress

| Area | Observed evidence |
| --- | --- |
| Host | 15.6 GiB RAM, Intel Iris Xe, hypervisor present. Ubuntu 20.04 and Docker Desktop running under WSL2. Docker Engine 29.4.3, Compose 5.1.4. Both services limited to 512 MiB each. |
| Backend | Python 3.12.10, `python -m unittest discover -s tests -v` in backend using its venv, 14/14 passed in 11.114 s. Includes Qwen prompt scoping and rejection of partial output. |
| Frontend | Node 24.16.0, Next.js 16.5.1. ESLint and TypeScript passed. Seven Node response tests passed. Docker ran npm ci with ESLint peer warnings and a successful production build. Backend dependency layer was cached. |
| Docker | Compose config and build passed. Both services stopped, then `docker compose up -d --wait` restored both to healthy. The same Chromium tab recovered orders and readiness. Direct and container inference passed again. |
| Orders | Live mock response gave 150 orders, USD 12,500.50 revenue and USD 83.34 average. During an actual API stop, the last figures stayed visible with stale warnings. Retry cleared the warnings. |
| Browser | Playwright 1.55.0, Chromium 140.0.7339.16. Desktop 1440 × 900 and emulated mobile 390 × 844 passed initial failure, validation, stale retry, readiness, prompt retention, real chat and activity. Checked eight widths from 320 to 1440 for page overflow. At 1024 × 690 the sidebar now fits. |
| Model | LM Studio 0.4.28.0 listed and loaded `qwen/qwen3-4b`, Q4_K_M, 5,376-token loaded context. Initial smoke hit the 64-token limit with no final text. Qwen-specific `/no_think` produced a complete response. Truncation now returns a controlled 502. |
| Inference | Direct SQL smoke took 6,646 ms, API reported 9,457.79 ms. After restart, 9,086 ms and 7,060.82 ms respectively. Both browser sizes received 27 for 12 + 15. API-reported generation times were 3,091.03 ms and 3,325.82 ms. Single observations only, with different timing boundaries. |
| Guide and Git | The original 11-page [Phase 1 guide](learning/AEGIS_AI_Phase_01_Engineering_Foundations.pdf) matched the source PDF byte-for-byte. Remote main was `fae77b8` before delivery. Verify the delivered revision by comparing `git rev-parse HEAD` and `git ls-remote origin refs/heads/main` at handoff. |

## Mental Map and handoff

Prior evidence covered browser/API boundaries, CORS, shells, processes and threads. This session demonstrated how an origin includes its port, how stale data survives a failed refresh, and why a listed model can still fail to answer. No learner assessment or new mastery claim was made.

The dashboard holds up to six independent exchanges and eight activity events in memory. Reload clears them. The model has no access to orders, databases or execution tools. The adapter bounds generation and the UI preserves a failed question. See [reproduction steps](PHASE_1.md).

The browser suite simulated missing-model and failed-generation responses without stopping the host model server. A physical phone, real LM Studio shutdown/restart, GPU offload, repeated cold/warm benchmarks and a clean uncached Python install remain unverified. Next, run the provider outage drill when the host server can be interrupted and review the Phase 1 gate. Phase 2 requires explicit approval.

---

## Historical baseline — 2026-12-19

The entries below describe the earlier environment only. Current results above supersede the earlier access limitations.

## Implemented

- Modular API, validated request/response models, liveness/readiness, model listing, mock order summary and local chat endpoint.
- Async LM Studio adapter, configured model validation, bounded tokens/timeouts/response size, sanitized failures, single-process concurrency limit.
- Dashboard schema checks, stale-data behavior, readiness display and local chat panel.
- Backend/frontend Dockerfiles, Compose, loopback port publishing, health checks, memory limits, non-root runtime users, secret exclusions.
- Pinned backend requirements, existing npm lockfile retained, native startup wrapper, real-model smoke script and setup documentation.
- Ignored local `.env` configured from the user's supplied server and model ID (`qwen/qwen3-4b`). No token supplied or committed.

## Observed evidence

| Check | Result |
| --- | --- |
| Backend HTTP integration/unit tests | 12/12 passed; final local-venv run 16.336 seconds |
| Model stub | Real local HTTP listener with deterministic responses; no real inference claimed |
| Negative cases | Validation 422, unavailable server 503, timeout 504, malformed/oversized provider response 502, concurrency 429; readiness failure/recovery passed |
| Frontend lint | `npm run lint` exit 0 |
| TypeScript | `tsc --noEmit` exit 0 |
| Frontend production build | `npm run build` exit 0; static routes generated |
| Compose syntax | `docker compose config --quiet` exit 0 |
| Controlled Python exception | Expected ValueError observed; exit code 1 |
| Native process startup | Uvicorn and Next standalone logged startup; cross-process HTTP/browser requests timed out, so browser operation is NOT verified |
| Runtime versions | Python 3.12.6, Node 24.16.0, npm 11.13.0; dependency versions in requirements.txt/package-lock.json |

Package downloads failed because registry DNS was unavailable. Existing installed dependency files were copied into this checkout's venv and existing node_modules reused by copying. Tests passed with that prepared venv. A clean install from registries and Linux-image builds remain unverified.
