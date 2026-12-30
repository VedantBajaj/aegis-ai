"""Generate a daily and a manual historical workflow for each approved dataset."""
from datetime import timedelta
import pendulum
from airflow.sdk import dag, task, get_current_context
from airflow.exceptions import AirflowSkipException
from registry import DATASETS, available


# One bounded read per file parse. A control outage must never enable a schedule.
def schedules():
    import psycopg
    from pathlib import Path
    try:
        with psycopg.connect(host="postgres",dbname="aegis",user="aegis_ingest",connect_timeout=3,
                password=Path("/run/secrets/pg_ingest").read_text().strip(),
                options="-c statement_timeout=3000") as db:
            return {name:f"{t.minute} {t.hour} * * *" for name,t in db.execute(
                "SELECT dag_id,daily_utc FROM ops.dag_control WHERE enabled AND mode='daily'")}
    except (psycopg.Error,OSError):
        return {}


# Use the same run date on retries, including manual triggers without a logical date.
def dispatch(stage,plan=None):
    from operations import execute
    ctx=get_current_context()
    stamp=ctx.get("logical_date") or ctx["dag_run"].run_after
    result=execute(ctx["dag"].dag_id,ctx["run_id"],ctx["ti"].try_number,stage,
                   stamp.date(),ctx["dag_run"].conf or {},plan)
    if result is None:
        raise AirflowSkipException("Disabled by AEGIS controls")
    return result


# Each pair shares the loader, one set of keys and one lock. Historical loads are always manual.
def workflow(dataset,mode,schedule):
    # During first-time catchup, give reference data priority over sales and demo records.
    weight = 1 if dataset=="demo" else 4 if dataset=="india_sales" else 10
    @dag(dag_id=dataset+"_"+mode,schedule=schedule,catchup=False,
         start_date=pendulum.datetime(2025,1,1,tz="UTC"),max_active_runs=1,max_active_tasks=1,
         tags=["AEGIS",dataset,mode],default_args={"priority_weight":weight,
             "retries":1,"retry_delay":timedelta(seconds=30)})
    def pipeline():
        # Return only safe references. The files stay in the private archive.
        @task(show_return_value_in_logs=False)
        def archive():
            return dispatch("archive")

        # Validate and publish in one transaction so a retry cannot duplicate rows.
        @task
        def load_and_validate(plan):
            return dispatch("load_and_validate",plan)

        load_and_validate(archive())

    return pipeline()


times=schedules()
for name in DATASETS:
    for mode in ("daily","full"):
        identifier=name+"_"+mode
        globals()[identifier]=workflow(name,mode,times.get(identifier) if available(name) else None)
