# Phase 1 acceptance review — 2026-12-21

**Phase 1 technical acceptance passed.** The local stack passed two real LM Studio outage drills, including one after switching to a loopback-only model server. Phase 2 is unapproved and has not started.

## Phase 1 follow-up — automatic retries and code guide

The [code guide](CODE_GUIDE.md) maps tasks to files, functions and tests. The backend now retries generation once after a timeout, an oversized response or a token cutoff. The dashboard marks a recovered answer and keeps the question editable if both attempts fail.

- **Automated checks** — 19 backend tests and eight frontend tests passed, along with ESLint and TypeScript. A simulated provider exercised timeouts, oversized replies, mixed failures, the shared deadline and the two-attempt limit.
- **Local stack** — Compose validation, the production build, both container health checks and direct and API inference passed. Chromium checked the dashboard at 1440 and 390 pixels wide, including failure recovery, real chat and simulated retry messages.
- **Real retry** — A test limited one SQL question to 48 output tokens. A general request for brevity still produced a cutoff on the second attempt. After adding a specific word target, Qwen returned a complete definition through the API. In Chromium, one browser POST returned HTTP 200 with `retried: true` in 12.14 seconds of generation time. The page showed one answer, **Retried once** and one activity entry. The normal dashboard limit is unchanged. Word targets guide the model and may be exceeded.

## Original Phase 1 acceptance checklist

| Guide item | Evidence | Result |
| --- | --- | --- |
| A. Inventory | Reviewed the D: checkout, ignored files, Python and Node environments, host resources, hypervisor, WSL2 and Docker. Repeated the deliberate Python ValueError and observed exit 1. | Passed |
| B. API and frontend | Live API docs, health, readiness, order schema, error display, stale values and same-tab recovery. Prior desktop and mobile browser checks are recorded below. | Passed |
| C. Containers | Production build and Compose stop/start passed on December 20. Rechecked Compose config, loopback publishing and both healthy services on December 21. | Passed |
| D. Model adapter | Real host and container generation. Stopped the LM Studio HTTP server, verified the outage, restarted it and retried the retained question. | Passed |
| E. Quality and security | Repeated 14 backend tests, seven frontend tests, lint and TypeScript. No tracked .env, dependency directories, model weights, local artifacts or data directories. All three Windows listeners verified on loopback. | Passed for local use |
| F. Git and review | The implementation and original guide were verified on GitHub main at `6eaeb62`. The acceptance review and native startup adjustment were verified at `60b067c541eda98e4d5e5873204d2fb34912e378`. | Acceptance checkpoint verified. Phase 2 requires separate approval. |

## Live provider outage and recovery

The tests used Chromium with real requests throughout. In each drill, `lms server stop` stopped the LM Studio HTTP server. The desktop application and both AEGIS containers stayed running. The CLI reported stopped and new TCP connections to 1234 failed. The table describes the final loopback configuration.

| Observation | Before | Server stopped | After restart |
| --- | --- | --- | --- |
| API health and sample orders | Both 200 | Both 200 | Both 200 |
| Model readiness | 200 | 503, `model_unavailable` | 200 |
| Browser chat | Question entered | 503, visible error, question retained, zero answers | 200, Qwen returned 41 for 17 + 24 in 2,954.50 ms |

After each restart the same tab cleared the error and input on successful retry. Both Docker container IDs stayed fixed within each drill. The API was recreated between drills to apply its new endpoint. On the first run, five readiness and chat request IDs matched API logs and the question was absent from those logs. On the final run, `scripts/verify-phase1.ps1` measured 3,224 ms direct and 3,872.89 ms for API generation. These are individual observations. Local screenshots and request metadata are in the ignored `artifacts/phase1/loopback/` directory.

## Network review

Docker publishes the UI and API only on 127.0.0.1 at 3000 and 8000. No listener was present on 3001. Chat preflight returned 200 for the intended UI origin and 400 for 3001.

Initially, LM Studio listened on all IPv4 interfaces on port 1234. Model listing and generation succeeded without a token. The active Public Wi-Fi firewall profile blocks inbound traffic by default, with explicit LM Studio TCP and UDP allow rules for any local port and remote address. These rules remain unchanged. Re-enabling network serving could expose the unauthenticated API again.

With approval, restarted the server using `lms server start --port 1234 --bind 127.0.0.1`. An adapter request inside Docker returned 43 for 28 + 15 through `host.docker.internal`. Updated the ignored `.env` to that alias and recreated the API. The running API returned 49 for 34 + 15. After the second drill, the former LAN endpoint failed to connect from Windows (curl exit 7). Only 127.0.0.1 was listening on 1234, 3000 and 8000. The native wrapper translates the default Docker URL to loopback. Its syntax and three URL cases passed. No physical remote client or full machine reboot was tested.

See [LM Studio server binding](https://lmstudio.ai/docs/cli/serve/server-start), [Docker Desktop host networking](https://docs.docker.com/desktop/features/networking/networking-how-tos) and [Windows firewall precedence](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules).

## Phase review

Container localhost reaches the container itself. FastAPI needs a host address for LM Studio. During the outage the API could serve orders while its model dependency was unavailable. Even a successful HTTP response needs validation. The drill checked the answer against a known result. Sample orders remain mock data and the model has no database or execution access.

---

## Prior implementation evidence — 2026-12-20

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

The December 20 browser suite simulated missing-model and failed-generation responses. The December 21 drill above separately verified a real provider outage. Physical-phone testing, GPU offload, repeated cold/warm benchmarks and a clean uncached Python install remain outside the verified evidence.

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
