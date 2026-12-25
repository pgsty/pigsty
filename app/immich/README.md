# Immich

[Immich](https://github.com/immich-app/immich) is a high performance
self-hosted photo and video management application. This Pigsty template runs
Immich with Docker Compose while using a Pigsty-managed PostgreSQL database.

The template follows Immich v4 and uses VectorChord for smart search and face
search vectors.

## Architecture

This stack runs:

- `immich-server`: API, web UI, and background jobs on port `2283`.
- `immich-machine-learning`: CLIP and face-recognition model inference.
- `redis`: local Valkey queue/cache for background jobs.

This stack does not run Immich's upstream PostgreSQL container. PostgreSQL is
provided by Pigsty through `DB_URL`.

`REDIS_PORT` controls the private Valkey listener, both application environments,
and the Redis health check together. Shell and `--env-file` overrides are
resolved explicitly; no Redis port is published on the host.

## Usage

Use the Pigsty config template:

```bash
curl -fsSL https://repo.pigsty.io/get | bash
cd ~/pigsty
./bootstrap
./configure -c app/immich
vi pigsty.yml              # change passwords, domain, and storage paths
./deploy.yml               # install Pigsty and PostgreSQL
./docker.yml               # install Docker and Compose
./app.yml                  # install Immich
```

The default URL is:

```text
http://photo.pigsty
http://10.10.10.10:2283
```

## PostgreSQL

Immich connects to Pigsty PostgreSQL with:

```text
DB_URL=postgresql://dbuser_immich:DBUser.Immich@10.10.10.10:5432/immich
DB_VECTOR_EXTENSION=vectorchord
```

The direct `5432` connection is intentional. Avoid pointing Immich at a Pigsty
service backed by PgBouncer transaction pooling, because Immich migrations and
prepared statements are safer with direct PostgreSQL or session pooling.

The Pigsty template installs the required extension packages and creates these
database extensions before Immich starts:

```sql
CREATE EXTENSION vchord CASCADE;
CREATE EXTENSION earthdistance CASCADE;
CREATE EXTENSION pg_trgm WITH SCHEMA public;
```

`vchord` requires `vchord.so` in `shared_preload_libraries`, which is configured
through `pg_libs`.

The `pg_trgm` extension must be in `public`: Immich's migrations reference
`gin_trgm_ops` without a schema qualifier. When reusing an existing database
template with extensions in a separate schema (for example Supabase), inspect
and relocate that extension in the Immich database before starting the app.
Do not change other application databases or the cluster-wide search path.

## VectorChord Upgrades

After upgrading VectorChord packages, connect to the `immich` database and run:

```sql
ALTER EXTENSION vchord UPDATE;
REINDEX INDEX face_index;
REINDEX INDEX clip_index;
```

Reindexing can take a long time on large libraries. Do not interrupt it unless
you have verified that it is stuck.

## Upgrading from v3

On 2026-12-25 an isolated arm64 test upgraded v3.4.3 to v4.0.1 on the
same external PostgreSQL 19 database with pgvector 0.8.7 and VectorChord
1.5.0. The server and ML health checks passed with Valkey 9.1.5.
Login, a test upload, byte-for-byte retrieval of the original file and
thumbnail generation also passed after migration.

Read the [v4 migration guide](https://immich.app/blog/v4-migration) first.
Back up PostgreSQL and the media library together. Check that both the
available and installed versions of `vchord` are at least 0.4 and below 2,
and `vector` at least 0.7 and below 2. Keep the Pigsty-managed database.
The upstream database image replacement procedure only applies to its own
PostgreSQL container.

Set `IMMICH_VERSION=v4` for both images, update the Compose file, then run
`make pull` and `make up`. Verify the server, ML, uploads, search and mobile
clients. The server cache at `IMMICH_CACHE_LOCATION` (default
`/data/immich/cache`) can be rebuilt. Keep it separate from media and the
ML model cache. Restore the matching database and media backup for rollback.

For deployments staying on v3, use [v3.4.3](https://github.com/immich-app/immich/releases/tag/v3.4.3)
or a later v3 security patch. Refresh cached images and recreate both services.

## Media Storage

Immich stores uploaded media and generated assets in the host path configured by
`UPLOAD_LOCATION`, which defaults to:

```text
/data/immich/library
```

PostgreSQL stores metadata and file paths. The media files are not stored in
PostgreSQL and are not protected by pgBackRest.

Back up both layers:

- PostgreSQL: Pigsty pgBackRest.
- Media files: file-level backup of `/data/immich/library`.

For the most consistent combined backup, stop `immich-server` before backing up
both layers. If the service cannot be stopped, back up the database first and
the filesystem second.

## Images and China Networks

Images are pulled from GHCR and Docker Hub:

```bash
docker pull ghcr.io/immich-app/immich-server:v4
docker pull ghcr.io/immich-app/immich-machine-learning:v4
docker pull docker.io/valkey/valkey:9.1.5@sha256:9ab374a75bc29ec827307db7fb922365ce1e0af211366a886cbf4cc1aa74d93b
```

This template uses [Valkey 9.1.5](https://github.com/valkey-io/valkey/releases/tag/9.1.5)
for the December security fixes, ahead of the 9.1.3 digest in the v4.0.1 Compose file.
`make pull` and `make save` resolve the same pinned reference from Compose.

If image pulls are slow or blocked, configure the Docker daemon proxy; a shell
`proxy_env` alone does not configure Docker image pulls. Docker Hub mirrors do
not redirect GHCR pulls. Use `docker compose config --images` to check the
actual image set before pulling or saving it.

## Operations

Run these commands under `/opt/immich` after `./app.yml` installs the app:

```bash
make up       # start Immich
make logs     # follow logs
make info     # show container status
make pull     # pull images
make restart  # restart containers
make stop     # stop and retain containers
make start    # start the stopped containers
make down     # stop and remove containers
```

To pin a specific Immich release, set `IMMICH_VERSION` in `pigsty.yml`, for
example:

```yaml
IMMICH_VERSION: v4.0.1  # optional exact pin, default v4
```

Before major upgrades, check the official Immich release notes for PostgreSQL,
pgvector, and VectorChord compatibility changes.
