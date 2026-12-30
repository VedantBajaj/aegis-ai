-- One row per workflow with explicit distinction between a completed archive and a finished run.
CREATE VIEW ops.dag_status AS
SELECT dag_id,enabled,daily_utc,run_id,attempt_id,try_no,stage,
       CASE WHEN stage='archive' AND status='success' THEN 'awaiting_load'
            WHEN status IS NULL THEN 'no_attempt' ELSE status END AS state,
       started_at,finished_at,details,error_code,error_reason
FROM ops.latest;

-- Keep the previous configuration for investigation and manual reversal of schedule changes.
CREATE TABLE ops.control_history (
    change_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, dag_id text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT clock_timestamp(), changed_by text NOT NULL,
    previous jsonb NOT NULL, replacement jsonb NOT NULL
);
CREATE FUNCTION ops.log_control_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
    INSERT INTO ops.control_history(dag_id,changed_by,previous,replacement)
        VALUES(OLD.dag_id, session_user, to_jsonb(OLD), to_jsonb(NEW));
    RETURN NEW;
END
$$;
CREATE TRIGGER audit_control AFTER UPDATE ON ops.dag_control
FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*) EXECUTE FUNCTION ops.log_control_change();
GRANT SELECT ON ops.dag_status,ops.control_history TO aegis_reader,aegis_ingest;
