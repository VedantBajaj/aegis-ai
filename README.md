# Aegis AI

The [learning roadmap](docs/learning/README.md) follows a refund question and a failed import through the planned LangChain, MCP and LangGraph workflows. It also shows how the agent harness will limit actions and how the evaluation harness will test those limits.

## Phase 3 ingestion

The [Phase 3 code guide](docs/learning/AEGIS_AI_Phase_03_Data_Ingestion_and_Airflow.pdf), [operator runbook](docs/PHASE_3.md) and [dataset catalog](docs/DATASETS.md) cover the 14 datasets, ingestion code, manual reloads, age bands, file lineage, scheduling controls and quarantine.

To investigate a number, [trace a value](docs/TRACE_A_VALUE.md) or search the [column catalog](docs/COLUMN_LINEAGE.md). Run `py -3.12 scripts/column-lineage.py analytics.india.delivered_aov` to see an example. Proposed calculations are documented separately from live database fields.

With Phase 2 running, use `./scripts/start-ingestion.ps1`. On the authorized local machine add `-IncludeIndia -IncludeLocalFeeds`. Open [Apache Airflow](http://127.0.0.1:8081/) and choose the dataset's `_daily` or manual `_full` workflow. The two earlier combined DAGs have been retired. The Phase 1 dashboard continues to use mock data.

Run `./scripts/query.ps1` to open a read-only PostgreSQL session. Use `./scripts/reload-dataset.ps1 -Dataset wholesale -Mode full -Wait` to replay only wholesale. The historical loader restores missing keys without overwriting existing records. Run `./scripts/verify-ingestion.ps1` after the enabled daily workflows finish.

## Phase 2 storage

The [four-page learning guide](docs/learning/AEGIS_AI_Phase_02_Data_Infrastructure_and_Persistence.pdf) explains how PostgreSQL, Qdrant and MinIO store the same synthetic test run. See the [storage runbook and verification results](docs/PHASE_2.md) for setup, permissions and troubleshooting.

Run `./scripts/start-storage.ps1` followed by `./scripts/verify-storage.ps1` in PowerShell. The optional `-Recreate` check briefly interrupts the three storage services to test persistence. Use `docker compose -f compose.storage.yaml stop` to stop them independently of the dashboard.

## Run the Phase 1 implementation

Use the [code guide](docs/CODE_GUIDE.md) to find a file, follow a dashboard action, change retry behavior or choose a test.

The local foundation now includes a FastAPI API, the Next.js dashboard, health/readiness checks, and a bounded LM Studio chat adapter. Order metrics are mock data; the model has no database, RAG, or execution tools yet.

See [Phase 1 setup and verification](docs/PHASE_1.md) for Docker/native startup and [observed implementation status](docs/PHASE_1_STATUS.md) for test evidence and pending checks. The sections below describe the broader platform vision, not completed Phase 1 capabilities.

Start one copy of the stack with `docker compose up -d --build --wait`. Open the [dashboard](http://127.0.0.1:3000/) or [AI playground](http://127.0.0.1:3000/#assistant). The API listens on [port 8000](http://127.0.0.1:8000/docs). See the [Phase 1 engineering guide](docs/learning/AEGIS_AI_Phase_01_Engineering_Foundations.pdf) for background.

### Enterprise Data Intelligence & Pipeline Reliability

**From business questions to trusted answers. From pipeline incidents to controlled recovery.**

Aegis AI is a local-first platform project designed to bring governed analytics, contextual knowledge retrieval, and pipeline reliability into one engineering architecture. Its focus is e-commerce operations, where trustworthy answers depend on both accurate data and reliable pipelines.

## Platform vision

Aegis AI targets two complementary workflows:

- **Data Intelligence:** translate business questions into governed, read-only SQL; retrieve relevant business definitions and documentation; present answers grounded in query results and cited sources.
- **Pipeline Reliability:** investigate incidents using logs, schemas, metadata and runbooks; propose bounded recovery actions; route consequential changes through independent authorization and human approval.

A shared evaluation and observability layer is designed to measure answer quality, SQL correctness, diagnostic accuracy, recovery safety and execution latency.

## Architecture

| Layer | Design responsibility |
| --- | --- |
| User experience | Analytics dashboard, questions, incident evidence and review workflows |
| API and application services | Validated requests, business logic and controlled access to resources |
| Data platform | E-commerce ingestion, transformations, curated analytics and data-quality checks |
| Intelligence workflows | Separate assistants for read-only analytics and incident investigation |
| Recovery controls | Allowlisted proposals, deterministic policy checks, approval and outcome verification |
| Evaluation and observability | Reproducible assessments, traces, metrics and operational visibility |

## Engineering principles

- **Evidence-grounded answers:** SQL computes structured facts; retrieval supplies documented context.
- **Separation of authority:** assistant recommendations do not grant permission to execute changes.
- **Least privilege:** distinct identities, credentials and toolsets for analytics and operational workflows.
- **Local-first execution:** resource-conscious development with local model inference as an architectural goal.
- **Verifiable behavior:** reproducible checks, explicit failure handling and measured outcomes.

## Application foundation

The local application foundation includes a FastAPI order-summary endpoint and a Next.js dashboard built with React and TypeScript. The dashboard uses reusable metric components, asynchronous refresh, loading and error states, and explicit messaging when displaying values from a previous successful request. A native HTML/CSS/JavaScript lab documents the underlying browser-to-API interaction.

Refresh data loads a labeled sample and computes average order value in the browser. Check model asks whether LM Studio lists the configured model. Send question makes a separate inference request through FastAPI. Each question is independent. Activity and replies disappear when the tab reloads.

## Technology architecture

| Area | Technologies |
| --- | --- |
| Application foundation | Python, FastAPI, Next.js, React, TypeScript, Tailwind CSS |
| Local storage | PostgreSQL, Qdrant, MinIO |
| Local data pipelines | Apache Airflow for ingestion and scheduling |
| Planned assistant workflows | LangChain for retrieval, Model Context Protocol (MCP) for approved tools, LangGraph for routing and approval pauses, agent harness for runtime limits |
| Proposed evaluation and observability | Evaluation harness, MLflow, OpenTelemetry, Prometheus, Grafana |
| Local deployment | Docker Compose and LM Studio on the Windows host |

## Example target workflows

**Business analytics:** Ask how revenue varies by product category, retrieve the relevant metric definition, and return results from approved analytics views with supporting context.

**Pipeline investigation:** Investigate a failed ingestion run, assemble relevant logs and runbook guidance, propose an authorized recovery action, and verify the outcome after approval.

## Verification approach

Manual integration checks have covered the local mock API, dashboard connectivity and failure/recovery behavior. Broader acceptance criteria cover reproducible setup, automated tests, retrieval quality, SQL validation, authorization boundaries and recovery outcomes.
