"""Opt-in local domains stay independent of the public DAG and of one another."""
import os
from datetime import timedelta

import pendulum
from airflow.sdk import dag, get_current_context, task


# Source snapshots arrive from Windows. Run once per day without generating historical backlogs.
@dag(dag_id="local_domain_ingestion", schedule="15 0 * * *", catchup=False,
     start_date=pendulum.datetime(2025,1,1,tz="UTC"), max_active_runs=1, max_active_tasks=1,
     default_args={"retries":1, "retry_delay":timedelta(seconds=15)})
def local_domains():
    # Separate tasks let a failed claim extract retry without reloading commerce.
    @task
    def load(domain):
        from extended import load_domain
        return load_domain(domain, get_current_context()["run_id"])

    for name in ("market","grocery","claims","mobility"):
        load.override(task_id="load_"+name)(name)


if os.environ.get("AEGIS_LOCAL_FEEDS") == "1":
    local_domains()
