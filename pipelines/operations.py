"""One execution engine shared by scheduled and historical dataset workflows."""
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path

import openpyxl
import psycopg
from psycopg.types.json import Jsonb

import ingest
from registry import DATASETS, FILES, PUBLIC, ORIGINS, available
from local_india import FIELDS


class PolicyError(Exception):
    """Only constant, non-sensitive reasons may be displayed in operational logs."""


# Reject secrets, SQL fragments, paths and unknown overrides before recording parameters.
def options(defaults, overrides, day):
    args = {"as_of": str(day), "lookback_days": 1, "max_rejects": 1000}
    for settings in (defaults, overrides):
        if not isinstance(settings, dict) or set(settings) - set(args):
            raise PolicyError("Unsupported parameter")
        args.update(settings)
    for name, low, high in [("lookback_days",1,366),("max_rejects",0,1000000)]:
        if type(args[name]) is not int or not low <= args[name] <= high:
            raise PolicyError("Invalid " + name)
    try:
        if str(date.fromisoformat(args["as_of"])) != args["as_of"]:
            raise ValueError
    except (ValueError, TypeError):
        raise PolicyError("Invalid as_of date") from None
    return args


# Log safe operational reasons only. PostgreSQL exceptions can contain an entire offending row.
def explain(exc):
    if isinstance(exc, PolicyError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "Required input or manifest missing"
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return "Missing parent key. Load referenced dataset first"
    if isinstance(exc, psycopg.Error):
        return "Database operation failed (" + (exc.sqlstate or type(exc).__name__) + ")"
    if isinstance(exc, (ValueError,KeyError)):
        return "Invalid file revision, header or source relationship"
    return "Operation failed (" + type(exc).__name__ + ")"


class Audit:
    # Keep audit commits independent from the business transaction and its possible rollback.
    def __init__(self, db, dag, run, number, stage):
        self.db, self.dag, self.run = db, dag, run
        self.dataset, self.mode = dag.rsplit("_",1)
        self.stage = stage
        self.id = db.execute("""INSERT INTO ops.run_log(dag_id,run_id,try_no,status,stage)
              VALUES (%s,%s,%s,'running',%s) RETURNING attempt_id""", (dag,run,number,stage)).fetchone()[0]
        self.rejects = 0
        self.report("running")

    # Record every transition, including retries, skips and the final reason for a failure.
    def report(self, status, reason=None, code=None, details=None):
        self.db.execute("""UPDATE ops.run_log SET status=%s,stage=%s,error_code=%s,error_reason=%s,
               details=%s,finished_at=CASE WHEN %s<>'running' THEN clock_timestamp() END WHERE attempt_id=%s""",
               (status,self.stage,code,reason,Jsonb(details or {}),status,self.id))
        self.db.execute("INSERT INTO ops.stage_log(attempt_id,stage,status,reason) VALUES(%s,%s,%s,%s)",
                        (self.id,self.stage,status,reason))

    # Store only a pointer to the exact record in the immutable archive, even on failed loads.
    def reject(self, item, index, field, reason):
        self.rejects += 1
        self.db.execute("""INSERT INTO ops.quarantine
             (dataset,source_file,sha256,record_no,field_name,reason,attempt_id)
             VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
             (self.dataset,item["file"],item["sha256"],index,field,reason,self.id))
        if self.rejects > self.args["max_rejects"]:
            raise PolicyError("Quarantine threshold exceeded. Inspect ops.quarantine")

    # Recheck authorization at every task boundary. A change to parameters applies on the next run.
    def control(self, overrides, day, fixed=None):
        enabled, defaults = self.db.execute(
            "SELECT enabled,parameters FROM ops.dag_control WHERE dag_id=%s",(self.dag,)).fetchone()
        self.args = options(defaults,overrides,day) if fixed is None else options({},fixed,day)
        self.db.execute("UPDATE ops.run_log SET parameters=%s WHERE attempt_id=%s",(Jsonb(self.args),self.id))
        return enabled and available(self.dataset)

    # Link revisions and transforms to their destinations even if validation later fails.
    def lineage(self, item):
        for target in item["targets"]:
            self.db.execute("""INSERT INTO ops.lineage
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (self.id,item["file"],item["sha256"],item["key"],target,item["transform"],
                 item["doi"],item["license"]))


# Store a checksum and trusted paths. Never accept source filenames from manual trigger parameters.
def source_items(name, mode, args):
    targets = DATASETS[name]
    if name in PUBLIC:
        for source in ingest.SOURCES:
            if source["domain"] == name:
                mapping = targets
                if name=="pos":
                    mapping = [targets[0],targets[-1]] if source["file"]=="products.csv" else targets[1:]
                yield dict(source,targets=mapping,transform=name+" v2")
    if name in ("grocery","claims"):
        issues=json.loads((ingest.BASE/name/"manifest.json").read_text()).get("issues")
        if issues:
            yield dict(file=name+"/issues.jsonl",sha256=issues["sha256"],targets=["ops.quarantine"],
                       doi="local "+name,license="Local use only",transform="preparation issues")
    for filename in FILES.get(name, ()):
        path = ingest.BASE / filename
        meta = json.loads((path.parent/"manifest.json").read_text())[path.stem]
        if name == "india_products":
            tables = targets
        elif name == "india_customers":
            tables = [targets[int(path.stem=="masks")]]
        else:
            tables = [t for t in targets if t.endswith("."+path.stem) or name=="india_sales"]
        yield dict(file=filename, sha256=meta["sha256"], rows=meta["rows"], targets=tables,
                   doi=ORIGINS[name], license="Local use only",transform="prepared v2")

    # Dated files are already normalized, privacy-filtered CSVs. Full mode replays all prior drops.
    end = date.fromisoformat(args["as_of"])
    start = end - timedelta(days=args["lookback_days"]-1)
    folder = ingest.BASE / "deltas" / name
    for partition in sorted(folder.glob("????-??-??")):
        stamp = date.fromisoformat(partition.name)
        if stamp > end or (mode=="daily" and stamp < start):
            continue
        if set(p.name for p in partition.glob("*.csv")) - {target+".csv" for target in targets}:
            raise PolicyError("Unexpected delivery file name")
        for target in targets:
            path = partition / (target+".csv")
            if not path.is_file():
                continue
            if path.resolve() != path.absolute() or name=="demo":
                raise PolicyError("Unsupported delivery")
            yield dict(file=path.relative_to(ingest.BASE).as_posix(),
                       sha256=hashlib.sha256(path.read_bytes()).hexdigest(),targets=[target],
                       doi="local "+name,license="Local use only",transform="dated CSV v1")


# Archive first, then make all task retries consume the same list of object keys.
def snapshot(audit):
    client = ingest.archive()
    result = []
    for item in source_items(audit.dataset,audit.mode,audit.args):
        data = (ingest.BASE/item["file"]).read_bytes()
        if "privacy.india_masks" in item["targets"]:
            expected = "customer_key as_of age_group name_mask email_mask phone_mask birth_mask".split()
            for row in ingest.csv_rows(data,expected):
                if len(row)!=7 or row[3:]!=["***","***@***","***","****-**-**"]:
                    raise PolicyError("Unmasked identity fields blocked before archive")
        saved = ingest.save_object(client,data,item)
        audit.lineage(saved)
        result.append(saved)
    return result


# Determine exact target column order. Exclude server-enforced synthetic flags from untrusted input.
def columns(db, table):
    return [r[0] for r in db.execute("""SELECT column_name FROM information_schema.columns
          WHERE table_schema=%s AND table_name=%s AND column_name <> 'synthetic'
          ORDER BY ordinal_position""",tuple(table.split(".")))]


# PostgreSQL validates each block. On a type error, subdivide only the bad block down to one record.
def block(db, audit, item, command, rows, fields):
    if not rows:
        return
    try:
        with db.transaction(), db.cursor() as cur, cur.copy(command) as stream:
            for _, row in rows:
                stream.write_row(row)
    except (psycopg.DataError, psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation) as exc:
        if len(rows)>1:
            split = len(rows)//2
            block(db,audit,item,command,rows[:split],fields)
            block(db,audit,item,command,rows[split:],fields)
        else:
            match = re.search(r"column ([a-z_][a-z_0-9]*)",exc.diag.context or "")
            field = exc.diag.column_name or (match.group(1) if match else "record")
            audit.reject(item,rows[0][0],field if field in fields else "record",
                         "Type or constraint violation "+exc.sqlstate)


# Keep check constraints and defaults in a temporary table. Merge valid records by database key.
def insert_rows(db, audit, item, table, rows, header=None, derive_brands=False):
    fields = columns(db,table)
    if header is not None and [v.lower() for v in header] != fields:
        raise PolicyError("CSV header does not match "+table)
    tmp = "buf_"+table.replace(".","_")
    db.execute(f"CREATE TEMP TABLE {tmp} (LIKE {table} INCLUDING DEFAULTS INCLUDING CONSTRAINTS) ON COMMIT DROP")
    names = ",".join(fields)
    command = f"COPY {tmp} ({names}) FROM STDIN"
    chunk = []
    seen = 0
    for index,row in rows:
        seen += 1
        if len(row)!=len(fields):
            audit.reject(item,index,"record","Unexpected column count")
            continue
        if table=="privacy.india_masks" and row[2]=="INVALID":
            audit.reject(item,index,"Date_of_Birth","Invalid or missing birthday")
            continue
        chunk.append((index,tuple(None if v=="" else v for v in row)))
        if len(chunk)>=8192:
            block(db,audit,item,command,chunk,fields)
            chunk = []
    block(db,audit,item,command,chunk,fields)
    if not seen or (item.get("rows") is not None and seen!=item["rows"]):
        raise PolicyError("Source row count mismatch for "+table)
    if derive_brands:
        db.execute(f"INSERT INTO catalog.india_brands SELECT DISTINCT brand FROM {tmp} ON CONFLICT DO NOTHING")
    changed = db.execute(f"INSERT INTO {table} ({names}) SELECT {names} FROM {tmp} ON CONFLICT DO NOTHING").rowcount
    db.execute(f"DROP TABLE {tmp}")
    return changed


# CSVs use target order. The older Indian files have their own headers and stable remapped keys.
def load_csv(db,audit,item,data):
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"),newline=""),strict=True)
    header = next(rows)
    table = item["targets"][-1]
    if item["file"].startswith("india/"):
        if tuple(header)!=FIELDS[Path(item["file"]).stem]:
            raise PolicyError("Indian file structure changed")
        header = None
    return insert_rows(db,audit,item,table,enumerate(rows,2),header,table=="catalog.india_products")

# Stage workbook rows together so invalid numeric and date fields cannot create partial invoices.
def web(db,audit,item,data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        book = openpyxl.load_workbook(io.BytesIO(z.read("Online Retail.xlsx")),read_only=True,data_only=True)
    db.execute("""CREATE TEMP TABLE web_buffer (line_no int, invoice text NOT NULL, sku text NOT NULL,
        description text, quantity int NOT NULL, stamp timestamp NOT NULL, price numeric NOT NULL,
        customer text, country text NOT NULL) ON COMMIT DROP""")
    try:
        rows = iter(book.active.values)
        if tuple(next(rows)) != ("InvoiceNo","StockCode","Description","Quantity","InvoiceDate",
                                 "UnitPrice","CustomerID","Country"):
            raise PolicyError("Online workbook header changed")
        chunk = []
        fields = "line_no invoice sku description quantity stamp price customer country".split()
        for n,row in enumerate(rows,2):
            chunk.append((n,(n,*row)))
            if len(chunk)>=8192:
                block(db,audit,item,"COPY web_buffer FROM STDIN",chunk,fields)
                chunk=[]
        block(db,audit,item,"COPY web_buffer FROM STDIN",chunk,fields)
    finally:
        book.close()
    count=0
    for stmt in [
        "INSERT INTO crm.web_customers SELECT DISTINCT customer FROM web_buffer WHERE customer IS NOT NULL",
        "INSERT INTO catalog.web_products SELECT DISTINCT sku FROM web_buffer",
        "INSERT INTO ecommerce.invoices SELECT DISTINCT invoice,customer,upper(left(invoice,1))='C' FROM web_buffer",
        """INSERT INTO ecommerce.lines SELECT line_no,invoice,sku,description,quantity,stamp,price,country
           FROM web_buffer"""]:
        count += db.execute(stmt+" ON CONFLICT DO NOTHING").rowcount
    return count


# The wholesale file has no ID, so preserve its original record number as the stable key.
def wholesale(db,audit,item,data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        rows=ingest.csv_rows(z.read("Wholesale customers data.csv"),
            "Channel Region Fresh Milk Grocery Frozen Detergents_Paper Delicassen".split())
        return insert_rows(db,audit,item,"wholesale.clients",((i+1,(i,*row)) for i,row in enumerate(rows,1)))


# Load outlet receipts only after the product catalog. Drop dependent lines of rejected receipts.
def retail(db,audit,inputs):
    products, receipts = inputs
    rows = list(ingest.csv_rows(products[1],"ProductId ProductName Variant Category Price Description".split(),";"))
    count = insert_rows(db,audit,products[0],"catalog.pos_products",enumerate(rows,2))
    lookup = ingest.catalog_lookup(db.execute("SELECT product_id,product_name,variant FROM catalog.pos_products"))
    fields = "Outlet Date Time NetSales Tax TotalAmount ReceiptNumber Items TotalItem PaymentMethod UseLoyaltyCard"
    outlets, valid, lines = set(), [], []
    for i,row in enumerate(ingest.csv_rows(receipts[1],fields.split()),2):
        try:
            outlet,day,tm,net,tax,total,ref,names,n,method,loyalty=row
            details=ingest.expand_items(ref,names,n,lookup)
        except ValueError:
            audit.reject(receipts[0],i,"Items","Unknown item, invalid item count or receipt shape")
            continue
        outlets.add(outlet)
        valid.append((i,(ref,outlet,day+" "+tm,net,tax,total,method,loyalty)))
        lines.extend((i,r) for r in details)
    if valid:
        count+=insert_rows(db,audit,receipts[0],"retail.outlets",enumerate(((s,) for s in sorted(outlets)),1))
        count+=insert_rows(db,audit,receipts[0],"retail.receipts",valid)
        keys={k[0] for k in db.execute("SELECT receipt FROM retail.receipts")}
        accepted=[(i,row) for i,row in lines if row[0] in keys]
        if accepted:
            count+=insert_rows(db,audit,receipts[0],"retail.items",accepted)
    return count


# Replay the original fictional bridge plus recorded days and any explicit historical date range.
def demo(db,audit,client):
    end = date.fromisoformat(audit.args["as_of"])
    days = {end-timedelta(days=i) for i in range(audit.args["lookback_days"])}
    if audit.mode=="full":
        for key, in db.execute("SELECT DISTINCT source_file FROM ops.loaded WHERE dataset='demo'"):
            if key.startswith("events-"):
                days.add(date.fromisoformat(key[7:-5]))
        for key, in db.execute("SELECT batch_id FROM ingest.batches WHERE batch_id LIKE 'events-%'"):
            days.add(date.fromisoformat(key[7:]))
    old = db.execute("""SELECT object_key,sha256 FROM ingest.files WHERE batch_id='scenario'
                      UNION ALL SELECT archive_key,sha256 FROM ops.lineage
                      WHERE source_file='scenario.json' LIMIT 1""").fetchone()
    if old:
        data=ingest.read_object(client,dict(key=old[0],sha256=old[1],file="scenario.json"))
        bridge=json.loads(data)["rows"]
    else:
        bridge=ingest.scenario(db)
    changed=0
    for label, payload in [("scenario",bridge)]+[("events-"+str(day),ingest.events(day)) for day in sorted(days) if day<=end]:
        data=json.dumps({"synthetic":True,"rows":payload},sort_keys=True).encode()
        targets=[t.split("(")[0] for name,t in ingest.TARGETS.items() if name in payload]
        item=ingest.save_object(client,data,dict(file=label+".json",sha256=hashlib.sha256(data).hexdigest(),
              targets=targets,doi="AEGIS generator",license="Synthetic demo",transform="demo v1"))
        audit.lineage(item)
        if pending(db,audit,item):
            for name,t in ingest.TARGETS.items():
                if name in payload:
                    changed+=insert_rows(db,audit,item,t.split("(")[0],enumerate(payload[name],1))
            mark(db,audit,item)
    return changed


# Use one receipt namespace for both modes. Full history still rereads every archived record.
def pending(db,audit,item):
    if item["file"].startswith("deltas/") and db.execute(
        "SELECT 1 FROM ops.loaded WHERE dataset=%s AND source_file=%s AND sha256<>%s",
        (audit.dataset,item["file"],item["sha256"])).fetchone():
        raise PolicyError("Dated file was already committed with different bytes")
    return audit.mode=="full" or not db.execute(
        "SELECT 1 FROM ops.loaded WHERE dataset=%s AND source_file=%s AND sha256=%s",
        (audit.dataset,item["file"],item["sha256"])).fetchone()


# Commit the file receipt and its rows in the same PostgreSQL transaction.
def mark(db,audit,item):
    db.execute("INSERT INTO ops.loaded(dataset,source_file,sha256,attempt_id) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
               (audit.dataset,item["file"],item["sha256"],audit.id))


# A dataset lock serializes manual history against daily work without locking unrelated tables.
def merge(audit,items):
    client=ingest.archive()
    name=audit.dataset
    changed=processed=0
    with ingest.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",("ops."+name,))
        if name=="demo":
            changed=demo(db,audit,client)
        pos=[i for i in items if i["transform"]=="pos v2"]
        if pos and any(pending(db,audit,i) for i in pos):
            changed+=retail(db,audit,[(i,ingest.read_object(client,i)) for i in pos])
            for i in pos:
                mark(db,audit,i)
            processed+=2
        for item in items:
            if item in pos or not pending(db,audit,item):
                continue
            data=ingest.read_object(client,item)
            if item["transform"]=="preparation issues":
                for record in data.splitlines():
                    file,digest,n,column=json.loads(record)
                    audit.reject({"file":file,"sha256":digest},n,column,"Invalid source type before grouping")
            else:
                loader={"online v2":web,"wholesale v2":wholesale}.get(item["transform"],load_csv)
                changed+=loader(db,audit,item,data)
            mark(db,audit,item)
            processed+=1
    return {"inserted":changed,"quarantined":audit.rejects,"files_read":processed}


# Run one Airflow task stage and log safe information outside the data transaction.
def execute(dag,run,number,stage,day,overrides,plan=None):
    with ingest.connect() as log:
        log.autocommit=True
        audit=Audit(log,dag,run,number,stage)
        try:
            if not audit.control(overrides,day,plan["args"] if plan else None):
                audit.report("disabled","Dataset disabled by control or local source flags")
                return None
            if stage=="archive":
                files=snapshot(audit)
                result={"args":audit.args,"files":files}
                details={"files":len(files)}
            else:
                for item in plan["files"]:
                    audit.lineage(item)
                result=details=merge(audit,plan["files"])
            audit.report("with_rejects" if audit.rejects else "success",details=details)
            return result
        except Exception as exc:
            reason=explain(exc)
            audit.report("failed",reason,type(exc).__name__,{"quarantined":audit.rejects})
            raise RuntimeError(reason) from None
