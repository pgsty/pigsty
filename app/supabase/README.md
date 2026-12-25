# Supabase

Pigsty manages PostgreSQL and Silo/S3 outside Docker. Compose runs the Supabase
services from [self-hosted/v0.8.7](https://github.com/supabase/supabase/tree/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker),
with Studio `2026.12.21-sha-0ceff90` and Envoy `1.39.6`. The
[inventory](../../conf/supabase.yml) uses PostgreSQL 19 and includes the
extensions, monitoring and backups. See the [Pigsty guide](https://pigsty.io/docs/app/supabase).

## Quick start

For a **new installation** with one host, run these commands from the Pigsty
directory. For upgrades, use the [migration notes](#existing-deployments).

```bash
./configure -c supabase -g
vi pigsty.yml
./deploy.yml
./docker.yml -l supabase
./app.yml -l supabase
```

Before deployment, configure DNS, a trusted HTTPS certificate and the public
domain in `infra_portal`, `node_etc_hosts` and `SUPABASE_PUBLIC_URL`. Set
`SITE_URL` to the frontend and `API_EXTERNAL_URL` to the Auth URL including
`/auth/v1`. The Silo endpoint must also resolve and have a matching certificate.
The default Nginx portal redirects HTTP to HTTPS and proxies to loopback.
Sign in to Studio as `supabase` with the generated `DASHBOARD_PASSWORD`.

`-g` generates a private inventory, including two HS256 API tokens
(`ANON_KEY` and `SERVICE_ROLE_KEY`, valid for five years), the signing secret,
Vault root key, Realtime and Studio keys, log tokens, S3 credentials and
pgBackRest encryption passwords. Back up the inventory securely off the host.
Keep the Vault and backup keys for as long as the encrypted data exists.
Without `-g`, the example uses **public demo credentials**.

## Before serving production traffic

- The supplied inventory disables public registration. Configure SMTP and
  redirect allowlists before setting `DISABLE_SIGNUP: false`. Configure SMS
  before turning on phone signup. The standalone `.env` still auto-confirms
  email and phone accounts for demos.
- Restrict Studio and management routes to trusted operators. Review RLS and
  grants on exposed tables, including those in `public`. Keep the service-role
  key out of browser clients. Functions default to `FUNCTIONS_VERIFY_JWT=false`.
  Enable verification or enforce authorization in each function before
  publishing it. Check webhooks and preflight requests after changing this.
- The example shares a PostgreSQL password across multiple roles including
  `supabase_admin`, a superuser. Use a dedicated cluster and a private network.
  Narrow HBA rules for your topology. Public HTTPS does not provide verified TLS
  on every internal database connection. Run only trusted function code.
- Vector subscribes to selected containers. Its Docker socket mount still
  grants control over the host even when mounted read-only. Use a dedicated
  host or adapt log collection to your isolation requirements.
- The sample is single-host. Test database failover, object storage recovery,
  and application availability independently. Preserve function and snippet
  volumes as well as the databases. Realtime uses a per-start Erlang cookie.
  Clustering requires a shared `RELEASE_COOKIE` and separate discovery and
  networking configuration.

## Configuration

Envoy is the default. Kong `3.9.5` is an optional transition path that
[upstream plans to remove](https://github.com/supabase/supabase/blob/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker/CHANGELOG.md#upcoming-deprecations).
Run Compose commands from the deployed directory and preserve the same
overrides on subsequent starts.

```bash
docker compose -f docker-compose.yml -f docker-compose.kong.yml up -d --wait
```

The default PostgREST schema list is `public,graphql_public`; the `storage` schema is used by the Storage API and is not exposed through PostgREST by default.
Analytics data is stored in the internal `_supabase` database under the `_analytics` schema, controlled by `LOGFLARE_DB` and `LOGFLARE_SCHEMA`.
Supabase Studio Query Performance is supported through `extensions.pg_stat_statements` compatibility wrappers while Pigsty keeps the actual `pg_stat_statements` extension in the `monitor` schema for pg_exporter.
Supabase Vault (`supabase_vault` 0.3.2+) is preloaded via `pg_libs` and reads its
root key through `/pg/bin/pg-getkey` from `/pg/conf/pg.key`. When configuring
manually, set a random 64-hex-character `pg_secret_key` before initialization.
The fallback key derived from the cluster name is predictable.


To enable asymmetric auth, set `JWT_KEYS`, `JWT_JWKS`, and all four
opaque/asymmetric API-key variables together, then enable the verification
override (leaving it disabled preserves legacy HS256 mode):

```bash
docker compose -f docker-compose.yml -f docker-compose.asymmetric.yml up -d
```

Edge Functions always receive `SUPABASE_JWKS` from `JWT_JWKS` and fall back to
legacy HS256 verification when it is empty.
The worker and shared `volumes/functions/deno.jsonc` import map are updated
together, including `@supabase/functions-js`, `@supabase/server`, and the
per-request function slug. See [source provenance](volumes/functions/SOURCE.md).
As on the Supabase platform, the gateways leave `/functions/v1/` CORS to the
function: preflights reach the function and its responses pass through
unchanged, so functions called from a browser must set their own
[CORS headers](https://supabase.com/docs/guides/functions/cors). Both gateways
translate `sb_` publishable/secret keys on this route into an internal
`sb-api-key` header for the worker. The functions container is limited to
`FUNCTIONS_MEMORY_LIMIT` (default `2g`) shared by all workers, with up to
256 MiB per worker; idle workers are reclaimed under memory pressure.

Both gateways restrict `/pg/` metadata CORS to `SUPABASE_PUBLIC_URL` and local
development origins, removing wildcard headers emitted by postgres-meta. This
does not replace the administrator API key requirement.

Gateway templates serialize environment values as YAML and Lua string literals,
so dashboard credentials retain quotes, backslashes, ampersands, and Unicode.
Dashboard usernames must still follow HTTP Basic authentication constraints:
no colon or line breaks. Keep normal Compose quoting when editing `.env`.

`bin/dump` / `bin/load` use standard Docker image archives, including imgproxy,
so image metadata is preserved. Transfer complete files and verify checksums
before loading; Docker 29.7.2 on ARM64 was tested with this workflow.

The complete offline bundle deliberately includes **both** Envoy and Kong.
Run `make pull` before `make save`, even when only one gateway is deployed;
the pull target fetches both independently of `COMPOSE_FILE`. Dump/load check
the complete image/archive set before starting, so a missing optional gateway
does not leave a partially written bundle. Regenerate old rootfs-only imgproxy
archives with the current helper instead of mixing archive formats.

## Single-host validation

On 2026-12-25 isolated 0.8.7 containers on arm64 used PostgreSQL 19
with test roles and the new privilege defaults. Both gateways served the
sample function, accepted lower-case `bearer`, blocked internal metrics
and allowed anonymous reads only on the explicitly granted sample table.
Sign-in, refresh and private object upload/download passed before and after
a database restart. Storage returned a resized PNG through imgproxy using
a shared file volume.

A separate fresh PostgreSQL 19 cluster used the inventory roles, rendered
`pg-db.sql` and all 13 extensions in the database definition. The full
`files/supabase.sql` ran with `ON_ERROR_STOP`. Neither object creator gave
the three API roles automatic access to new tables or sequences. The RLS
example passed, and a database webhook received HTTP 200 through pg_net.
These checks did not cover S3, backups or an in-place upgrade.

On 2026-12-12, version 0.8.6 on a fresh Debian 13 arm64 VM with PostgreSQL 18.7, Envoy and
HS256 passed initial deployment, repeat deployment and two VM restarts.
All 11 services became healthy. Tests covered HTTPS, Studio access and logs,
Auth login and refresh, PostgREST CRUD with RLS, Realtime Postgres Changes
over WSS, Edge Functions and private Storage uploads and signed downloads.
After reboot, the SHA-256 digest of an object in Silo matched the value
decrypted from Vault. The initial full backup and `pgbackrest check` succeeded.
This run did not exercise Kong, asymmetric signing, HA or in-place upgrades.

## Existing deployments

### From 0.8.6 to 0.8.7

Review the [upstream changes](https://github.com/supabase/supabase/blob/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker/CHANGELOG.md#087---2026-12-21).
Rehearse on a restored copy. Back up both databases, objects, functions,
snippets, local settings and keys together before recreating containers.
Keep the matching old images and backups for rollback.

- Update Studio, Auth, Realtime, Storage, Meta and Edge Runtime together.
  Pigsty also uses [imgproxy 4.0.28](https://github.com/imgproxy/imgproxy/releases/tag/v4.0.28)
  for the SVG filtering and memory fixes. Rebuild offline archives.
- Preserve local functions when merging `volumes/functions/main`, including
  `metrics.ts`. Update **both** Envoy and Kong routes. Test lower-case
  `bearer` authentication and confirm `/functions/v1/_internal/metrics`
  returns 404 through the gateway. Scrape `/_internal/metrics` only inside
  the Functions network. Audit functions using transformers.js or `caches`
  before switching runtimes. Check handling of the new worker 503 errors.
- Auth closes idle PostgreSQL connections after one second by default.
  Phone signup and automatic phone confirmation default to off in both
  install paths. Retain any intentional overrides. Verify sign-in, refresh
  and recovery after a PostgreSQL restart.
- Storage re-enables RLS on its own tables. Check policies for uploads and
  downloads with the intended roles before allowing traffic.
- **New databases** no longer give `anon`, `authenticated` or `service_role`
  automatic grants on new `public` tables or sequences created by `postgres`
  or `supabase_admin`. Grant only the required privileges, including `SELECT`
  for Realtime subscribers. RLS policies still apply. Functions keep the
  PostgreSQL default `PUBLIC` execution privilege unless separately revoked.
  See [client.html](client.html) for a read-only example.
- **Existing databases** retain their grants. Review default privileges and
  actual table grants separately. Do not rerun `files/supabase.sql` on a
  populated instance. The fresh baseline also retains the version-aware
  pg_net event trigger from the database migrations.

### From 0.8.4 to 0.8.6

**Realtime and Logflare apply one-way migrations at startup.** Schedule a
maintenance window, stop writes and verify a restorable backup of both
`postgres` and `_supabase`, Silo/S3 objects, functions, snippets, the inventory,
`.env`, certificates and local overrides. Rehearse on a copy first. For rollback,
restore the matching data and configuration together with the old images.
See the [0.8.5 and 0.8.6 release notes](https://github.com/supabase/supabase/blob/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker/CHANGELOG.md).

1. Merge the new settings into the existing inventory. Keep all existing
   credentials and encryption keys. **Do not rerun `configure -g`, `deploy.yml`
   or the fresh-install baseline `files/supabase.sql` for this upgrade.**
   Upstream database initialization files did not change between these tags.
2. For a colocated proxy, explicitly set `API_GW_HTTP_PORT: "127.0.0.1:8000"`
   and `KONG_HTTPS_PORT: "127.0.0.1:8844"`. Old numeric overrides publish on
   all interfaces. Match the Nginx upstream, enforce HTTPS and apply the new
   portal settings separately. Use `overwrite_forwarded_headers` only when
   Pigsty Nginx terminates client TLS. Check your existing signup settings.
3. Deploy the Compose files, Realtime entrypoint, gateway templates, complete
   Edge Functions worker and Vector config together. Preserve custom functions
   and overrides. For the standard Envoy and HS256 installation, run
   `./app.yml -l supabase`. For custom combinations, use the install and config
   tags first and run Compose with your selected overrides. Wait for health.
4. Verify sign-in, PostgREST, Realtime Postgres Changes, an upload and download,
   Edge Functions and Studio logs. Check long-running clients against the new
   300-second portal and Envoy idle timeouts. The gateway adds a restrictive
   CSP to Storage, REST and function responses. Signed upload URLs default to
   7200 seconds. Set `UPLOAD_SIGNED_URL_EXPIRATION_TIME: 60` for the old window.

On 2026-12-12, an isolated PostgreSQL 18.7 test upgraded Realtime
`v2.148.3` to `v2.177.1` and Logflare `1.50.15` to `1.56.0`.
Both services reached readiness and the pre-upgrade log events remained
in PostgreSQL. Restoring the two pre-upgrade dumps into empty databases
recovered the earlier migration versions and events. This test used synthetic
data and only those two services.

### From 0.8.2 to 0.8.4

**Back up the database first: Storage migrations in this update are one-way.**
Storage `v1.89.12` migrates the `storage` schema when it starts; after that,
going back to Storage `v1.74.0` makes every upload fail. Confirm a recent
recoverable PostgreSQL backup (`pig pb info`) before recreating the containers. If
the instance ever ran Storage `v1.72.0`-`v1.72.3` (Pigsty did not ship those;
only possible with a manually pinned image), apply the fix from
[storage#1394](https://github.com/supabase/storage/issues/1394) first.

Upstream `docker/volumes/db/` and its bundled `supabase/postgres` image are
identical in 0.8.2 and 0.8.4. Auth, Storage, and Realtime apply their own schema migrations at startup with their
existing roles. Fresh installs now preload `supabase_vault` (`0.3.2+`) via
`/pg/bin/pg-getkey` instead of `pgsodium`, while existing clusters running
`pgsodium` do not require database extension changes for `0.8.4`. A database
that has not yet been upgraded to 0.8.2 still needs the steps in the next
section first.

Review these behavior changes before updating:

- Edge Functions: the gateway no longer answers preflights or adds CORS headers
  on `/functions/v1/`; browser-called functions must handle CORS, including
  `OPTIONS`, themselves. Only the main worker's own errors (`404 NOT_FOUND`,
  `401`, `503 BOOT_ERROR`) carry CORS headers. The sample `hello` function does
  not set any.
- Edge Functions: set `FUNCTIONS_MEMORY_LIMIT` in `apps.supabase.conf` (or
  `.env`) before recreating if your functions need more than the default `2g`;
  memory-pressure cleanup requires cgroup v2. Requests now time out after 150 s
  of inactivity (400 s wall clock); the old Pigsty Nginx portal applied a
  120 s `proxy_read_timeout`. Legacy roots such as DigiCert Global Root CA
  were removed from the runtime's TLS store; if `fetch()` fails for such
  servers, add `DENO_TLS_CA_STORE: mozilla,system` to the `functions`
  environment.
- OAuth/OIDC discovery: the bare `/.well-known/oauth-authorization-server`
  route is removed. Use `/.well-known/oauth-authorization-server/auth/v1`,
  `/auth/v1/.well-known/oauth-authorization-server`, or
  `/auth/v1/.well-known/openid-configuration`; the `/auth/v1/` discovery routes
  no longer require an API key.
- Realtime runs as UID 65534 (`nobody`). In 0.8.4 it had no mounts.
  Custom mounts such as `DB_SSL_CA_CERT` must be readable by that UID. Postgres
  Changes subscriptions now match schema and table names exactly. The 0.8.3
  `REGION: us-east-1` workaround is not needed.
- Storage: writes blocked by a trigger on `storage.objects` return
  `AccessDenied`; resumable (TUS) uploads idle for 60 s are aborted.
- Auth: creating users through the admin API, including Studio, enforces the
  password strength policy.
- imgproxy 4 ignores removed 3.x variables; the template sets none of them.
  Version 0.8.4 used Logflare `1.50.x`. Version 0.8.6 moves to `1.56.0`.

Service names are unchanged, so update the files and recreate the stack with the
same Compose override combination as before. For the default Envoy + HS256 stack,
`./app.yml -l supabase` updates `/opt/supabase` and runs `docker compose up -d`.

### From releases before 0.8.2

The old template used a Compose service named `kong`; this release calls the
gateway `api-gw`. Before replacing the old Compose files, run `docker compose
down` with the **old** configuration, without `-v`. This stops the old gateway
and releases the published gateway ports while preserving named volumes and the external
Pigsty databases/S3 data. Then update the files and start the new stack. Merely
running the new `up -d` leaves the old `kong` service as an orphan and can cause
port/container-name conflicts. Review any locally added services first; do not
indiscriminately remove orphans.

`files/supabase.sql` is a fresh-install baseline, not a replayable upgrade script.
Updating containers does not apply its new SQL grants or clear settings from an
existing database. Version `0.8.2` removes the SQL-visible
`app.settings.jwt_secret` and `PGRST_APP_SETTINGS_JWT_SECRET` settings; JWT
verification remains configured by the application-level variables, and
`app.settings.jwt_exp` remains available.

Before this change, review custom SQL functions that depend on
`current_setting('app.settings.jwt_secret')`. If they still need a signing
secret, migrate them to a restricted Vault secret as described in
[upstream PR #45003](https://github.com/supabase/supabase/pull/45003), with access
limited to the function owner and no public RPC exposing the decrypted value.
Do not copy the secret into SQL-visible settings again.

After reviewing those dependencies and backing up the target database, connect
with an administrator account and apply the narrow, idempotent SQL migration
below to reset the old database-level secret and grant `extensions` schema USAGE
to the webhook owner `supabase_functions_admin`, preserving JWT expiration and
existing data:

```bash
psql -X -v ON_ERROR_STOP=1 -d '<target-supabase-database>' <<'SQL'
BEGIN;
DO $$
BEGIN
    EXECUTE format('ALTER DATABASE %I RESET "app.settings.jwt_secret"', current_database());
END
$$;
GRANT USAGE ON SCHEMA extensions TO supabase_functions_admin;
COMMIT;
SQL
```

Remove the old database parameter from your deployment inventory as well as
updating Compose. This migration only resets the database-level setting used by the
old template. If you added the secret through `ALTER ROLE`, a server setting, or
custom session SQL, review and remove those separate sources too. Recreate
PostgREST with the new Compose configuration, and reconnect clients; existing
sessions can retain the old value. Verify in a new session as an ordinary
application role, without printing any secret:

```sql
SELECT nullif(current_setting('app.settings.jwt_secret', true), '') IS NULL
       AS jwt_secret_removed;
SELECT has_schema_privilege('supabase_functions_admin', 'extensions', 'USAGE')
       AS webhook_extensions_usage;
```

For older deployments, also check the Storage role's prerequisite in the target
Supabase database:

```sql
SELECT current_database(),
       has_database_privilege('supabase_storage_admin', current_database(), 'CREATE');
-- If missing, apply as the database administrator; replace postgres if renamed.
GRANT CREATE ON DATABASE postgres TO supabase_storage_admin;
```

Review and apply the upstream
[2026-07-30 pg_cron privilege migration](https://github.com/supabase/postgres/blob/develop/migrations/db/migrations/20260730000000_revoke_trigger_on_cron_tables_from_postgres.sql)
separately if the existing database does not contain it, preserving local
customizations. Never replay the entire baseline over an existing installation.
Fresh-install and same-version recreation tests do not replace a rehearsal of
your existing database's version-specific upgrade path.
