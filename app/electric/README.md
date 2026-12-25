# electric

[Electric](https://electric-sql.com/), Sync Solved, sync postgres shape to frontend

This template follows Electric's untagged upstream image. On 2026-12-25 it
resolved to sync-service `1.8.1`. An isolated arm64 test with PostgreSQL 19
verified a shape snapshot and logical replication. Recreating the container
with the same volume preserved the shape handle and delivered a new insert
when the client continued from the snapshot offset. Pin `ELECTRIC_IMAGE` for
a controlled upgrade window.

> Electric is a Postgres sync engine. It solves the hard problems of sync for you, including[ partial replication](https://electric-sql.com/docs/guides/shapes), [fan-out](https://electric-sql.com/docs/api/http#caching), and [data delivery](https://electric-sql.com/docs/api/http).

Review `.env`, then launch the service:

```bash
cd ~/pigsty/app/electric
make up
make view
```

The HTTP API uses port `8002` by default.
The database user in `DATABASE_URL` needs replication privileges.

> The example defaults to `ELECTRIC_INSECURE=true`, which leaves shape requests
> unauthenticated. Keep it only for trusted development networks. For a real
> deployment, disable insecure mode and configure `ELECTRIC_SECRET` before
> exposing the service.

Shape metadata and logs are persisted in the `electric-data` volume at
`ELECTRIC_STORAGE_DIR` (default `/var/lib/electric`, an absolute container path).
The volume mount follows this setting when it is changed. PostgreSQL remains
the durable source and must be covered
by the normal backup plan. Losing the Electric volume does not lose database
data, but clients may receive `409` and need a full shape refetch.

The earlier 1.7.12 test also retained the shape handle after changing the
volume mount path on an unchanged PostgreSQL timeline. That version
[invalidates cached shapes](https://github.com/electric-sql/electric/blob/%40core%2Fsync-service%401.7.12/packages/sync-service/lib/electric/connection/manager.ex#L421-L465)
when the PostgreSQL identity or timeline changes.
Clients must handle `409` / [`must-refetch`](https://electric.ax/docs/sync/api/http#control-messages)
by discarding their local shape cache and syncing again. This does not imply
loss of the PostgreSQL source data; an ordinary database restart does not
necessarily change its timeline.

Prometheus is disabled by default. Do not set `ELECTRIC_PROMETHEUS_PORT` unless
the endpoint is periodically scraped: Electric warns that an enabled but
unscraped reporter can retain metrics until memory is exhausted.
