"""One local daily ingestion workflow. Keep expensive imports inside tasks."""
from datetime import timedelta
import pendulum
from airflow.sdk import dag, get_current_context, task


# Serialize loads for the laptop. One bounded retry also covers a worker lost after SQL commit.
@dag(dag_id="enterprise_ingestion", schedule="@daily", catchup=False,
     start_date=pendulum.datetime(2025, 1, 1, tz="UTC"), max_active_runs=1, max_active_tasks=1,
     default_args={"retries": 1, "retry_delay": timedelta(seconds=10)})
def enterprise():
    # Airflow stores only object references and integrity metadata, never source rows.
    @task
    def stage():
        from ingest import archive_inputs
        return archive_inputs()

    # Each domain has a separate transaction and task history for independent recovery.
    @task
    def load(name, manifest):
        from ingest import load_source
        return load_source(name, manifest, get_current_context()["run_id"])

    # Daily events require all sources. A manual fault probe tests recovery after a durable commit.
    @task
    def daily_demo():
        from ingest import run_demo
        ctx = get_current_context()
        stamp = ctx.get("logical_date") or ctx["dag_run"].run_after
        result = run_demo(stamp.date(), ctx["run_id"])
        if ctx["run_id"].startswith("retry_probe_") and ctx["ti"].try_number == 1:
            raise RuntimeError("Requested retry drill after commit")
        return result

    manifest = stage()
    finish = daily_demo()
    for name in ("online", "pos", "wholesale", "india"):
        load.override(task_id="load_" + name)(name, manifest) >> finish


enterprise()
