-- Only synthetic test IDs belong here. Commerce data comes in a later phase.
CREATE TABLE aegis.storage_checks (
    run_id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The verification job can add and read receipts, but cannot change history.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA aegis TO aegis_probe;
GRANT SELECT, INSERT ON aegis.storage_checks TO aegis_probe;
