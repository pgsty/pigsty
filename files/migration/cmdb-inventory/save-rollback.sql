-- Run with psql -XqAt -v ON_ERROR_STOP=1. Keep stdout in a private rollback file.
SET search_path = pg_catalog;
SELECT format(
    E'-- cmdb-view-sha256 %s\nCREATE OR REPLACE VIEW pigsty.inventory%s AS\n%s',
    encode(sha256(convert_to(pg_get_viewdef(c.oid, false), 'UTF8')), 'hex'),
    coalesce((
        SELECT ' WITH (' || string_agg(format('%I = %L', option_name, option_value), ', ' ORDER BY option_name) || ')'
        FROM pg_options_to_table(c.reloptions)
    ), ''),
    pg_get_viewdef(c.oid, false)
)
FROM pg_class c
WHERE c.oid = 'pigsty.inventory'::regclass AND c.relkind = 'v';
