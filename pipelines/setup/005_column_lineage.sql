-- Store metadata only. Changing a formula publishes a new complete, immutable-by-reader snapshot.
CREATE TABLE ops.lineage_versions (
    revision text PRIMARY KEY, published_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE ops.column_rules (
    revision text REFERENCES ops.lineage_versions, target text, spec jsonb NOT NULL,
    PRIMARY KEY (revision,target), CHECK (target = spec->>'target')
);
CREATE TABLE ops.lineage_current (
    singleton boolean PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    revision text NOT NULL REFERENCES ops.lineage_versions
);

-- Start recording the active catalog on new attempts only. Never infer it for old attempts.
CREATE FUNCTION ops.active_revision() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT revision FROM ops.lineage_current $$;
REVOKE EXECUTE ON FUNCTION ops.active_revision() FROM PUBLIC;
ALTER TABLE ops.run_log ADD COLUMN lineage_revision text REFERENCES ops.lineage_versions;
ALTER TABLE ops.run_log ALTER COLUMN lineage_revision SET DEFAULT ops.active_revision();

CREATE VIEW ops.column_lineage AS
SELECT revision,target,spec->>'status' AS status,spec->>'dataset' AS dataset,
       spec->>'data_type' AS data_type,spec->>'grain' AS grain,spec->>'source' AS source,
       spec->>'inputs' AS inputs,spec->>'archive' AS archive,spec->>'prepared' AS prepared,
       spec->>'formula' AS formula,spec->>'context' AS context,spec->>'code' AS code,
       ARRAY(SELECT jsonb_array_elements_text(spec->'parents')) AS parents
FROM ops.column_rules JOIN ops.lineage_current USING (revision);

-- A path includes the filter and key dependencies of each branch, even when branches converge.
CREATE FUNCTION ops.trace_column(wanted text)
RETURNS TABLE(depth integer,path text[],target text,status text,source text,inputs text,
              archive text,prepared text,formula text,grain text,context text,code text)
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE tree AS (
        SELECT 0 AS depth, ARRAY[c.target] AS path, c.*
        FROM ops.column_lineage c WHERE c.target=lower(trim(wanted))
        UNION ALL
        SELECT t.depth+1,t.path || c.target,c.*
        FROM tree t JOIN ops.column_lineage c ON c.target=ANY(t.parents)
        WHERE NOT c.target=ANY(t.path)
    )
    SELECT depth,path,target,status,source,inputs,archive,prepared,formula,grain,context,code
    FROM tree ORDER BY path
$$;
REVOKE EXECUTE ON FUNCTION ops.trace_column(text) FROM PUBLIC;

-- Direct baseline or normalized file receipts. Follow lookup dependencies with trace_column.
-- A receipt proves the file was processed, not which existing keys were skipped on conflict.
CREATE VIEW ops.column_files AS
SELECT c.target,b.dataset,b.source_file,b.sha256,l.archive_key,b.attempt_id,b.loaded_at,
       r.dag_id,r.run_id,r.status,r.lineage_revision,l.transform,
       CASE WHEN starts_with(b.source_file,'deltas/') THEN 'normalized' ELSE 'baseline' END AS delivery
FROM ops.loaded b JOIN ops.lineage l USING (attempt_id,source_file,sha256)
JOIN ops.run_log r USING (attempt_id)
JOIN ops.column_lineage c ON c.dataset=b.dataset AND c.status='implemented'
    AND l.destination=split_part(c.target,'.',1)||'.'||split_part(c.target,'.',2)
    AND (b.source_file=c.archive OR (c.archive='events-*.json' AND b.source_file LIKE 'events-%.json')
         OR starts_with(b.source_file,'deltas/'));

GRANT SELECT ON ops.lineage_versions,ops.lineage_current,ops.column_rules,ops.column_lineage,
                ops.column_files TO aegis_reader,aegis_ingest;
GRANT EXECUTE ON FUNCTION ops.active_revision(),ops.trace_column(text) TO aegis_reader,aegis_ingest;
