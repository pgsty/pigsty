-- psql -X -v reviewed_sha256=<digest from save-rollback.sql> -f migrate.sql
\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ;
SET LOCAL lock_timeout = '5s';
SET LOCAL search_path = pg_catalog;
LOCK TABLE pigsty.inventory IN ACCESS SHARE MODE;

CREATE TEMP TABLE cmdb_before ON COMMIT DROP AS
SELECT :'reviewed_sha256'::text AS reviewed_sha256,
       sha256(convert_to(jsonb_build_object::text, 'UTF8')) AS declarations
FROM pigsty.raw_config;

DO $$
BEGIN
    IF (SELECT reviewed_sha256 FROM pg_temp.cmdb_before) IS DISTINCT FROM
       encode(sha256(convert_to(pg_get_viewdef('pigsty.inventory'::regclass, false), 'UTF8')), 'hex') THEN
        RAISE EXCEPTION 'The current view differs from the reviewed rollback file';
    END IF;
    IF (SELECT cardinality(reloptions) > 0 FROM pg_class WHERE oid = 'pigsty.inventory'::regclass) THEN
        RAISE EXCEPTION 'The current view has custom options. Review and carry them into the replacement';
    END IF;
END $$;

\ir inventory-view.sql

DO $$
DECLARE
    inv jsonb;
    raw_digest bytea;
    expected_children text[];
BEGIN
    SELECT sha256(convert_to(jsonb_build_object::text, 'UTF8')) INTO STRICT raw_digest FROM pigsty.raw_config;
    IF raw_digest IS DISTINCT FROM (SELECT declarations FROM pg_temp.cmdb_before) THEN
        RAISE EXCEPTION 'The declaration projection changed';
    END IF;

    SELECT text INTO STRICT inv FROM pigsty.inventory;
    IF jsonb_typeof(inv) IS DISTINCT FROM 'object'
       OR jsonb_typeof(inv #> '{all,children}') IS DISTINCT FROM 'array'
       OR jsonb_typeof(inv #> '{_meta,hostvars}') IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'The dynamic inventory has an invalid shape';
    END IF;

    SELECT ARRAY(SELECT cls FROM pigsty.group
                 UNION ALL SELECT 'meta' WHERE EXISTS (SELECT FROM pigsty.group)
                 ORDER BY 1) INTO expected_children;
    IF ARRAY(SELECT jsonb_array_elements_text(inv #> '{all,children}') ORDER BY 1) IS DISTINCT FROM expected_children THEN
        RAISE EXCEPTION 'The group list differs from the expected groups';
    END IF;
    IF EXISTS (
        SELECT FROM pigsty.group g
        WHERE jsonb_typeof(inv -> g.cls -> 'hosts') IS DISTINCT FROM 'array'
           OR ARRAY(SELECT jsonb_array_elements_text(inv -> g.cls -> 'hosts') ORDER BY 1)
              IS DISTINCT FROM ARRAY(SELECT host(h.ip) FROM pigsty.host h WHERE h.cls = g.cls ORDER BY 1)
    ) THEN
        RAISE EXCEPTION 'A group has a missing or incorrect host list';
    END IF;
    IF ARRAY(SELECT jsonb_object_keys(inv #> '{_meta,hostvars}') ORDER BY 1)
       IS DISTINCT FROM ARRAY(SELECT DISTINCT to_jsonb(ip) #>> '{}' AS address FROM pigsty.host ORDER BY 1)
       OR EXISTS (SELECT FROM jsonb_each(inv #> '{_meta,hostvars}') WHERE jsonb_typeof(value) IS DISTINCT FROM 'object') THEN
        RAISE EXCEPTION 'The host variable map differs from the declared hosts';
    END IF;
END $$;
COMMIT;
