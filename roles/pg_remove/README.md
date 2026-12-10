# Role: pg_remove

> Remove PostgreSQL Cluster/Instance from Nodes

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)              |
|-------------------|----------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql/admin/cluster/#remove-cluster |
| **Related Roles** | `pgsql`, `pg_id`, `node_id`                        |


## Overview

The `pg_remove` role is a **DANGEROUS** role that removes PostgreSQL clusters or instances from target nodes.
It performs the reverse operation of the `pgsql` role, cleaning up:

- Monitoring targets (Victoria Metrics, Grafana datasources, Vector logs)
- Exporters (pg_exporter, pgbouncer_exporter, pgbackrest_exporter)
- Access layer (HAProxy services, VIP, DNS records, pgBouncer)
- PostgreSQL OS-user crontab
- PostgreSQL instances (Patroni, Postgres)
- Backup data (pgBackRest stanza and cluster-local backup directory)
- Data directories
- PostgreSQL packages

**WARNING**: This role can cause **DATA LOSS**. Always ensure proper backups before execution.


## Playbooks

| Playbook / Wrapper | Description                            |
|--------------------|----------------------------------------|
| `pgsql-rm.yml`     | Remove PostgreSQL cluster/instance     |
| `bin/pgsql-rm`     | CLI wrapper for `pgsql-rm.yml`         |


## File Structure

```text
roles/pg_remove/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
└── tasks/
    ├── main.yml              # Entry point: orchestrates removal
    ├── victoria.yml          # [rm_metrics] Remove from Victoria Metrics
    ├── grafana.yml           # [rm_ds] Remove Grafana datasources
    ├── pg_exporter.yml       # [pg_exporter] Remove pg_exporter
    ├── pgbouncer_exporter.yml # [pgbouncer_exporter] Remove pgbouncer_exporter
    ├── pgbackrest_exporter.yml # [pgbackrest_exporter] Remove pgbackrest_exporter
    ├── dns.yml               # [rm_dns] Remove DNS records
    ├── vip.yml               # [vip] Remove VIP manager
    ├── pg_service.yml        # [pg_service] Remove HAProxy services
    ├── pgbouncer.yml         # [pgbouncer] Remove pgBouncer
    ├── postgres.yml          # [postgres] Stop and remove Patroni/Postgres
    ├── etcd.yml              # [pg_meta] Remove DCS metadata
    ├── pgbackrest.yml        # [pgbackrest] Remove stanza/local backup
    └── uninstall.yml         # [pg_pkg] Uninstall packages
```


## Tags

### Tag Hierarchy

```text
(untagged full run via pgsql-rm.yml)
│
├── pg-id (always)             # Validate removal identity
│
├── pg_safeguard (always)      # Safeguard check
│
├── pg_monitor                 # Remove monitoring components
│   ├── pg_deregister          # Deregister from infra [deregister]
│   │   ├── rm_metrics         # Remove from Victoria Metrics
│   │   └── rm_ds              # Remove Grafana datasources
│   ├── pg_exporter            # Remove pg_exporter
│   ├── pgbouncer_exporter     # Remove pgbouncer_exporter
│   └── pgbackrest_exporter    # Remove pgbackrest_exporter
│
├── pg_access                  # Remove access layer
│   ├── dns / rm_dns           # Remove DNS records [pg_deregister, deregister]
│   ├── vip                    # Remove VIP manager
│   ├── pg_service / haproxy   # Remove HAProxy services
│   └── pgbouncer              # Remove pgBouncer
│
├── pg_crontab                 # Remove postgres OS-user crontab
│
├── pg_bootstrap               # Remove PostgreSQL
│   └── postgres / patroni     # Stop Patroni and Postgres
│       ├── pg_replica         # Remove replicas first
│       ├── pg_primary         # Remove primary instance
│       └── pg_meta            # Remove DCS metadata
│
├── pg_backup                  # Remove backup (if pg_rm_backup=true)
│   └── pgbackrest             # Remove pgBackRest stanza
│
├── pg_data                    # Remove /pg/data & <pg_fs_main>/postgres (if pg_rm_data=true)
│
├── pg_pkg                     # Uninstall packages (if pg_rm_pkg=true)
│   └── pg_ext / pg_extension  # Uninstall extensions only
│
└── rm_logs                    # Remove Vector log sources [pg_monitor, pg_deregister, deregister]
```

### Usage Examples

```bash
# Remove monitoring only
./pgsql-rm.yml -l pg-test -t pg_monitor

# Remove access layer only
./pgsql-rm.yml -l pg-test -t pg_access

# Remove PostgreSQL without touching packages/data
./pgsql-rm.yml -l pg-test -t postgres

# Uninstall packages only
./pgsql-rm.yml -l pg-test -t pg_pkg -e pg_rm_pkg=true
```


## Key Variables

### Control Variables

| Variable       | Default | Description                                          |
|----------------|---------|------------------------------------------------------|
| `pg_safeguard` | `false` | Safeguard to prevent accidental removal              |
| `pg_rm_data`   | `true`  | Remove PostgreSQL data directories                   |
| `pg_rm_backup` | `true`  | Remove the stanza and cluster-local backup directory |
| `pg_rm_pkg`    | `true`  | Uninstall PostgreSQL packages                        |

### Identity (Required)

| Variable     | Level              | Description                                            |
|--------------|--------------------|--------------------------------------------------------|
| `pg_cluster` | CLUSTER / INSTANCE | Valid target cluster name                              |
| `pg_role`    | INSTANCE           | Supported instance role                                |
| `pg_seq`     | INSTANCE           | Numeric instance sequence                              |
| `pg_mode`    | CLUSTER            | Cluster mode (default `pgsql`)                         |
| `pg_shard`   | CLUSTER            | Required when `pg_mode: citus` (for etcd cleanup)      |
| `pg_group`   | CLUSTER / INSTANCE | Required when `pg_mode: citus` (for etcd cleanup)      |

`pgsql-rm.yml` skips inventory hosts without `pg_cluster`; selected hosts must
still pass the identity checks before any removal task runs. Because `pgsql-rm.yml`
does not invoke `pg_id`, Citus clusters must explicitly define `pg_shard` and `pg_group`.

### Paths (Reference)

| Variable       | Default          | Description                         |
|----------------|------------------|-------------------------------------|
| `pg_data`      | `/pg/data`       | PostgreSQL data directory           |
| `pg_fs_main`   | `/data/postgres` | Main filesystem path                |
| `pg_fs_backup` | `/data/backups`  | Local backup root (`pg_rm_backup`)  |
| `pg_namespace` | `/pg`            | etcd namespace                      |


## Safeguard Protection

The role includes a safeguard mechanism to prevent accidental cluster removal:

```yaml
# In pigsty.yml, set safeguard for critical clusters
pg-prod:
  vars:
    pg_safeguard: true  # Prevents accidental removal
```

To override safeguard:
```bash
./pgsql-rm.yml -l pg-prod -e pg_safeguard=false
```


## Removal Order

The removal process follows a specific order to ensure clean teardown:

1. **Monitoring** - Deregister Victoria targets and Grafana datasources, stop exporters
2. **Access Layer** - Remove DNS, VIP, HAProxy services, pgBouncer
3. **Crontab** - Remove PostgreSQL OS-user jobs
4. **Replicas** - Remove replica instances before primary
5. **Primary** - Remove primary instance
6. **Metadata** - Clean up DCS entries on the primary when the canonical
   `etcd` inventory group exists and is non-empty
7. **Backup** - Remove the stanza and cluster-local backup directory (optional)
8. **Data** - Remove `/pg/data` and `{{ pg_fs_main }}/postgres` (optional)
9. **Packages** - Uninstall software (optional)
10. **Vector Logs** - Remove Vector log source configs (`postgres`, `patroni`, `pgbackrest`)


## See Also

- `pgsql`: Deploy PostgreSQL cluster
- `pg_id`: Get PostgreSQL identity
- [Admin Guide](https://pigsty.io/docs/pgsql/admin): Cluster administration
