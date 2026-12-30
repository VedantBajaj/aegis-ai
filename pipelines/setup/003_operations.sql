-- Preserve the original ingest.* receipts. Operations record every new attempt separately.
CREATE SCHEMA ops;
CREATE SCHEMA privacy;
CREATE TABLE privacy.india_masks (
    customer_key integer REFERENCES crm.india_customers, as_of date NOT NULL,
    age_group text CHECK (age_group IN ('under 18','18-24','25-34','35-44','45-54','55-64','65+')),
    name_mask text CHECK (name_mask='***'), email_mask text CHECK (email_mask='***@***'),
    phone_mask text CHECK (phone_mask='***'), birth_mask text CHECK (birth_mask='****-**-**'),
    PRIMARY KEY(customer_key,as_of)
);
CREATE VIEW crm.india_age_groups AS
SELECT DISTINCT ON (customer_key) customer_key, as_of, age_group
FROM privacy.india_masks ORDER BY customer_key,as_of DESC;
GRANT SELECT ON crm.india_age_groups TO team_crm, aegis_ingest;

-- A full DAG is always manual. Only typed, non-secret parameters are accepted.
CREATE TABLE ops.dag_control (
    dag_id text PRIMARY KEY, dataset text NOT NULL, mode text CHECK(mode IN ('daily','full')) NOT NULL,
    enabled boolean NOT NULL DEFAULT true, daily_utc time(0),
    parameters jsonb NOT NULL DEFAULT '{"lookback_days":1,"max_rejects":1000}',
    CHECK (dag_id=dataset||'_'||mode),
    CHECK ((mode='daily')=(daily_utc IS NOT NULL)),
    CHECK (extract(second from daily_utc)=0 AND extract(hour from daily_utc)<24),
    CHECK (jsonb_typeof(parameters)='object' AND parameters - 'lookback_days' - 'max_rejects' - 'as_of' = '{}'::jsonb),
    CHECK (NOT (parameters ? 'lookback_days') OR (jsonb_typeof(parameters->'lookback_days')='number'
           AND (parameters->>'lookback_days')::int BETWEEN 1 AND 366)),
    CHECK (NOT (parameters ? 'max_rejects') OR (jsonb_typeof(parameters->'max_rejects')='number'
           AND (parameters->>'max_rejects')::int BETWEEN 0 AND 1000000)),
    CHECK (NOT (parameters ? 'as_of') OR (jsonb_typeof(parameters->'as_of')='string'
           AND (parameters->>'as_of') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
           AND pg_input_is_valid(parameters->>'as_of','date')))
);
CREATE TABLE ops.run_log (
    attempt_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dag_id text NOT NULL REFERENCES ops.dag_control, run_id text NOT NULL, try_no int NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
    status text NOT NULL, stage text NOT NULL, parameters jsonb NOT NULL DEFAULT '{}',
    details jsonb NOT NULL DEFAULT '{}', error_code text, error_reason text
);
CREATE INDEX run_lookup ON ops.run_log(dag_id, started_at DESC);
CREATE TABLE ops.stage_log (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    attempt_id bigint REFERENCES ops.run_log NOT NULL, stage text NOT NULL,
    logged_at timestamptz NOT NULL DEFAULT clock_timestamp(), status text NOT NULL, reason text
);
CREATE TABLE ops.lineage (
    attempt_id bigint REFERENCES ops.run_log, source_file text, sha256 text NOT NULL,
    archive_key text NOT NULL, destination text NOT NULL, transform text NOT NULL,
    origin text NOT NULL, rights text NOT NULL, PRIMARY KEY(attempt_id,source_file,destination)
);
CREATE TABLE ops.loaded (
    dataset text, source_file text, sha256 text, attempt_id bigint REFERENCES ops.run_log,
    loaded_at timestamptz DEFAULT clock_timestamp(), PRIMARY KEY(dataset,source_file,sha256)
);
-- A locator in a verified file is sufficient for review. Never copy rejected values to logs.
CREATE TABLE ops.quarantine (
    issue_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset text NOT NULL, source_file text NOT NULL, sha256 text NOT NULL, record_no bigint NOT NULL,
    field_name text NOT NULL, reason text NOT NULL, attempt_id bigint REFERENCES ops.run_log,
    found_at timestamptz DEFAULT clock_timestamp(), review_status text NOT NULL DEFAULT 'open'
      CHECK(review_status IN ('open','reviewed','corrected')),
    UNIQUE(dataset,source_file,sha256,record_no,field_name,reason)
);
CREATE VIEW ops.latest AS
SELECT DISTINCT ON (c.dag_id) c.dag_id,c.enabled,c.daily_utc,r.attempt_id,r.run_id,r.try_no,
       r.started_at,r.finished_at,r.status,r.stage,r.error_code,r.error_reason,r.details
FROM ops.dag_control c LEFT JOIN ops.run_log r USING(dag_id)
ORDER BY c.dag_id,r.attempt_id DESC NULLS LAST;

-- These passwordless logins use the existing local Docker socket only. No TCP port is published.
CREATE ROLE aegis_reader LOGIN;
CREATE ROLE aegis_operator LOGIN;
GRANT team_ingest,team_crm,team_catalog,team_ecommerce,team_retail,team_wholesale,team_demo,
      team_services,team_support,team_finance,team_market,team_claims,team_grocery,team_mobility TO aegis_reader;
GRANT aegis_reader TO aegis_operator;
GRANT USAGE ON SCHEMA ops TO aegis_reader,aegis_ingest;
GRANT SELECT ON ALL TABLES IN SCHEMA ops TO aegis_reader,aegis_ingest;
GRANT UPDATE(enabled,daily_utc,parameters) ON ops.dag_control TO aegis_operator;
GRANT UPDATE(review_status) ON ops.quarantine TO aegis_operator;
GRANT INSERT ON ops.run_log,ops.stage_log,ops.lineage,ops.loaded,ops.quarantine TO aegis_ingest;
GRANT UPDATE ON ops.run_log TO aegis_ingest;
GRANT USAGE ON SCHEMA privacy TO aegis_ingest,aegis_operator;
GRANT SELECT,INSERT ON privacy.india_masks TO aegis_ingest;
GRANT SELECT ON privacy.india_masks TO aegis_operator;
