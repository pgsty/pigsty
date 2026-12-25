# App

Here are some docker compose templates for popular applications that works well with PostgreSQL

Single-image utilities intentionally follow their established upstream channel
(`latest`, an untagged image, `stable`, or a major-version tag). Exact pins are
reserved for coordinated multi-image stacks, migrations, or vendored source
snapshots that must move together. Pin a floating APP explicitly at deployment
time when a controlled rollout or rollback window is required.

* [Supabase](supabase/) : The open source Firebase alternative, built on Postgres
* [Keycloak](keycloak/) : Identity and access management with Pigsty PostgreSQL
* [FerretDB](ferretdb/) : MongoDB-compatible API backed by PostgreSQL and DocumentDB
* [PgAdmin4](pgadmin/) : Postgres Admin Tools
* [PgWeb](pgweb/) : Postgres Web Console
* [ByteBase](bytebase/) : Postgres DDL Migration
* [PostgREST](postgrest/) : Auto-Generated PG Backend REST API
* [Kong](kong/) : Kong API Gateway
* [Gitea](gitea/) : Self-Hosting Git Services
* [Wiki](wiki/) : Local Wiki Service
* [NocoDB](nocodb/) : Open source airtable alternative
* [Odoo](odoo/) : Open Source ERP
* [Dify](dify/) : Open Source AI Workflow Platform for GenAI Apps.
* [Immich](immich/) : High performance self-hosted photo and video management
* [Metabase](metabase/) : Fast analytics with the friendly UX and integrated tooling
* [Maybe](maybe/) : Personal finance app for existing installations (upstream archived)
* [JumpServer](jumpserver/) : Open-source PAM / bastion host with Pigsty PostgreSQL
* [Jupyter](jupyter/) : Run jupyter notebook, the data analysis IDE with docker
* [Electric](electric/) : Postgres sync engine for frontend applications
* [Hermes](hermes/) : VM installation guide for Hermes Agent with an external GLM provider
* [Hindsight](hindsight/) : Agent memory service backed by Postgres
* [InsForge](insforge/) : Backend platform built on Postgres
* [Mattermost](mattermost/) : Self-hosted team collaboration service
* [Discourse](discourse/) : Forum with Pigsty PostgreSQL and embedded Redis
* [Silo](silo/) : S3-compatible object storage maintained by Pigsty
* [PG Exporter](pg_exporter/) : PostgreSQL metrics exporter
* [Registry](registry/) : Docker Registry pull-through cache and UI
* [Teable](teable/) : AI-enabled no-code database
* etc....



**Docker**

Install Docker with the [`docker.yml`](../docker.yml) playbook.
If you wish to use a mirror, add them to `docker_registry_mirrors`. To use another registry: 

```bash
docker login quay.io
```


## Configuration overrides

Values under `apps.<app>.conf` in the Pigsty inventory are **literal values**.
`app.yml` writes them to a mode-0600 `.env` file, preserving dollar signs,
quotes, backslashes, Unicode and whitespace through Docker Compose parsing.
Booleans become `true`/`false`; `null` clears a value.

Do not put `${OTHER_VARIABLE}` expressions in `apps.<app>.conf` expecting a
second expansion by Compose. Resolve them with Ansible/Jinja first, provide
the final value, or leave the application's Compose default in place. This is
especially important when updating older inventories with derived connection
URLs. Passwords embedded in URLs still require the application's normal URL
encoding; dotenv quoting is not URL encoding.

For a bundled template with a supplied `.env` and inventory overrides,
`app_install` writes the merged file in one operation. It resets local edits
to the template and inventory values, even when run by itself. Use
`-t app_config` to change only the configured keys on an installed app.
Recreate affected containers to pick up changes, for example with
`-t app_config,app_launch`. Custom `src` directories keep recursive copying.

For fresh [Supabase](supabase/) and [Keycloak](keycloak/) installations,
use `./configure -c supabase -g` or `./configure -c app/keycloak -g`. Store
the generated inventory securely. Preserve it on upgrade. Restrict public
ports and management paths before enabling access, including when a portal
is configured. Docker can publish ports independently of Nginx.

Hand-edited `.env` files retain Docker Compose's usual interpolation rules.
Application Makefiles use Compose to resolve their configuration instead of
parsing dotenv files as Make syntax.

## Pinning images

For reproducible rollouts set a full image reference in `apps.<app>.conf`
or in the standalone `.env`. For instance, set `PGWEB_IMAGE` to the tested
repository and tag, or use `repository@sha256:...` with the complete digest.
Unset overrides keep the existing release channels. Review the resolved
list with `docker compose config --images` before pulling or building a cache.

| Template | Full image reference |
|----------|----------------------|
| Bytebase, Electric, Gitea | `BB_IMAGE`, `ELECTRIC_IMAGE`, `GITEA_IMAGE` |
| Kong gateway and bootstrap | `KONG_IMAGE` |
| Keycloak | `KEYCLOAK_IMAGE` |
| Registry and UI | `REGISTRY_IMAGE`, `REGISTRY_UI_IMAGE` |
| NocoDB, Teable, Wiki.js | `NC_IMAGE`, `TEABLE_IMAGE`, `WIKI_IMAGE` |
| pgAdmin, pgweb | `PGADMIN_IMAGE`, `PGWEB_IMAGE` |
| PG Exporter, PostgREST | `PG_EXPORTER_IMAGE`, `POSTGREST_IMAGE` |
| Dify auxiliary containers | `DIFY_INIT_IMAGE`, `DIFY_REDIS_IMAGE`, `DIFY_SQUID_IMAGE`, `DIFY_NGINX_IMAGE` |

Both Dify proxies use the same Squid image. Keep the application components
on their coordinated versions. A replacement image must provide the runtime
and health commands used by its template, including any image health check.
Record the tested digest with the inventory and back up data before upgrades.

## Upgrading existing installations

Check the installed inventory and save the old Compose files before running
`app.yml`. The following updates need additional steps.

- [JumpServer 5.3](jumpserver/README.md#upgrade-from-521-to-530) combines
  services. Run `make down` with the **5.2 Compose file** before replacing it
  so the old Celery scheduler cannot run alongside Core.
- [Immich v4](immich/README.md#upgrading-from-v3) adds a server cache. Check
  vector extension versions and back up PostgreSQL and the media directory together.
- [Supabase 0.8.7](supabase/README.md#from-086-to-087) changes default API
  grants for new databases. Preserve existing grants, local functions and keys.
- [Discourse](discourse/README.md#image-build-and-operation) pins the Launcher
  and application together. Update both refs and schedule a rebuild.
- [Dify](dify/README.md) stays on 1.20.0 pending a PostgreSQL fix for the
  human input timeout task.

## Starting and checking applications

Run Make from the installed directory. Use a recent Docker Compose plugin
with `up --wait --wait-timeout` and JSON configuration output. Follow the
app's README for initial migrations, notably Kong bootstrap and Odoo init.

- `make up` applies configuration and waits for containers to become healthy
  or running. It does not pull an updated copy of every local image. Use
  `make pull` first for a planned upgrade. An application with an incomplete
  migration can remain unhealthy after the command times out.
- For templates defining `WAIT_TIMEOUT`, use `make up WAIT_TIMEOUT=900` to
  allow 15 minutes for slow initial deployments. PG Exporter checks its
  HTTP endpoint from the host. Discourse manages its own build and wait.
- `make health` checks the main service or an application endpoint. Use
  `docker compose ps -a` to inspect workers and one-shot jobs separately.
  For services without a container probe, Compose checks only that the
  process is running. Test a business request after each upgrade.
- Use `make stop` to retain containers and `make start` to resume them.
  `make down` removes the containers. To apply changed settings use
  `make up`. Restart behavior varies for stacks with migration jobs.

Dify, Hindsight, Immich, InsForge, JumpServer, Keycloak, Maybe, Supabase and
Teable previously removed containers on `make stop`. Use `make down` when you
need that behavior.

## Running multiple apps on one host

Check the resolved host ports before launch. A portal pointing at loopback
does not change Docker's published interfaces. For a local Nginx upstream,
use a loopback bind when the template accepts an address and port, and update
the corresponding portal if the port changes. Keep service-internal ports
numeric. These defaults separate services that previously shared a host port.
Existing explicit settings still take precedence. When upgrading, keep your
old values in the inventory or update the portal, firewall and clients together.

| Service | Former host port | New host port | Setting |
|---------|-----------------:|--------------:|---------|
| JumpServer KoKo | 5001 (Dify) | 5005 | `KOKO_WEB_PROXY_PORT` |
| Hindsight API | 8888 (Jupyter) | 8892 | `HINDSIGHT_API_PUBLISH_PORT` |
| Standalone Kong HTTP | 8000 (Supabase) | 8800 | `KONG_PORT` |
| Standalone Kong HTTPS | 8443 (Mattermost Calls) | 8843 | `KONG_PORT_SSL` |
| Supabase optional Kong HTTPS | 8443 (Mattermost Calls) | 127.0.0.1:8844 | `KONG_HTTPS_PORT` |

From the Pigsty root, run `bin/check-app` with Python 3, GNU Make, jq and the
Docker Compose plugin. It renders each template with all profiles and checks
Make targets, port overrides, Immich caches, JumpServer services, both
Supabase gateways and the offline image list. It tests bundled defaults
without launching containers or applying shell overrides. Run
`docker compose config -q` in an installed app directory to validate local
settings without printing secrets.
Check `docker compose ps` and exercise a real application request through the
portal. A running container alone does not confirm successful migrations,
working background jobs or access to object storage.

**Portals**

There are several predefined portals

```yaml
postgrest : { domain: api.pigsty  ,endpoint: "127.0.0.1:8884"   }
pgadmin   : { domain: adm.pigsty  ,endpoint: "127.0.0.1:8885"   }
pgweb     : { domain: cli.pigsty  ,endpoint: "127.0.0.1:8886"   }
bytebase  : { domain: ddl.pigsty  ,endpoint: "127.0.0.1:8887"   }
jupyter   : { domain: lab.pigsty  ,endpoint: "127.0.0.1:8888" ,websocket: true }
gitea     : { domain: git.pigsty  ,endpoint: "127.0.0.1:8889" ,websocket: true }
silo      : { domain: sss.pigsty  ,endpoint: "127.0.0.1:9000"   }
wiki      : { domain: wiki.pigsty ,endpoint: "127.0.0.1:9002"   }
noco      : { domain: noco.pigsty ,endpoint: "127.0.0.1:9003"   }
odoo      : { domain: odoo.pigsty ,endpoint: "127.0.0.1:8069" ,websocket: true }
supa      : { domain: supa.pigsty ,endpoint: "127.0.0.1:8000" ,websocket: true ,enforce_https: true ,overwrite_forwarded_headers: true ,proxy_read_timeout: 300 }
keycloak  : { domain: sso.pigsty  ,endpoint: "127.0.0.1:8891" ,enforce_https: true ,overwrite_forwarded_headers: true }
dify      : { domain: dify.pigsty ,endpoint: "127.0.0.1:5001" ,websocket: true }
immich    : { domain: photo.pigsty ,endpoint: "127.0.0.1:2283" ,websocket: true }
maybe     : { domain: maybe.pigsty ,endpoint: "127.0.0.1:5002" ,websocket: true }
jumpserver: { domain: jump.pigsty  ,endpoint: "127.0.0.1:8080" ,websocket: true }
discourse : { domain: ask.pigsty   ,endpoint: "unix:/data/app/discourse/shared/nginx.http.sock" ,websocket: true }
electric  : { domain: elec.pigsty  ,endpoint: "127.0.0.1:8002" ,websocket: true }
hindsight : { domain: hs.pigsty    ,endpoint: "127.0.0.1:9999" }
insforge  : { domain: isf.pigsty   ,endpoint: "127.0.0.1:7130" ,websocket: true }
mattermost: { domain: mm.pigsty    ,endpoint: "127.0.0.1:8065" ,websocket: true }
registry  : { domain: d.pigsty     ,endpoint: "127.0.0.1:5000"   }
teable    : { domain: tea.pigsty   ,endpoint: "127.0.0.1:8890" ,websocket: true }
```

**Pull Image**

```bash
docker pull dpage/pgadmin4
docker pull quay.io/keycloak/keycloak:26.8.4
docker pull sosedoff/pgweb
docker pull pgsty/pg_exporter
docker pull postgrest/postgrest
docker pull bytebase/bytebase:latest
docker pull quay.io/jupyter/minimal-notebook:latest
#docker pull quay.io/jupyter/scipy-notebook:latest
docker pull alpine
docker pull metabase/metabase:v0.64.x
docker pull registry:3.1.5
docker pull joxit/docker-registry-ui:2.6.0
docker pull andrewjones/schemaspy-postgres
docker pull requarks/wiki:2
docker pull gitea/gitea
docker pull kong:latest
docker pull odoo:19.0
docker pull nocodb/nocodb:latest
docker pull ghcr.io/immich-app/immich-server:v4
docker pull ghcr.io/immich-app/immich-machine-learning:v4
docker pull docker.io/valkey/valkey:9.1.5@sha256:9ab374a75bc29ec827307db7fb922365ce1e0af211366a886cbf4cc1aa74d93b
docker pull ghcr.io/maybe-finance/maybe:stable
docker pull redis:7-alpine
docker pull docker.io/pgsty/silo:latest
docker pull registry.cn-beijing.aliyuncs.com/jumpservice/core:v5.3.0-ce
docker pull registry.cn-beijing.aliyuncs.com/jumpservice/koko:v5.3.0-ce
docker pull registry.cn-beijing.aliyuncs.com/jumpservice/web:v5.3.0-ce
docker pull redis:7.4.12-bookworm
```


**Make Cache**

```bash
mkdir -p /tmp/docker
docker save quay.io/keycloak/keycloak:26.8.4 | gzip -9 -c > /tmp/docker/keycloak.tgz
docker save dpage/pgadmin4                    | gzip -9 -c > /tmp/docker/pgadmin4.tgz
docker save sosedoff/pgweb                    | gzip -9 -c > /tmp/docker/pgweb.tgz
docker save pgsty/pg_exporter                 | gzip -9 -c > /tmp/docker/pg_exporter.tgz
docker save postgrest/postgrest               | gzip -9 -c > /tmp/docker/postgrest.tgz
docker save bytebase/bytebase:latest          | gzip -9 -c > /tmp/docker/bytebase.tgz
docker save quay.io/jupyter/minimal-notebook:latest | gzip -9 -c > /tmp/docker/jupyter.tgz
docker save alpine                           | gzip -9 -c > /tmp/docker/alpine.tgz
docker save metabase/metabase:v0.64.x         | gzip -9 -c > /tmp/docker/metabase.tgz
docker save registry:3.1.5                   | gzip -9 -c > /tmp/docker/registry.tgz
docker save joxit/docker-registry-ui:2.6.0   | gzip -9 -c > /tmp/docker/registry-ui.tgz
docker save andrewjones/schemaspy-postgres   | gzip -9 -c > /tmp/docker/schemaspy.tgz
docker save requarks/wiki:2                   | gzip -9 -c > /tmp/docker/wiki.tgz
docker save gitea/gitea                       | gzip -9 -c > /tmp/docker/gitea.tgz
docker save kong:latest                       | gzip -9 -c > /tmp/docker/kong.tgz
docker save odoo:19.0                         | gzip -9 -c > /tmp/docker/odoo.tgz
docker save nocodb/nocodb:latest              | gzip -9 -c > /tmp/docker/nocodb.tgz
docker save ghcr.io/immich-app/immich-server:v4           | gzip -9 -c > /tmp/docker/immich-server.tgz
docker save ghcr.io/immich-app/immich-machine-learning:v4 | gzip -9 -c > /tmp/docker/immich-machine-learning.tgz
docker save docker.io/valkey/valkey:9.1.5@sha256:9ab374a75bc29ec827307db7fb922365ce1e0af211366a886cbf4cc1aa74d93b | gzip -9 -c > /tmp/docker/valkey.tgz
docker save ghcr.io/maybe-finance/maybe:stable           | gzip -9 -c > /tmp/docker/maybe.tgz
docker save redis:7-alpine                                | gzip -9 -c > /tmp/docker/redis.tgz
docker save docker.io/pgsty/silo:latest                   | gzip -9 -c > /tmp/docker/silo.tgz
docker save registry.cn-beijing.aliyuncs.com/jumpservice/core:v5.3.0-ce | gzip -9 -c > /tmp/docker/jumpserver-core.tgz
docker save registry.cn-beijing.aliyuncs.com/jumpservice/koko:v5.3.0-ce | gzip -9 -c > /tmp/docker/jumpserver-koko.tgz
docker save registry.cn-beijing.aliyuncs.com/jumpservice/web:v5.3.0-ce | gzip -9 -c > /tmp/docker/jumpserver-web.tgz
docker save redis:7.4.12-bookworm                         | gzip -9 -c > /tmp/docker/jumpserver-redis.tgz
```


**Load Cache**

```bash
cat /tmp/docker/pg_exporter.tgz  | gzip -d -c - | docker load;
cat /tmp/docker/postgrest.tgz    | gzip -d -c - | docker load;
cat /tmp/docker/pgweb.tgz        | gzip -d -c - | docker load;
gzip -dc /tmp/docker/keycloak.tgz | docker load
cat /tmp/docker/pgadmin4.tgz     | gzip -d -c - | docker load;
cat /tmp/docker/bytebase.tgz     | gzip -d -c - | docker load;
cat /tmp/docker/jupyter.tgz      | gzip -d -c - | docker load;
cat /tmp/docker/wiki.tgz         | gzip -d -c - | docker load;
cat /tmp/docker/gitea.tgz        | gzip -d -c - | docker load;
cat /tmp/docker/kong.tgz         | gzip -d -c - | docker load;
cat /tmp/docker/odoo.tgz         | gzip -d -c - | docker load;
cat /tmp/docker/alpine.tgz       | gzip -d -c - | docker load;
cat /tmp/docker/metabase.tgz    | gzip -d -c - | docker load;
cat /tmp/docker/registry.tgz     | gzip -d -c - | docker load;
cat /tmp/docker/registry-ui.tgz  | gzip -d -c - | docker load;
cat /tmp/docker/schemaspy.tgz    | gzip -d -c - | docker load;
cat /tmp/docker/nocodb.tgz       | gzip -d -c - | docker load;
cat /tmp/docker/immich-server.tgz           | gzip -d -c - | docker load;
cat /tmp/docker/immich-machine-learning.tgz | gzip -d -c - | docker load;
cat /tmp/docker/valkey.tgz                  | gzip -d -c - | docker load;
cat /tmp/docker/maybe.tgz                   | gzip -d -c - | docker load;
cat /tmp/docker/redis.tgz                   | gzip -d -c - | docker load;
cat /tmp/docker/silo.tgz                    | gzip -d -c - | docker load;
cat /tmp/docker/jumpserver-core.tgz         | gzip -d -c - | docker load;
cat /tmp/docker/jumpserver-koko.tgz         | gzip -d -c - | docker load;
cat /tmp/docker/jumpserver-web.tgz          | gzip -d -c - | docker load;
cat /tmp/docker/jumpserver-redis.tgz        | gzip -d -c - | docker load;
```


## Software

There are lots of software using PostgreSQL / Redis.

* Gitlab : Code Management
* Jira : Project Management
* Confluence: Document Management
* Harbour : Image Management
* JupyterLab : Data Analysis
* Grafana : Data Visualization
* Mastodon : Social Network
* Discourse : Community

```bash
docker pull tootsuite/mastodon                          # latest   # 1.76GB
docker pull cptactionhank/atlassian-confluence:7.7.3    # 7.7.3    # 835MB
docker pull cptactionhank/atlassian-jira-software:8.1.0 # 8.1.0    # 531MB
docker pull quay.io/jupyter/scipy-notebook              # latest
docker pull gitlab/gitlab-ee                            # latest   # 2.69GB
docker pull grafana/grafana-oss                         # latest   # 286MB
```

**Make Cache for Software**

```bash
docker save tootsuite/mastodon cptactionhank/atlassian-confluence:7.7.3 cptactionhank/atlassian-jira-software:8.1.0 quay.io/jupyter/scipy-notebook gitlab/gitlab-ee grafana/grafana-oss | gzip -c - > /tmp/docker.tgz
cat /tmp/docker.tgz | gzip -d -c - | docker load
```


## Visualization Apps

The bundled [PGLOG dashboard](https://demo.pigsty.io/ui/d/pglog-overview) analyzes PostgreSQL CSV logs.
The [ISD project](https://github.com/Vonng/isd) visualizes NOAA weather data. Earlier examples are available in [Vonng/pigsty-app](https://github.com/Vonng/pigsty-app).
