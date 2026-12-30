"""Submit a single run to the container-local Airflow API. No credential leaves the process."""
import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from ingest import connect
from operations import options
from registry import DATASETS, available


# Target only the loopback API. Never print responses containing credentials or task parameters.
def api(path, token=None, body=None):
    headers = {"Content-Type":"application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    data = json.dumps(body).encode() if body is not None else None
    req = Request("http://127.0.0.1:8080"+path, data=data, headers=headers)
    with urlopen(req, timeout=30) as stream:
        return json.load(stream)


# Check the controls before submitting. A task rechecks in case the operator disables it later.
def submit(name, mode, wait, conf):
    if name not in DATASETS or mode not in ("daily","full"):
        raise SystemExit("Unknown dataset or mode")
    dag_id=name+"_"+mode
    with connect() as db:
        enabled,defaults=db.execute("SELECT enabled,parameters FROM ops.dag_control WHERE dag_id=%s",
                                   (dag_id,)).fetchone()
        if not enabled or not available(name):
            raise SystemExit("Disabled by control or source flag")
        options(defaults,conf,date.today())
    credential=json.loads(Path("/opt/airflow/simple_auth_manager_passwords.json.generated").read_text())
    token=api("/auth/token",body={"username":"admin","password":credential["admin"]})["access_token"]
    base="/api/v2/dags/"+dag_id
    if api(base,token)["is_paused"]:
        raise SystemExit("Unpause this DAG in Airflow first")
    run="operator_"+uuid4().hex
    api(base+"/dagRuns",token,{"dag_run_id":run,"logical_date":None,"conf":conf})
    print("Submitted",dag_id,run,flush=True)
    if wait=="wait":
        for _ in range(360):
            state=api(base+"/dagRuns/"+run,token)["state"]
            if state in ("failed","success"):
                with connect() as db:
                    latest=db.execute("""SELECT stage,status,details FROM ops.run_log
                        WHERE dag_id=%s AND run_id=%s ORDER BY attempt_id DESC LIMIT 1""",
                        (dag_id,run)).fetchone()
                print(state,latest)
                if state!="success" or not latest or latest[1] not in ("success","with_rejects"):
                    raise SystemExit(1)
                return
            time.sleep(5)
        raise SystemExit("Wait ended after 30 minutes. Inspect the existing run before resubmitting.")


if __name__=="__main__":
    submit(*sys.argv[1:],json.load(sys.stdin))
