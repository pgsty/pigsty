# PG Exporter

This is an example of running `pg_exporter` inside Docker. Documentation: https://exp.pgsty.com/docs/

Which expose meta sample database on (10.10.10.10) on local port 9632. 

Change `.env` to select your PostgreSQL target. The default image has no
shell or HTTP client. `make up` and `make health` check the published
`/up` endpoint from the Docker host using Python 3 and curl. They fail if
the exporter cannot reach PostgreSQL. `make view` prints the metrics.

`PG_EXPORTER_PORT` selects the published host port. The container listener
`PG_EXPORTER_LISTEN_ADDRESS` must use the `:PORT` form (for example, `:9730`),
without an IP or hostname; its port is also used as the Compose target.
The same value is passed explicitly to the binary's `--web.listen-address`
flag so its exporter-toolkit listener follows the selected port.
`make view` resolves Compose configuration with Python 3, including shell or
`COMPOSE_ENV_FILES` overrides, and requests the actual published port and
`PG_EXPORTER_TELEMETRY_PATH` rather than interpreting `.env` as Make syntax.

```bash
cd ~/pigsty/app/pg_exporter ; docker compose up -d
```

```bash
make up         # pull up pg_exporter with docker compose
make run        # launch pg_exporter with docker
make view       # curl pg_exporter metrics
make log        # tail -f pg_exporter logs
make info       # introspect pg_exporter with jq
make stop       # stop pg_exporter container
make clean      # remove pg_exporter container
make pull       # pull latest pg_exporter image
make rmi        # remove pg_exporter image
make save       # save pg_exporter image to /tmp/docker/pg_exporter.tgz
make load       # load pg_exporter image from /tmp/docker/pg_exporter.tgz
```


## Usage

Replace bare metal pg_exporter with docker: 

```bash
systemctl stop pg_exporter # stop existing pg_exporter on bare metal
docker run --init --name pg_exporter -p 9632:9630 \
    -e PG_EXPORTER_URL='postgres://dbuser_dba:DBUser.DBA@10.10.10.10:5432/postgres?sslmode=disable' \
    -e PG_EXPORTER_AUTO_DISCOVERY='true' \
    pgsty/pg_exporter
```

```bash
curl http://127.0.0.1:9632/metrics  # default host port; container listens on 9630
make view   # or use the shortcut
```
