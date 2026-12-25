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
  redirect allowlists before setting `DISABLE_SIGNUP: false`. The standalone
  `.env` enables email signup and auto-confirmation for demos. Both templates
  disable phone signup and phone auto-confirmation by default.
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
`sb-api-key` header for the worker. Only the `Bearer` scheme is case-insensitive.
Keep the `apikey` header on protected REST, Auth and GraphQL routes.
The functions container is limited to
`FUNCTIONS_MEMORY_LIMIT` (default `2g`) shared by all workers, with up to
256 MiB per worker; idle workers are reclaimed under memory pressure.

Scrape `/_internal/metrics` inside the Functions network. Both gateways
block external access to `/functions/v1/_internal/metrics`.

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

Run `make pull` before `make save`. It pulls the bundled Compose stack and
the optional Kong image so offline archives include both gateways.
Use `docker compose pull` for custom overrides.

## Database privileges

On fresh installations, tables and sequences created in `public` by
`postgres` or `supabase_admin` (Studio and Meta) have no automatic grants to
`anon`, `authenticated` or `service_role`. Grant the privileges your API
and Realtime subscribers need and define RLS policies. See the read-only
[client example](client.html). Functions retain PostgreSQL's default
`PUBLIC` execution privilege unless separately revoked.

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

## Existing deployments

Review the [upstream changelog](https://github.com/supabase/supabase/blob/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker/CHANGELOG.md)
before replacing the stack. Services can apply one-way migrations at startup.
Back up both databases, objects, functions, snippets, configuration and keys
together. Preserve local functions when updating the worker and gateways.

`files/supabase.sql` is for fresh installations only. Replacing containers
leaves existing grants intact. Check both creators' default privileges
(`\ddp` in psql) and existing object grants separately. For earlier
versions, see the [archived migration notes](https://github.com/pgsty/pigsty/blob/v4.7.0/app/supabase/README.md#existing-deployments).
