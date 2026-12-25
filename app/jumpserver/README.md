# JumpServer

[JumpServer](https://www.jumpserver.com/) is an open-source PAM / bastion host.
This Pigsty app runs the JumpServer community stack with Docker Compose and uses
Pigsty-managed PostgreSQL as the durable backend database.

Full documentation: https://pigsty.io/docs/app/jumpserver

This template follows the [v5.3.0 CE installer](https://github.com/jumpserver/installer/tree/f3e36700349e99d0a9a353d24b0f2caa423b5811).
Core runs Django, Celery and Beat. KoKo includes Chen and Kael. The browser workbench
is at `/luna/chen/` and the Chen API uses `/koko/chen/`. Set a single release
tag in `JUMPSERVER_VERSION` for all three images. Compose passes the same
tag as `CURRENT_VERSION` to the application.

The selected application images are `linux/amd64`; ARM64 is not validated. Allow at least 4 CPUs, 8 GB RAM, and 100 GB disk. JumpServer is GPLv3; this Pigsty template is Apache-2.0.

## Quick Start

```bash
./configure -c app/jumpserver
vi pigsty.yml                 # change passwords, secrets, IPs, and domains
./deploy.yml                  # install Pigsty and PostgreSQL
./docker.yml                  # install Docker
./app.yml                     # install JumpServer
```

The one-shot `init` service runs database migrations, then uses a separate
Django process to initialize a missing terminal host key and validate it. It
never replaces an existing key. Core starts only after initialization succeeds;
KoKo then waits for Core to become healthy. This avoids
Core caching empty settings on a fresh database and KoKo failing with
`Parse Terminal private key failed`. Check readiness with:

```bash
cd /opt/jumpserver
make health
```

`jms_init` exiting with code 0 is expected; the other four containers should
be healthy. An initialization failure blocks Core instead of silently starting
a partially configured stack.

`make health` checks HTTP and Celery worker heartbeats. Check that a
scheduled job runs once at the expected time to verify Beat separately.

`make restart` stops the stack and brings it up through the same initialization
gate. Do not use an unrestricted `docker compose restart`: that command restarts
the one-shot initializer and Core in parallel without waiting for initialization
to succeed. Redis also follows `REDIS_PORT`; its readiness check requires an
authenticated `PONG`, not just a zero `redis-cli` exit code.

## Access

Default endpoints:

```text
http://jump.pigsty
http://10.10.10.10:8080
ssh -p 2222 admin@10.10.10.10
```

Default login:

```text
admin / ChangeMe
```

Change the password after the first login.

JumpServer checks trusted domains during login. Make sure `DOMAINS` contains the
hostnames or IPs used by browsers:

```ini
DOMAINS=10.10.10.10:8080,10.10.10.10,jump.pigsty
```

Use the normal login URL:

```text
http://10.10.10.10:8080/core/auth/login/?admin=1
```

Do not validate with an old `csrf_failure=1` URL; that page can show a
configuration warning from the failed request context.

## Configuration

`app.yml` copies this directory to `/opt/jumpserver` and renders
`/opt/jumpserver/.env` from `apps.jumpserver.conf`.

Key settings:

```ini
IMAGE_PULL_PREFIX=registry.cn-beijing.aliyuncs.com/jumpservice
JUMPSERVER_VERSION=v5.3.0-ce
REDIS_VERSION=7.4.12-bookworm
JUMPSERVER_DATA=/data/jumpserver
DOMAINS=10.10.10.10:8080,10.10.10.10,jump.pigsty
WS_ALLOWED_ORIGINS=http://10.10.10.10:8080,http://10.10.10.10,http://jump.pigsty,https://jump.pigsty

DB_HOST=10.10.10.10
DB_PORT=5432
DB_USER=jumpserver
DB_PASSWORD=DBUser.JumpServer
DB_NAME=jumpserver

DOCKER_SUBNET=192.168.250.0/24
REDIS_IP=192.168.250.2
CORE_IP=192.168.250.4
REDIS_HOST=192.168.250.2
CORE_HOST=http://192.168.250.4:8080

HTTP_PORT=8080
SSH_PORT=2222
KOKO_WEB_PROXY_PORT=5005
KOKO_PRIVILEGED=true
WEB_PROXY_ALLOWED_HOSTS=localhost,127.0.0.1
ANSIBLE_DOCKER_ENABLED=false
CORE_WORKER=2
CELERY_WORKER_COUNT=2
```

Do not set `DB_HOST=127.0.0.1`; inside a container that means the container
itself. Use the host intranet IP or a Pigsty L2 VIP.

The app uses a fixed Docker bridge subnet and static container IPs to avoid
Docker DNS races during JumpServer component startup. PostgreSQL HBA must allow
the app bridge subnet, by default `192.168.250.0/24`.
If you change `DOCKER_SUBNET`, update all component `*_IP` values, including
`INIT_IP` (the one-shot initializer uses `192.168.250.9` by default).

List each browser origin in `WS_ALLOWED_ORIGINS`, including the scheme
and port. Keep it in sync with `DOMAINS`. Use comma-separated values
without paths or wildcards.

`HTTP_PORT` maps to Web port `80`. `KOKO_WEB_PROXY_PORT` defaults to `5005`
on the host and maps to port `5001` in KoKo.

`WEB_PROXY_ALLOWED_HOSTS` allows Website asset target hosts. Add the hostnames or IPs of those assets while retaining `localhost,127.0.0.1` for KoKo's session-control API. Set the JumpServer Endpoint's Web proxy port to match `KOKO_WEB_PROXY_PORT`.

## Operations

Run under `/opt/jumpserver`:

```bash
make up        # start containers
make down      # stop and remove containers
make restart   # restart containers
make status    # show container status
make log       # follow logs
make health    # check HTTP/DB/Redis health and Celery worker heartbeats
make migrate   # ordered stop / init / start, same as restart (brief outage)
make exec      # enter the core container
```

Leave Job Center disabled. Its optional SSH executor requires a separate
network and trust configuration.

## PostgreSQL

JumpServer 5.x requires PostgreSQL 16 or newer. The app database does not require
extra PostgreSQL extensions. The [JumpServer inventory](../../conf/app/jumpserver.yml) selects PostgreSQL 19.
The external database path was tested with PostgreSQL 18.6 using a non-superuser application role.

Use direct PostgreSQL on `5432` by default. PgBouncer is acceptable only with
session pooling for the `jumpserver` user; do not use transaction pooling for
Django migrations or Celery Beat.

## Backup

Back up both layers:

- PostgreSQL: Pigsty pgBackRest / PITR for the `jumpserver` database.
- Application state: `/opt/jumpserver/.env` and `/data/jumpserver`.

`SECRET_KEY` and `BOOTSTRAP_TOKEN` must be generated once and preserved. Losing
the original `SECRET_KEY` can make encrypted account secrets unrecoverable.

Do not run a separate Celery scheduler against this database. If startup
detects a running `celery` service, check `docker compose ps` and stop it.
If the Compose file has already been replaced, verify the backup and the
project's containers before using `docker compose down --remove-orphans`.
See the [5.3 release notes](https://github.com/jumpserver/jumpserver/releases/tag/v5.3.0)
and [earlier deployment notes](https://github.com/pgsty/pigsty/blob/v4.7.0/app/jumpserver/README.md#upgrade-from-511-to-521).

## Validation scope

On 2026-12-25 an isolated amd64 test under emulation with PostgreSQL 19
applied 259 migrations on a fresh 5.3.0 CE database. Core, KoKo, Redis and
Web became healthy with `KOKO_PRIVILEGED=false`. The Celery check passed.
Web served the Core API, KoKo health, Kael, the Chen workbench and Chen
readiness and capabilities endpoints. Repeating initialization preserved
the terminal host key. Live terminal sessions and recordings were outside
this test.
