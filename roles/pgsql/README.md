# Role: pgsql

> Deploy Production-Ready PostgreSQL HA Cluster with Patroni

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)                                    |
|-------------------|--------------------------------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql                                             |
| **Related Roles** | `pg_id`, `pg_remove`, `pg_monitor`, `pg_pitr`, `pg_exporters`, `haproxy` |


## Overview

The `pgsql` role is the **core role** for deploying PostgreSQL clusters in Pigsty. It provisions a complete, production-ready PostgreSQL HA cluster with:

- **Patroni** for HA orchestration with automatic failover
- **pgBackRest** for PITR backup and recovery
- **pgBouncer** for connection pooling
- **VIP Manager** for L2 VIP binding
- **HAProxy** for service exposure and load balancing
- **DNS** registration for service discovery


## Playbooks

| Playbook         | Description                                    |
|------------------|------------------------------------------------|
| `pgsql.yml`      | Initial cluster deployment (id + pgsql + monitor) |
| `pgsql-user.yml` | Manage business users only                     |
| `pgsql-db.yml`   | Manage databases only                          |
| `pgsql-rm.yml`   | Remove cluster (use `pg_remove`)               |

`pgsql.yml` skips inventory hosts without `pg_cluster`. Every selected
PostgreSQL host must still provide a valid cluster name, numeric `pg_seq`, and
one of the supported `pg_role` values; `pg_id` validates these inputs before
the deployment role runs.

> **Lifecycle warning:** The full `pgsql.yml` playbook and its `pg_bootstrap`
> path are for initial bootstrap, not in-place convergence of an initialized
> member. A full rerun restarts Patroni/PostgreSQL and reapplies managed
> configuration and bootstrap SQL. Use focused tags for maintenance. To fully
> rebuild an initialized member, remove it with `pgsql-rm.yml` first.


## File Structure

```text
roles/pgsql/
├── defaults/
│   └── main.yml              # Default variables (lowest priority)
├── handlers/
│   └── main.yml              # Event handlers (reload/restart)
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Entry point: orchestrates all subtasks
│   ├── dbsu.yml              # [pg_dbsu] Create postgres OS user
│   ├── install.yml           # [pg_install] Install packages & extensions
│   ├── config.yml            # [pg_config] Generate patroni/postgres config
│   ├── cert.yml              # [pg_cert] Issue SSL certificates
│   ├── patroni.yml           # [pg_launch] Bootstrap Patroni cluster
│   ├── user.yml              # [pg_user] Provision business users
│   ├── database.yml          # [pg_db] Provision business databases
│   ├── pgbackrest.yml        # [pgbackrest] Setup backup
│   ├── crontab.yml           # [pg_crontab] Configure postgres crontab
│   ├── pgbouncer.yml         # [pgbouncer] Deploy connection pooler
│   ├── vip.yml               # [pg_vip] Configure L2 VIP
│   ├── dns.yml               # [pg_dns] Register DNS names
│   ├── service_local.yml     # [pg_service] Local HAProxy config
│   └── service_remote.yml    # [pg_service] Remote HAProxy config
├── templates/
│   ├── patroni.svc           # Patroni systemd service
│   ├── oltp.yml / olap.yml / crit.yml / tiny.yml  # Patroni config templates
│   ├── pg_hba.conf           # PostgreSQL HBA template
│   ├── pg-init               # Cluster initialization script
│   ├── pg-init-roles.sql     # Default roles SQL
│   ├── pg-init-template.sql  # Template database SQL
│   ├── pg-user.sql           # User creation template
│   ├── pg-db.sql             # Database creation template
│   ├── pgbackrest.conf       # pgBackRest configuration
│   ├── pgbouncer.ini         # pgBouncer configuration
│   ├── pgbouncer.svc         # pgBouncer systemd service
│   ├── pgbouncer.hba         # pgBouncer HBA template
│   ├── vip-manager.yml       # VIP Manager configuration
│   ├── vip-manager.svc       # VIP Manager systemd service
│   ├── service.cfg           # HAProxy service template
│   └── ...
└── vars/
    └── main.yml              # Internal variables (do not override)
```


## Tags

### Tag Hierarchy

```text
pgsql (full role)
│
├── pg_install                 # Software installation
│   └── pg_dbsu                # Create postgres superuser
│       ├── pg_dbsu_create     # Create postgres OS user
│       ├── pg_dbsu_sudo       # Configure sudo permissions
│       └── pg_ssh             # Exchange SSH keys among cluster
│   ├── pg_pkg                 # Install postgres packages
│   │   ├── pg_pre             # Pre-install tasks
│   │   ├── pg_ext             # Install extensions
│   │   └── pg_post            # Post-install tasks
│   ├── pg_link                # Link pg version to /usr/pgsql
│   ├── pg_path                # Add pg bin to PATH
│   ├── pg_dir                 # Create data directories
│   ├── pg_bin                 # Sync /pg/bin scripts
│   ├── pg_alias               # Write shell aliases
│   └── pg_dummy               # Create dummy placeholder file
│
├── pg_bootstrap               # Cluster bootstrap
│   ├── pg_config              # Generate configuration files
│   │   ├── pg_conf            # Generate patroni config
│   │   └── pg_key             # Generate server secret key (pg-getkey)
│   ├── pg_cert                # Issue SSL certificates
│   │   ├── pg_cert_private    # Check private key
│   │   ├── pg_cert_issue      # Sign certificates
│   │   └── pg_cert_copy       # Copy certs to node
│   └── pg_launch              # Launch Patroni cluster
│       ├── pg_watchdog        # Setup watchdog permission
│       ├── pg_primary         # Bootstrap primary
│       ├── pg_init            # Initialize cluster
│       ├── pg_pass            # Write .pgpass file
│       ├── pg_replica         # Bootstrap replicas
│       ├── pg_hba             # Generate HBA rules
│       ├── patroni_reload     # Reload patroni config
│       └── pg_patroni         # Patroni mode control
│
├── pg_provision               # Business object provisioning
│   ├── pg_user                # Create business users
│   │   ├── pg_user_config     # Render user SQL
│   │   └── pg_user_create     # Execute user creation
│   └── pg_db                  # Create business databases
│       ├── pg_db_drop         # Drop database if needed
│       ├── pg_db_config       # Render database SQL
│       ├── pg_db_create       # Execute database creation
│       └── pg_db_baseline     # Apply baseline schema
│
├── pg_backup                  # Backup initialization
│   └── pgbackrest             # pgBackRest setup
│       ├── pgbackrest_config  # Generate config
│       ├── pgbackrest_init    # Initialize stanza
│       └── pgbackrest_backup  # Initial full backup
│
├── pg_crontab                 # Configure postgres crontab
│
└── pg_access                  # Access layer setup
    ├── pgbouncer              # Connection pooling
    │   ├── pgbouncer_dir      # Create directories
    │   ├── pgbouncer_config   # Generate config
    │   ├── pgbouncer_hba      # Generate HBA
    │   ├── pgbouncer_user     # Generate userlist
    │   ├── pgbouncer_launch   # Start service
    │   └── pgbouncer_reload   # Reload config
    ├── pg_vip                 # L2 VIP binding
    │   ├── pg_vip_config      # Generate VIP config
    │   └── pg_vip_launch      # Start VIP manager
    ├── pg_dns                 # DNS registration
    │   ├── pg_dns_ins         # Register instance
    │   └── pg_dns_cls         # Register cluster
    └── pg_service             # HAProxy services
        ├── pg_service_config  # Generate HAProxy config
        └── pg_service_reload  # Reload HAProxy
```

### Usage Examples

```bash
# Initial deployment only; do not rerun on initialized members
./pgsql.yml -l pg-test

# Install packages only
./pgsql.yml -l pg-test -t pg_install

# Bootstrap a new cluster only
./pgsql.yml -l pg-test -t pg_bootstrap

# Provision users and databases
./pgsql.yml -l pg-test -t pg_provision

# Refresh pgbouncer config
./pgsql.yml -l pg-test -t pgbouncer_config,pgbouncer_reload

# Refresh HBA rules
./pgsql.yml -l pg-test -t pg_hba,pgbouncer_hba -e pg_reload=true

# Refresh services only
./pgsql.yml -l pg-test -t pg_service
```


## Key Variables

### Identity (Required)

| Variable     | Level        | Description                                             |
|--------------|--------------|---------------------------------------------------------|
| `pg_cluster` | **CLUSTER**  | Cluster name (required)                                 |
| `pg_role`    | **INSTANCE** | `primary`, `replica`, `standby`, `offline`, or `delayed` |
| `pg_seq`     | **INSTANCE** | Instance sequence number                                |
| `pg_mode`    | **CLUSTER**  | PostgreSQL distribution mode; default `pgsql`           |

Supported `pg_mode` values are `pgsql`, `citus`, `mssql`, `mysql`, `ivory`,
`pgtde`, `polar`, `gpsql`, `agens`, `oriole`, and `pgedge`.

The cluster member list derived by `pg_id` is also the scope for database-OS
user SSH-key exchange. During configuration, the role creates the per-cluster
etcd user only on the primary and only when the canonical `etcd` inventory
group exists and is non-empty.

### Installation

| Variable        | Default                     | Description               |
|-----------------|-----------------------------|---------------------------|
| `pg_version`    | `18`                        | PostgreSQL major version  |
| `pg_packages`   | `[pgsql-main pgsql-common]` | Packages to install       |
| `pg_extensions` | `[]`                        | Extensions to install     |
| `pg_dbsu`       | `postgres`                  | Database superuser name   |
| `pg_dbsu_uid`   | `26`                        | UID/GID for postgres user |
| `pg_dbsu_sudo`  | `limit`                     | Sudo privilege level      |

### Bootstrap

| Variable                 | Default    | Description                                   |
|--------------------------|------------|-----------------------------------------------|
| `pg_data`                | `/pg/data` | Data directory                                |
| `pg_port`                | `5432`     | Listen port                                   |
| `pg_conf`                | `oltp.yml` | Config template                               |
| `pg_max_conn`            | `auto`     | Max connections                               |
| `pg_shared_buffer_ratio` | `0.25`     | Shared buffers ratio                          |
| `pg_rto`                 | `norm`     | RTO mode: fast,norm,safe,wide                 |
| `pg_rto_plan`            | `{...}`    | RTO presets for Patroni HA & HAProxy HC       |
| `pg_ssl_groups`          | `auto`     | TLS key exchange groups (PG 18+)              |
| `patroni_enabled`        | `true`     | Enable Patroni                                |
| `patroni_port`           | `8008`     | Patroni API port                              |

**`pg_ssl_groups`** sets `bootstrap.dcs.postgresql.parameters.ssl_groups` for new PostgreSQL 18+ clusters (must be defined at global or cluster `vars` level, case-sensitive, and not combined with explicit `pg_parameters.ssl_groups` / `ssl_ecdh_curve`):

| Value | Behavior |
|-------|----------|
| `auto` | Best-effort hybrid post-quantum key exchange across the full cluster. Uses `'?X25519MLKEM768/?X25519:prime256v1:secp384r1'` when all members support it (falling back silently to classical curves if the provider changes), converges to `'prime256v1:secp384r1'` when any member rejects `X25519` (e.g. FIPS hosts), or omits the key on PG <= 17 / older non-FIPS OpenSSL. Consistent cluster-wide `pg_parameters.ssl_groups` / `ssl_ecdh_curve` values are also propagated to initial `bootstrap.dcs` so first boot succeeds. |
| `pqtls` | Requires server-side `X25519MLKEM768` support (`'X25519MLKEM768/?X25519:prime256v1:secp384r1'`, without leading `?`) while still allowing classical clients to connect. Fails if `X25519MLKEM768` is unavailable. |
| `nist` | Selects NIST curves `'prime256v1:secp384r1'` (curve selection only; does not enable OS FIPS mode). |
| `default` / `''` | Lowercase `default` omits `ssl_groups` so PostgreSQL uses its built-in default (new clusters only). |
| `<raw>` | Passed verbatim with case preserved (including OpenSSL 3.5 `'DEFAULT'`). To require hybrid key exchange on every connection without classical fallback, combine a hybrid-only string (e.g. `'X25519MLKEM768'`) with `ssl_min_protocol_version: 'TLSv1.3'` and `hostssl`-only HBA rules. |

Existing clusters read `ssl_groups` from Patroni DCS rather than `bootstrap.dcs` (and joining replicas verify inherited DCS groups via `patronictl show-config` before starting Patroni). Update live clusters via `patronictl -c /etc/patroni/patroni.yml edit-config <cluster> --pg "ssl_groups=..."` (add `--group <n>` for Citus), inspect PostgreSQL reload logs on each member, and verify new handshakes separately on direct PostgreSQL ports (`5432`/`5436`/`5438`), PgBouncer (`6432`, or `5433`/`5434` when `pg_default_service_dest=pgbouncer`), and replication links. On hosts where `X25519` is disabled (such as FIPS environments), roll back to a working group list (e.g. `'prime256v1:secp384r1'`) rather than `ssl_groups=null`.

**`pg_rto_plan`** - shared RTO presets for Patroni HA and HAProxy health check:

```yaml
pg_rto_plan:  # [ttl, loop, retry, start, margin, inter, fastinter, downinter, rise, fall]
  fast: [ 20  ,5  ,5  ,15 ,5  ,'1s' ,'500ms'  ,'1s' ,3 ,3 ]  # rto < 30s
  norm: [ 30  ,5  ,10 ,25 ,5  ,'2s' ,'1s'     ,'2s' ,3 ,3 ]  # rto < 45s
  safe: [ 60  ,10 ,20 ,45 ,10 ,'3s' ,'1500ms' ,'3s' ,3 ,3 ]  # rto < 90s
  wide: [ 120 ,20 ,30 ,95 ,15 ,'4s' ,'2s'     ,'4s' ,3 ,3 ]  # rto < 150s
```

| Index | Parameter               | Component | Description                          |
|-------|-------------------------|-----------|--------------------------------------|
| 0     | `ttl`                   | Patroni   | Leader lock TTL (seconds)            |
| 1     | `loop_wait`             | Patroni   | Main loop sleep interval (seconds)   |
| 2     | `retry_timeout`         | Patroni   | DCS/PostgreSQL retry timeout         |
| 3     | `primary_start_timeout` | Patroni   | Primary recovery wait time           |
| 4     | `safety_margin`         | Patroni   | Watchdog safety margin               |
| 5     | `inter`                 | HAProxy   | Health check interval                |
| 6     | `fastinter`             | HAProxy   | Fast check interval on state change  |
| 7     | `downinter`             | HAProxy   | Check interval when server is down   |
| 8     | `rise`                  | HAProxy   | Successful checks to mark UP         |
| 9     | `fall`                  | HAProxy   | Failed checks to mark DOWN           |

### Backup

| Variable             | Default | Description              |
|----------------------|---------|--------------------------|
| `pgbackrest_enabled` | `true`  | Enable pgBackRest        |
| `pgbackrest_method`  | `local` | Repo method: local/minio |
| `pgbackrest_repo`    | `{...}` | Repository configuration |

### Maintenance

| Variable     | Default | Description                              |
|--------------|---------|------------------------------------------|
| `pg_crontab` | `[]`    | Crontab entries for the database OS user |

### Access

| Variable             | Default        | Description      |
|----------------------|----------------|------------------|
| `pgbouncer_enabled`  | `true`         | Enable pgBouncer |
| `pgbouncer_port`     | `6432`         | pgBouncer port   |
| `pgbouncer_poolmode` | `transaction`  | Pooling mode     |
| `pg_vip_enabled`     | `false`        | Enable L2 VIP    |
| `pg_vip_address`     | `127.0.0.1/24` | VIP address      |
| `pg_vip_interface`   | `auto`         | VIP interface    |
| `pg_sans`            | `[]`           | Extra DNS names, IPv4 or IPv6 addresses for the PostgreSQL server certificate |

For `sslmode=verify-full`, add the hostnames or addresses clients use to reach the cluster. Set `pg_sans` in the cluster's `vars` so every member can serve the same identity after a switchover.

```yaml
pg-test:
  vars:
    pg_sans:
      - 'writer.example.net'  # DNS:writer.example.net
      - '203.0.113.10'        # IP:203.0.113.10
      - '2001:db8::10'        # IP:2001:db8::10
```

The role adds these entries to the built-in SANs and accepts explicit `DNS:` and `IP:` prefixes. A host-level list replaces that host's cluster-level list. To apply a change to an existing cluster, run `./pgsql.yml -l pg-test -t pg_cert,pg_reload` and verify a new TLS connection. [Parameter reference](https://pigsty.io/docs/pgsql/param/#pg_sans)

### Business Objects

| Variable       | Default | Description               |
|----------------|---------|---------------------------|
| `pg_users`     | `[]`    | Business user definitions |
| `pg_databases` | `[]`    | Database definitions      |
| `pg_services`  | `[]`    | Service definitions       |
| `pg_hba_rules` | `[]`    | Custom HBA rules          |

[Full PGSQL parameter reference](https://pigsty.io/docs/pgsql/param/)


## See Also

- `pg_id`: Get PostgreSQL identity information
- `pg_remove`: Remove PostgreSQL cluster
- `pg_monitor`: Setup monitoring exporters
- `pg_pitr`: Point-in-time recovery
- `pg_exporters`: Remote monitoring setup
