# Grafana Dashboards

This directory contains Grafana dashboard definitions for Pigsty monitoring system.

## Overview

Pigsty provides **68 built-in dashboards** organized by module:

| Directory       | Count | Description                                                             |
|-----------------|-------|-------------------------------------------------------------------------|
| [pgsql](pgsql/) | 29    | PostgreSQL cluster, instance, database, and query monitoring            |
| [infra](infra/) | 12    | Infrastructure components (VictoriaMetrics, Grafana, Nginx, etcd, Vault) |
| [node](node/)   | 10    | Host-level metrics (CPU, memory, disk, network, HAProxy, VIP)           |
| [kafka](kafka/) | 4     | Kafka cluster, instance, topic, and consumer monitoring                 |
| [redis](redis/) | 3     | Redis cluster and instance monitoring                                   |
| [app](app/)     | 2     | PostgreSQL log overview and session analysis                            |
| [minio](minio/) | 2     | MinIO S3-compatible storage monitoring                                  |
| [mysql](mysql/) | 5     | MySQL fleet, cluster, instance, replication, and alert monitoring       |
| -               | 1     | [pigsty.json](pigsty.json) - Main home dashboard                        |


## Dashboard Catalog

### Home

- **[pigsty.json](pigsty.json)** - Pigsty home dashboard with global overview

### PGSQL Dashboards

Core PostgreSQL monitoring dashboards:

| Dashboard           | Description                                     |
|---------------------|-------------------------------------------------|
| `pgsql-overview`    | Global PostgreSQL overview across all clusters  |
| `pgsql-cluster`     | Single cluster view with all instances          |
| `pgsql-instance`    | Single PostgreSQL instance detailed metrics     |
| `pgsql-database`    | Single database metrics                         |
| `pgsql-databases`   | One database across cluster members              |
| `pgsql-table`       | Single table detailed metrics                   |
| `pgsql-tables`      | Multiple tables comparison                      |
| `pgsql-query`       | Query performance analysis (pg_stat_statements) |
| `pgsql-session`     | Active sessions and connections                 |
| `pgsql-activity`    | Database activity and workload                  |
| `pgsql-xacts`       | Transaction statistics                          |
| `pgsql-replication` | Streaming replication metrics                   |
| `pgsql-persist`     | Storage and persistence metrics                 |
| `pgsql-proxy`       | HAProxy routing for PostgreSQL services         |
| `pgsql-pgbouncer`   | PgBouncer detailed metrics                      |
| `pgsql-patroni`     | Patroni HA cluster status                       |
| `pgsql-service`     | Service-level metrics                           |
| `pgsql-pitr`        | Point-in-time recovery (pgBackRest)             |
| `pgsql-alert`       | PostgreSQL alerting dashboard                   |
| `pgsql-exporter`    | pg_exporter status                              |
| `pgsql-shard`       | Sharding/Citus cluster view                     |
| `pgrds-cluster`     | AWS RDS/Aurora cluster monitoring               |
| `pgrds-instance`    | AWS RDS/Aurora instance monitoring              |

PGCAT (Catalog Analysis) dashboards:

| Dashboard        | Description                   |
|------------------|-------------------------------|
| `pgcat-instance` | Catalog analysis for instance |
| `pgcat-database` | Catalog analysis for database |
| `pgcat-schema`   | Schema object analysis        |
| `pgcat-table`    | Table catalog details         |
| `pgcat-query`    | Query plan analysis           |
| `pgcat-locks`    | Lock analysis                 |

### Node Dashboards

| Dashboard       | Description                  |
|-----------------|------------------------------|
| `node-overview` | Global node overview         |
| `node-cluster`  | Node cluster view            |
| `node-instance` | Single node detailed metrics |
| `node-disk`     | Disk I/O and storage         |
| `node-haproxy`  | HAProxy load balancer        |
| `node-vip`      | VIP (Keepalived/vip-manager) |
| `node-vector`   | Vector log collector         |
| `node-alert`    | Node alerting dashboard      |
| `node-juice`    | JuiceFS client metrics       |
| `claude-code`   | Claude Code session metrics  |

### Infra Dashboards

| Dashboard               | Description             |
|-------------------------|-------------------------|
| `infra-overview`        | Infrastructure overview |
| `vmetrics-instance`     | VictoriaMetrics TSDB    |
| `vlogs-instance`        | VictoriaLogs            |
| `vtraces-instance`      | VictoriaTraces          |
| `vmalert-instance`      | VMAlert rules engine    |
| `alertmanager-instance` | Alertmanager            |
| `grafana-instance`      | Grafana self-monitoring |
| `nginx-instance`        | Nginx web server        |
| `etcd-overview`         | etcd cluster status     |
| `vault-overview`        | OpenBao cluster status  |
| `logs-instance`         | Log analysis (legacy)   |
| `inventory-cmdb`        | CMDB inventory view     |

### Redis Dashboards

| Dashboard        | Description           |
|------------------|-----------------------|
| `redis-overview` | Global Redis overview |
| `redis-cluster`  | Redis cluster view    |
| `redis-instance` | Single Redis instance |

### Kafka Dashboards

| Dashboard         | Description                                      |
|-------------------|--------------------------------------------------|
| `kafka-overview`  | Single KRaft cluster health and workload         |
| `kafka-instance`  | Broker/controller JVM, request path, and host     |
| `kafka-topic`     | Topic and partition topology, ISR, and offsets    |
| `kafka-consumer`  | Consumer group membership, progress, and lag      |

### MinIO Dashboards

| Dashboard        | Description            |
|------------------|------------------------|
| `minio-overview` | MinIO overview         |
| `minio-instance` | MinIO instance metrics |

### MySQL Dashboards

| Dashboard           | Description                            |
|---------------------|----------------------------------------|
| `mysql-overview`    | MySQL fleet health and workload        |
| `mysql-cluster`     | MySQL cluster topology and capacity    |
| `mysql-instance`    | Detailed single-instance MySQL metrics |
| `mysql-replication` | MySQL Group Replication health         |
| `mysql-alert`       | MySQL alert correlation and triage     |

### Application Dashboards

| Dashboard        | Description                      |
|------------------|----------------------------------|
| `pglog-overview` | PostgreSQL log analysis overview |
| `pglog-session`  | PostgreSQL log session analysis  |


## Utilities

The [`grafana.py`](grafana.py) script provides utilities to manage Grafana dashboards.

### Environment Variables

```bash
# Grafana connection settings
export GRAFANA_ENDPOINT='http://i.pigsty/ui'  # Grafana URL
export GRAFANA_USERNAME='admin'                # Username
export GRAFANA_PASSWORD='pigsty'               # Password

# Optional Pigsty release override for init, load, or render
# export PIGSTY_VERSION=v4.7.0
```

### Commands

```bash
# Initialize baseline dashboards
./grafana.py init

# Dump all dashboards to current directory
./grafana.py dump .

# Load dashboards from current directory
./grafana.py load .

# Prepare a standalone JSON for Grafana's Import screen
./grafana.py render pigsty.json > /tmp/pigsty-home.json

# Remove dashboards and folders from Grafana
./grafana.py clean .
```

### Makefile Shortcuts

From the Pigsty root directory:

```bash
make di   # dashboard init  - Initialize dashboards
make dd   # dashboard dump  - Export dashboards to files
make dc   # dashboard clean - Remove dashboards from Grafana
```


## Data Sources

Dashboards use the following Grafana data sources:

| UID             | Name    | Type                             | Description                   |
|-----------------|---------|----------------------------------|-------------------------------|
| `ds-prometheus` | Metrics | VictoriaMetrics (Prometheus)     | Time-series metrics (default) |
| `ds-meta`       | Meta    | PostgreSQL                       | CMDB metadata queries         |
| `ds-vlogs`      | Logs    | VictoriaLogs                     | Log queries                   |
| `ds-vtraces`    | Traces  | VictoriaTraces (Jaeger)          | Distributed trace queries     |
| `ds-static`     | Static  | `marcusolsson-static-datasource` | Static UI / catalog data      |


## Customization

To customize dashboards:

1. Export existing dashboards with `./grafana.py dump .`.
2. Edit the JSON files as needed. For MySQL, edit [generate.py](mysql/generate.py) and regenerate the dashboards.
3. Run `../../bin/check-grafana.py` from this directory to check panel IDs, layout, thresholds, and internal links offline. The check covers both classic dashboards and v2 tabs. Verify query results and rendered panels in Grafana.
4. Reload dashboards with `./grafana.py load .`.

On an infra node, imports read the inventory release from `/infra/dashboards/.pigsty-version`.
From a checkout, `init` and `load` retain the release on the installed Home dashboard and use the
bundled release for a new installation. Set `PIGSTY_VERSION` to select a release explicitly.

The bundled Home and PITR dashboards target v4.7. For another archive, run
`PIGSTY_VERSION=v4.2.2 ./grafana.py render pigsty.json > /tmp/pigsty-home.json` before importing.
The same command accepts `pgsql/pgsql-pitr.json`. Rendering works offline and selects the modules
and restore guide available in that edition. In the Home JSON, `pigsty_docs_version` holds the
series and the `version` variable appends the patch and prerelease suffix for the panel title.

In raw VictoriaLogs panels, include `_time` and `_msg` when selecting fields
with LogsQL (`| fields _time,level,unit,_msg`). Grafana uses them for the
event timestamp and log message.

PostgreSQL panels read the server's `SELECT version()` result from the `ver_str`
label on `pg_meta_info`. The `Kernel` field shows the detected product name and
keeps unrecognized headers in full. Citus and DocumentDB report their host kernel.
See the [EL10 and Debian 13 version strings](https://pigsty.cc/docs/pgsql/kernel/#版本).

The `Kernel` override in the PGSQL Instances table (PGSQL Overview, panel 70)
defines the detection order, patterns, names and colors. Each pattern matches
the whole string because Grafana uses it for text replacement. Copy the mappings
to the other `Kernel` fields. For `Version` stats, omit `result.text` so Grafana
colors the complete version string. Run `bin/kernel-gfmap.py` from the Pigsty
root to check all dashboards, or `bin/kernel-gfmap.py --write` to synchronize
them. [PGSQL Overview JSON](pgsql/pgsql-overview.json)

Dashboard JSON files follow the standard Grafana dashboard format and can be edited using:
- Grafana UI (export after editing)
- Direct JSON editing
- Grafana dashboard provisioning


## References

- [Pigsty Monitoring Documentation](https://doc.pigsty.io/v4.7/docs/infra/monitor/)
- [Grafana Dashboard JSON Model](https://grafana.com/docs/grafana/latest/dashboards/json-model/)
- [VictoriaMetrics Documentation](https://docs.victoriametrics.com/)
