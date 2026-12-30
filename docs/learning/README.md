# AEGIS AI learning roadmap

**Current checkpoint** · [Phase 1 application](AEGIS_AI_Phase_01_Engineering_Foundations.pdf), [Phase 2 storage](AEGIS_AI_Phase_02_Data_Infrastructure_and_Persistence.pdf) and [Phase 3 ingestion](../PHASE_3.md) passed local verification. The dashboard still uses sample orders, and the model has no business data access.

## Phase guides

Start on page 2 for a standalone exercise. Save the code in a scratch Python file and run it with Python 3.12. The output shown uses synthetic inputs. Phase 3 includes a dataset catalog on pages 3–4, a code index on pages 5–6, operator instructions on pages 7–10 and [column lineage examples](../TRACE_A_VALUE.md) on pages 11–12. For Phases 6–12, page 4 adds a framework walkthrough that needs its planned dependencies and application code.

| Phase | Learning guide | Pages | Worked example |
| --- | --- | ---: | --- |
| 3 | [Ingestion code and operator guide](AEGIS_AI_Phase_03_Data_Ingestion_and_Airflow.pdf) | 12 | How do I trace a value or replay one dataset? |
| 4 | [Defining a trusted refund total](AEGIS_AI_Phase_04_Analytics_Engineering.pdf) | 4 | Which rows belong in May? |
| 5 | [Data quality and incidents](AEGIS_AI_Phase_05_Data_Quality_and_Incidents.pdf) | 4 | When is $70 a warning sign? |
| 6 | [Indexing with LangChain](AEGIS_AI_Phase_06_LangChain_Indexing_and_Embeddings.pdf) | 5 | Which passage may the user see? |
| 7 | [Grounded answers with LangChain](AEGIS_AI_Phase_07_LangChain_RAG_and_Agent_Harness.pdf) | 5 | What happens without a source? |
| 8 | [Governed SQL and MCP](AEGIS_AI_Phase_08_Governed_SQL_and_MCP.pdf) | 5 | Can a tool call cross the boundary? |
| 9 | [Routing questions with LangGraph](AEGIS_AI_Phase_09_LangGraph_Hybrid_Assistant.pdf) | 5 | Can we answer half the question? |
| 10 | [Investigating a failed import](AEGIS_AI_Phase_10_LangGraph_Incident_Investigation.pdf) | 5 | Is the input actually missing? |
| 11 | [Approvals and safe recovery](AEGIS_AI_Phase_11_Controlled_Recovery_and_Approvals.pdf) | 5 | What if approval arrives twice? |
| 12 | [An evaluation harness with MLflow](AEGIS_AI_Phase_12_Evaluation_Harness_and_MLflow.pdf) | 5 | Would this version pass? |
| 13 | [Tracing a slow answer](AEGIS_AI_Phase_13_Observability_and_Tracing.pdf) | 4 | Where did 900 milliseconds go? |
| 14 | [Release checks and recovery](AEGIS_AI_Phase_14_Security_CI_and_Reliability.pdf) | 4 | Should we release this build? |

These 12 guides cover Phases 3–14. Phase 3 describes the running implementation. Phases 4–14 remain plans. Phase 15 is reserved for the final demonstration.

## Follow a question through the planned assistant

> How much did we refund in May, and how long do customers have to return an item?

Use a **synthetic example** with two completed refunds of $30 and $20, a pending refund of $10 and a policy that allows 14 days from delivery. Assume the reporting period, currency and policy version are fixed in the exercise.

| What the user needs | What you will build | How you will know it works |
| --- | --- | --- |
| A reliable number | **Phases 3–5** use Airflow to load records, define completed refunds in a PostgreSQL view and detect duplicate or missing rows. | Replaying the import leaves two completed refunds totaling **$50**. A duplicate triggers a data quality check. |
| A source for the policy | **Phases 6–7** use [LangChain with Qdrant](https://docs.langchain.com/oss/python/integrations/vectorstores/qdrant) to find the relevant passage and pass it to the local model. | The reply says **14 days from delivery** and cites the right document and section. Remove that passage and the assistant must say the policy is unknown. |
| A limited way to ask for data | **Phase 8** adds a local [Model Context Protocol (MCP) server](https://modelcontextprotocol.io/specification/latest/server/tools). The application discovers and calls approved tools such as `get_refund_total` with typed date inputs. | Compare the result with a direct read of the approved view. Reject invalid dates and unknown tools. The server enforces access even if the caller skips the UI. |
| One answer to both questions | **Phase 9** uses [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) to choose SQL, document lookup or both. It tracks each result and checks the evidence before answering. | Test the two questions separately and together. If policy lookup fails, report the verified $50 and identify the missing policy evidence. |

**Where the authority lives.** The model can suggest a tool. Application code validates its arguments. The server enforces permissions and uses restricted database credentials. The governed SQL path separately checks generated SQL, approved views, row limits and timeouts. Keep arbitrary SQL and shell commands out of the MCP tool list.

## What the agent harness controls

An **agent harness** is the code around the model that decides what context it receives, which tools it may use, how long it may work and when it must stop. AEGIS already has a starting example in [the Phase 1 model adapter](../../backend/app/model.py), which limits retries and rejects incomplete answers.

- **Phase 7** · Start with one retrieval step and one answer. Limit the size of retrieved text and preserve source IDs. Stop when the evidence is missing. Compare this simple flow with [LangChain's agent model](https://docs.langchain.com/oss/python/langchain/overview).
- **Phases 8–9** · Add an explicit tool list for each role and a shared limit on steps, time and retries. Connect the MCP client to the graph through [LangChain's MCP integration](https://docs.langchain.com/oss/python/langchain/mcp). Try a tool that keeps timing out. The graph must stop within budget even when the model adapter also retries.
- **Phases 10–11** · Save only the evidence and workflow state needed to resume. A request to fix a pipeline must pause for an authorized decision. Instructions inside a retrieved document can never grant access.

The **evaluation harness** in Phase 12 tests these decisions by replaying known cases. For example, the agent harness stops an unauthorized tool call and the evaluation harness checks that the tool never ran.

## Follow an incident through the planned reliability assistant

Suppose the May refund import fails. The dashboard must flag stale data, and the analytics assistant must never trigger a rerun.

| Phase | What you will implement | Acceptance exercise |
| --- | --- | --- |
| 10 · Investigation | A separate LangGraph workflow uses a dedicated MCP client to read run history and logs. It proposes a cause, supporting evidence and a next action. | Inject a missing input file. Verify the evidence identifies the failed run. Try the same tools as the analytics assistant and verify access is denied. |
| 11 · Recovery | A [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) pauses the workflow. Only an independent recovery service can authorize and execute a narrowly defined action following policy checks and human approval. | Denial leaves the run unchanged. Approve one eligible rerun, resume twice and verify exactly one rerun occurred. Check the recovered data and audit entry. |

**Keep Airflow and LangGraph separate.** Airflow schedules the import. LangGraph coordinates the investigation. A saved checkpoint lets the investigation resume. Approval belongs to a specific proposal and must be checked again before execution.

## How you will measure progress

| Phase | Hands-on exercise | Evidence to keep |
| --- | --- | --- |
| 12 · Evaluation harness | Build a repeatable test runner for fixed questions, expected sources, SQL results, tool choices and incident outcomes. Replace one expected amount or citation to prove the test can fail. | Record pass rates and failing case IDs in MLflow. Keep the two assistants' test cases separate. |
| 13 · Observability | Trace a request across model calls, graph decisions and MCP calls. | Locate a slow tool from its timing. Check that traces exclude secrets and sensitive inputs. |
| 14 · Release checks | Run a small deterministic suite in CI and keep live LM Studio evaluation local. | Show a failed permission test blocking a release and a corrected build passing. |
| 15 · Portfolio demo | Show the refund answer and the incident investigation in the same demo. | Present the SQL result, policy citation, workflow trace, human decision, recovery verification and test report. |

## Keeping the guides current

Keep one PDF per phase. Revise the existing file when the phase is implemented. Explain the new concept in plain language, show where the code lives, walk through one input and its output, then give the commands for a successful run and a deliberate failure. Record actual results separately from these examples. Keep the local LM Studio adapter, private storage and separate assistant identities in the design.
