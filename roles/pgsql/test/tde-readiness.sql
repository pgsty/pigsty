----------------------------------------------------------------------
-- File      :   tde-readiness.sql
-- Desc      :   verify TDE keys, WAL encryption and encrypted table reads
-- Ctime     :   2026-12-13
-- Mtime     :   2026-12-13
-- Path      :   roles/pgsql/test/tde-readiness.sql
-- Deps      :   psql, pg_tde in public
-- License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
-- Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
----------------------------------------------------------------------
-- Run as a database administrator with a small, nonempty encrypted table.
-- Use the physical PostgreSQL database, schema and table names.
--   psql -X -d mimus -v probe_schema=dbo -v probe_table=heartbeat -f roles/pgsql/test/tde-readiness.sql

\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT public.pg_tde_verify_server_key(), public.pg_tde_verify_key();
SELECT current_setting('pg_tde.wal_encrypt')::boolean
       AND coalesce(public.pg_tde_is_encrypted(
           format('%I.%I', :'probe_schema', :'probe_table')::regclass), false) AS encrypted
\gset
\if :encrypted
    -- Require a heap read, even when an index-only scan could answer EXISTS.
    SET LOCAL enable_indexscan = off;
    SET LOCAL enable_indexonlyscan = off;
    SET LOCAL enable_bitmapscan = off;
    SELECT EXISTS (SELECT FROM ONLY :"probe_schema".:"probe_table") AS readable
    \gset
    \if :readable
        SELECT current_database() AS database, pg_is_in_recovery() AS replica, 'ok' AS tde_read;
    \else
        DO $$ BEGIN RAISE EXCEPTION 'No visible row in the TDE probe table'; END $$;
    \endif
\else
    DO $$ BEGIN RAISE EXCEPTION 'Expected encrypted WAL and an encrypted probe table'; END $$;
\endif
COMMIT;
