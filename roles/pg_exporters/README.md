# Role: pg_exporters

> Setup Remote PostgreSQL Monitoring via Local Exporters

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)                   |
|-------------------|---------------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql/monitor/#monitor-rds |
| **Related Roles** | `pg_monitor`, `infra`                                   |


## Overview

The `pg_exporters` role enables monitoring of **remote PostgreSQL instances** that are not managed by Pigsty. It deploys `pg_exporter` on **infra nodes** to collect metrics from external PostgreSQL databases.

This is useful for:

- Monitoring RDS instances (AWS, Azure, GCP, Aliyun, etc.)
- Monitoring PostgreSQL clusters outside Pigsty's management
- Centralized monitoring without agent deployment on target hosts

**Note**: Only PostgreSQL metrics are collected. Node, pgBouncer, Patroni, and HAProxy metrics are not available for remote instances.

Unlike local `pg_monitor` (which is trimmed to managed PostgreSQL 15–19+), the
remote `pg_exporters` collector template retains **PostgreSQL 10–19+** collector
branches for legacy and external RDS databases, including `pg_sub_19`,
`pg_recovery_state`, `pg_wal_19`, `pg_lock_stat`, `pg_vacuum_score`,
`pg_xact_age`, and the current state-value updates. Its units are written to
`/etc/systemd/system`.

The v1.8.0 template reports `pg_lag` as `NaN` when it cannot verify streaming,
including when the monitoring role cannot see the receiver status. External
targets use the `pgrds` job and are outside the managed `PostgresReceiverDown`
alert. On PostgreSQL 13 and later this template keeps `primary_conninfo` as
a label. Use a passfile for replication credentials on the monitored server.

If the target restricts system functions, check the monitoring role's EXECUTE
privilege on `pg_catalog.pg_stat_get_wal_receiver()` before upgrading. Without
it, the standby's base query fails and `pg_up` drops to zero. See the
[compatibility workaround](https://exp.pgsty.com/collectors/#replica-lag).

After upgrading `pg-exporter` on the infra nodes, run `pgsql-monitor.yml`
with `-t pg_exporters` to render the per-instance YAML and restart the units.
Merge collector changes separately if you supply your own `pg_exporter_config`.


## Playbooks

| Playbook / Wrapper  | Description                                  |
|---------------------|----------------------------------------------|
| `pgsql-monitor.yml` | Setup remote PostgreSQL monitoring           |
| `bin/pgmon-add`     | CLI wrapper for `pgsql-monitor.yml`          |
| `bin/pgmon-rm`      | Remove monitor targets from infra nodes      |


## File Structure

```text
roles/pg_exporters/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Entry point: iterate over pg_exporters
│   ├── pg_exporter.yml       # Setup individual exporter
│   ├── register_grafana.yml  # Iterate over Grafana datasources
│   └── register_grafana_db.yml # Register one Grafana datasource
└── templates/
    ├── pg_exporter.yml       # Collector configuration
    ├── pg_exporter.env       # Environment variables
    └── pg_exporter.svc       # Systemd service template
```


## Tags

```text
exporter (from pgsql-monitor.yml)
├── pg_exporters                   # Deploy remote pg_exporter units & Victoria targets
└── pg_register / register         # Register to monitoring
    ├── add_metrics                # Register to Victoria Metrics (/infra/targets/pgrds/)
    └── add_ds                     # Register to Grafana datasources
```

### Usage Examples

```bash
# Deploy remote exporters AND register metrics + Grafana datasources
./pgsql-monitor.yml

# Deploy exporter units & Victoria targets only (skips add_ds)
./pgsql-monitor.yml -t pg_exporters

# Register Victoria targets & Grafana datasources only
./pgsql-monitor.yml -t pg_register

# Setup specific cluster only
./pgsql-monitor.yml -e clsname=pg-foo
```


## Key Variables

### pg_exporters Definition

Each entry in `pg_exporters` maps a local port to a remote instance:

```yaml
pg_exporters:
  <local_port>:
    pg_cluster: <cluster_name>     # Required: cluster name
    pg_seq: <sequence_number>      # Required: instance sequence
    pg_host: <remote_ip>           # Required: remote PostgreSQL IP
    pg_port: 5432                  # Optional: PostgreSQL port
    pg_monitor_username: dbuser_monitor  # Optional: monitor user
    pg_monitor_password: DBUser.Monitor  # Optional: monitor password
    pg_exporter_url: ''            # Optional: override connection URL
    pg_exporter_config: pg_exporter.yml  # Optional: collector config
    pg_databases: []               # Optional: databases for Grafana DS
```

### Exporter Parameters

| Variable                       | Default                        | Description                                  |
|--------------------------------|--------------------------------|----------------------------------------------|
| `clsname`                      | `''`                           | Filter by `pg_cluster` name (empty = all)    |
| `pg_exporter_config`           | `pg_exporter.yml`              | Collector configuration                      |
| `pg_exporter_cache_ttls`       | `1,10,60,300`                  | Cache TTL stages                             |
| `pg_exporter_url`              | `''`                           | Default DSN override                         |
| `pg_exporter_params`           | `sslmode=disable`              | Connection parameters                        |
| `pg_exporter_auto_discovery`   | `true`                         | Auto-discover databases                      |
| `pg_exporter_include_database` | `''`                           | Databases to include                         |
| `pg_exporter_exclude_database` | `template0,template1,postgres` | Databases to exclude                         |
| `pg_exporter_connect_timeout`  | `200`                          | Connection timeout (ms)                      |
| `pg_exporter_options`          | `''`                           | Extra CLI flags (host/group/CLI scope)       |

*(Per-instance keys under `pg_exporters[<port>]` override `pg_exporter_config`, `pg_exporter_url`, `pg_exporter_params`, `pg_exporter_cache_ttls`, `pg_exporter_auto_discovery`, `pg_exporter_include_database`, `pg_exporter_exclude_database`, and credentials.)*

Remote exporters run as the existing `prometheus` service account on infra nodes.
The `infra` role creates this account and the shared `infra` group; this role does
not create or use a local PostgreSQL `postgres` account. The remote database
credentials are supplied through `pg_monitor_username`, `pg_monitor_password`,
or `pg_exporter_url`.

| Path                                   | Owner                   | Mode   |
|----------------------------------------|-------------------------|--------|
| `/etc/pg_exporter/`                    | `prometheus:infra`      | `0755` |
| `/etc/pg_exporter/<unit>.yml`          | `prometheus:infra`      | `0644` |
| `/etc/default/<unit>` (has credential) | `prometheus:prometheus` | `0600` |

`/etc/pg_exporter/` is owned by this role only; the local `pg_monitor` exporter
uses `/etc/pg_exporter.yml` instead.

### Connection URL

The connection URL is auto-generated:

```text
postgres://<pg_monitor_username>:<pg_monitor_password>@<pg_host>:<pg_port>/postgres?<pg_exporter_params>
```

Override with `pg_exporter_url` if needed:

```yaml
pg_exporters:
  20001:
    pg_cluster: pg-rds
    pg_seq: 1
    pg_host: rds.example.com
    pg_exporter_url: 'postgres://monitor:password@rds.example.com:5432/postgres?sslmode=require'
```


## Remote PostgreSQL Setup

Run the setup in the exporter's main database (usually `postgres`). This
example assumes `pg_stat_statements` is preloaded. If the extension already
exists, use its schema in the grant and search path below.

```sql
-- Create monitoring user
CREATE USER dbuser_monitor PASSWORD 'DBUser.Monitor';
COMMENT ON ROLE dbuser_monitor IS 'system monitor user';

-- Grant monitoring permissions
GRANT pg_monitor TO dbuser_monitor;

-- Make pg_stat_statements(false) visible to the collector
CREATE SCHEMA IF NOT EXISTS monitor;
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements" WITH SCHEMA "monitor";
GRANT USAGE ON SCHEMA monitor TO dbuser_monitor;
ALTER ROLE dbuser_monitor SET search_path = monitor, public;
```

For a dedicated monitoring login, ask the database administrator to apply
the following setting if the provider allows it and
[`pg_settings` lists the option](../pg_monitor/README.md#query-statistics).
This keeps collector SQL out of the `pg_query` top 128. Skip it for shared
application accounts.

```sql
ALTER ROLE dbuser_monitor SET pg_stat_statements.track = 'none';
```

Reconnect the exporters for the change to take effect. See
[Query Statistics](../pg_monitor/README.md#query-statistics) for verification.

For PostgreSQL 10–13, the subscription collector also reads the subscription OID.
Before upgrading the exporter configuration, run this grant in its main connection
database (normally `postgres`), using the configured monitoring role:

```sql
GRANT SELECT (oid) ON pg_catalog.pg_subscription TO dbuser_monitor;
```

PostgreSQL 14+ provides this column privilege by default. Table and index bloat
metrics require the corresponding Pigsty views to be readable on the monitoring
role's search path.

### HBA Configuration

Ensure the remote PostgreSQL allows connections from infra nodes:

```text
# pg_hba.conf
host    all    dbuser_monitor    <infra_ip>/32    scram-sha-256
```


## Service Naming

Each exporter runs as a unique systemd service:

```text
/etc/systemd/system/pg_exporter_<cluster>-<seq>.service
```

Example:

- `pg_exporter_pg-foo-1.service` (port 20001)
- `pg_exporter_pg-foo-2.service` (port 20002)


## Limitations

Remote monitoring has limitations compared to local monitoring:

| Feature            | Local | Remote |
|--------------------|-------|--------|
| PostgreSQL metrics | ✓     | ✓      |
| Node metrics       | ✓     | ✗      |
| pgBouncer metrics  | ✓     | ✗      |
| Patroni metrics    | ✓     | ✗      |
| HAProxy metrics    | ✓     | ✗      |
| Log collection     | ✓     | ✗      |


## See Also

- `pg_monitor`: Local PostgreSQL monitoring
- `infra`: Infrastructure monitoring stack
- [Remote Monitoring](https://pigsty.io/docs/pgsql/monitor/#monitor-rds): Documentation
