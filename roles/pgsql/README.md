# Role: pgsql

> Deploy Production-Ready PostgreSQL HA Cluster with Patroni

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)                                    |
|-------------------|--------------------------------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql                                             |
| **Related Roles** | `pg_id`, `pg_remove`, `pg_monitor`, `pg_pitr`, `pg_tde`, `pg_exporters`, `haproxy` |


## Overview

The `pgsql` role is the **core role** for deploying PostgreSQL clusters in Pigsty. It provisions a complete, production-ready PostgreSQL HA cluster with:

- **Patroni** for HA orchestration with automatic failover
- **pgBackRest** for PITR backup and recovery
- **pgBouncer** for connection pooling
- **VIP Manager** for L2 VIP binding
- **HAProxy** for service exposure and load balancing
- **DNS** registration for service discovery


## Playbooks

| Playbook         | Description                                                  |
|------------------|--------------------------------------------------------------|
| `deploy.yml`     | Full deployment (infra + node + etcd + minio + pgsql)        |
| `pgsql.yml`      | Initial cluster deployment (id + pgsql + monitor)            |
| `slim.yml`       | Slim deployment without monitoring (id + pgsql)              |
| `pgsql-user.yml` | Manage business users (`tasks/user.yml`)                     |
| `pgsql-db.yml`   | Manage business databases (`tasks/database.yml`)             |
| `pgsql-tde.yml`  | Provision OpenBao keys and set encrypted table defaults      |
| `pgsql-rm.yml`   | Remove cluster (uses `pg_remove`)                            |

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
│   ├── etcd.yml              # [pg_etcd] Provision etcd RBAC user/role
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
│   ├── postgresql.auto.conf  # PostgreSQL instance parameters template
│   ├── pg-init               # Cluster initialization script
│   ├── pg-getkey             # Server secret key provider script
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
├── test/
│   ├── tde-archive.yml       # Check Patroni archive and restore commands
│   ├── tde-basebackup.sh     # Test WAL selection for replica clones offline
│   └── tde-readiness.sql     # Verify key access and encrypted table reads
└── vars/
    └── main.yml              # Internal variables (do not override)
```


## Tags

### Tag Hierarchy

```text
pgsql (full role)
│
├── pg_install                 # Software installation
│   ├── pg_dbsu                # Create postgres superuser
│   │   ├── pg_dbsu_create     # Create postgres OS user
│   │   ├── pg_dbsu_sudo       # Configure sudo permissions
│   │   └── pg_ssh             # Exchange SSH keys among cluster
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
│   │   │   └── pg_etcd        # Create etcd user & role on primary
│   │   └── pg_key             # Generate server secret key (pg-getkey)
│   ├── pg_cert                # Issue SSL certificates
│   │   ├── pg_cert_private    # Check private key
│   │   ├── pg_cert_issue      # Sign certificates
│   │   └── pg_cert_copy       # Copy certs to node
│   └── pg_launch              # Launch Patroni cluster
│       ├── pg_watchdog        # Setup watchdog permission
│       ├── pg_primary         # Bootstrap primary
│       │   └── pg_restart     # Restart via Patroni after bootstrap (also usable alone)
│       ├── pg_init            # Initialize cluster
│       │   └── pg_init_exec   # Execute pg-init script
│       ├── pg_pass            # Write .pgpass file
│       ├── pg_replica         # Bootstrap replicas
│       ├── pg_file            # Copy pg_files (e.g. license/key) into PGDATA
│       ├── pg_hba             # Generate HBA rules
│       ├── pg_param           # Write pg_parameters to postgresql.auto.conf
│       ├── pg_reload          # Reload PostgreSQL configuration (when pg_reload=true)
│       ├── patroni_reload     # Reload patroni config (when pg_reload=true)
│       └── pg_patroni         # Patroni mode control
│
├── pg_provision               # Business object provisioning
│   ├── pg_user                # Create business users
│   │   ├── pg_user_validate   # Validate user definitions
│   │   ├── pg_user_drop       # Drop absent users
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
│       ├── pgbackrest_dir     # Create /etc/pgbackrest
│       ├── pgbackrest_config  # Generate config
│       ├── pgbackrest_init    # Initialize stanza
│       └── pgbackrest_backup  # Initial full backup
│
├── pg_crontab                 # Configure postgres crontab
│
├── pg_access                  # Access layer setup
│   ├── pgbouncer              # Connection pooling
│   │   ├── pgbouncer_dir      # Create directories
│   │   ├── pgbouncer_config   # Generate config
│   │   ├── pgbouncer_hba      # Generate HBA
│   │   ├── pgbouncer_user     # Generate userlist
│   │   ├── pgbouncer_launch   # Start service
│   │   │   └── pgbouncer_restart  # Restart service (part of every launch)
│   │   └── pgbouncer_reload   # Reload config
│   ├── pg_vip                 # L2 VIP binding
│   │   ├── pg_vip_config      # Generate VIP config
│   │   └── pg_vip_launch      # Start VIP manager
│   ├── pg_dns                 # DNS registration
│   │   ├── pg_dns_ins         # Register instance
│   │   └── pg_dns_cls         # Register cluster
│   └── pg_service             # HAProxy services
│       ├── pg_service_config  # Generate HAProxy config
│       └── pg_service_reload  # Reload HAProxy
│
└── pg_done                    # Print connection details or a pgBackRest warning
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
./pgsql.yml -l pg-test -t pg_hba,pg_reload,pgbouncer_hba,pgbouncer_reload

# Refresh services only
./pgsql.yml -l pg-test -t pg_service

# Exchange dbsu SSH keys across the whole cluster (manual after adding replicas)
./pgsql.yml -l pg-test -t pg_ssh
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
`pgtde`, `polar`, `gpsql`, `agens`, `oriole`, `pgedge`, and `mimus`.

The cluster member list derived by `pg_id` also scopes database-OS user SSH-key
exchange: each host in the current play authorizes the ECDSA keys of same-cluster
members in the play that enable `pg_dbsu_ssh_exchange`, and writes only its own
`authorized_keys`. Hosts outside `-l` are not touched, so run
`./pgsql.yml -l <cls> -t pg_ssh` after adding replicas. During configuration, the role creates the per-cluster
(or per-shard `pg_shard` in `citus` mode) etcd user only on the primary and only when the canonical `etcd` inventory
group exists and is non-empty.

### Installation

| Variable               | Default                     | Description                                          |
|------------------------|-----------------------------|------------------------------------------------------|
| `pg_version`           | `18`                        | PostgreSQL major version (`15..19`, `15..18` on EL8) |
| `pg_packages`          | `[pgsql-main pgsql-common]` | Packages to install                                  |
| `pg_extensions`        | `[]`                        | Extensions to install                                |
| `pg_dbsu`              | `postgres`                  | Database superuser name                              |
| `pg_dbsu_uid`          | `26`                        | UID/GID for postgres (`26` -> `543` on Debian/Ubuntu) |
| `pg_dbsu_sudo`         | `limit`                     | Sudo privilege level                                 |
| `pg_dbsu_ssh_exchange` | `true`                      | Exchange dbsu SSH keys within the cluster            |

> The role defaults to `pg_version: 18`. The `conf/fork/*` templates select PG 19 for IvorySQL 6 and Percona TDE, and PG 17 for PolarDB. OpenHalo and [Mimus](../../conf/fork/mimus.yml) require PG 19 on a platform with the corresponding kernel package.

### Bootstrap

| Variable                 | Default                            | Description                                   |
|--------------------------|------------------------------------|-----------------------------------------------|
| `pg_data`                | `/pg/data`                         | Data directory                                |
| `pg_listen`              | `0.0.0.0`                          | Comma-separated Postgres/PgBouncer listen addresses (`''`: PgBouncer Unix socket only, Postgres `127.0.0.1`) |
| `pg_port`                | `5432`                             | Listen port                                   |
| `pg_conf`                | `oltp.yml`                         | Config template                               |
| `pg_max_conn`            | `auto`                             | Max connections                               |
| `pg_shared_buffer_ratio` | `0.25`                             | Shared buffers ratio                          |
| `pg_libs`                | `pg_stat_statements, auto_explain` | `shared_preload_libraries`                    |
| `pg_parameters`          | `{}`                               | Instance overrides in `postgresql.auto.conf`  |
| `pg_secret_key`          | `''`                               | Key for `/pg/bin/pg-getkey` (`''`: `pgsodium_key`, else predictable `sha256(pg_cluster)`) |
| `pg_getkey_script`       | `''`                               | Template path for `/pg/bin/pg-getkey`         |
| `pg_rto`                 | `norm`                             | RTO mode: fast,norm,safe,wide                 |
| `pg_rto_plan`            | `{...}`                            | RTO presets for Patroni HA & HAProxy HC       |
| `pg_ssl_groups`          | `auto`                             | TLS key exchange groups (PG 18+)              |
| `patroni_enabled`        | `true`                             | Enable Patroni                                |
| `patroni_mode`           | `default`                          | Patroni mode (`default`/`pause`/`remove`)     |
| `patroni_port`           | `8008`                             | Patroni API port                              |

**`pg_ssl_groups`** sets `bootstrap.dcs.postgresql.parameters.ssl_groups` for new PostgreSQL 18+ clusters. Define it in global or cluster `vars`; it is ignored on PG <= 17 and `gpsql`:

| Value | Behavior |
|-------|----------|
| `auto` (default) | Prefer hybrid ML-KEM with `?X25519MLKEM768/?X25519:prime256v1:secp384r1` for `pgsql`/`citus` on EL 9.7+, EL 10.1+, Debian 13+ and Ubuntu 26.04+ (OpenSSL 3.5+). P-256 remains allowed. Omit the setting elsewhere or when `pg_parameters` sets `ssl_groups` or `ssl_ecdh_curve`. |
| `default` / `''` / `null` | Omit `ssl_groups` to use PostgreSQL's built-in default `X25519:prime256v1`. |
| `pqtls` | `'X25519MLKEM768/?X25519:prime256v1:secp384r1'`, requires OpenSSL 3.5+. |
| `nist` | `'prime256v1:secp384r1'`, e.g. for FIPS hosts that reject `X25519`. |
| `<raw>` | Any OpenSSL group list, passed verbatim (case-sensitive). |

`auto` is a static decision from each node's OS version, not a runtime probe. The value is written to DCS by the bootstrapping primary and inherited by every member, so use `default` (or a group list all members support) for clusters mixing new and old OS releases. On existing clusters, change it with `patronictl edit-config <cluster> --pg ssl_groups=...` (add `--group <n>` for Citus). Use the cluster-level `pg_ssl_groups` rather than `pg_parameters` when the value is needed for the first start (e.g. `nist` on FIPS hosts), as `pg_parameters` is applied after the primary is up.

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

After a HAProxy reload, restart, or membership change, a new write connection
can reach a replica before role checks settle. Verify write transactions on
fresh connections through the application endpoint. Check for read-only
errors (`25006`) as well as connection failures.

On new clusters, `pg_default_roles` sets `pg_stat_statements.track` to `none`
for the dedicated `dbuser_monitor` login. Keep this setting when overriding
the default roles. See [Query Statistics](../pg_monitor/README.md#query-statistics)
for existing clusters and verification.

### Backup

| Variable                 | Default | Description                           |
|--------------------------|---------|---------------------------------------|
| `pgbackrest_enabled`     | `true`  | Enable pgBackRest                     |
| `pgbackrest_method`      | `local` | Repo method (`local`/`minio`/custom)  |
| `pgbackrest_repo`        | `{...}` | Repository configuration              |
| `pgbackrest_init_backup` | `true`  | Take initial full backup on bootstrap |
| `pgbackrest_tde_wal`     | `false` | Use TDE tools for WAL archive and restore |

When `pgbackrest_init_backup` is enabled, the initial backup runs on the
inventory primary without `pg_upstream`.
If stanza creation fails, that host skips the initial backup. Either failure
allows deployment to continue, but `pg_done` reports `[WARN]` with the failed
step outside check mode. Fix the cause and retry only these tasks.

```bash
./pgsql.yml -i pigsty.yml -l pg-meta -t pgbackrest_init,pgbackrest_backup,pg_done
```

A successful initial backup writes `/etc/pgbackrest/initial.done` to prevent
repeat runs. `[DONE]` only summarizes the current run. Verify the repository
with `pig pb info` on the primary even if no warning appeared.
After a major upgrade, the old marker can suppress the first backup of the
new cluster. Take a full backup explicitly, check the database system
identifier, and test a restore in isolation. Preserve the old backup chain
for rollback. When moving to a new repository, retain timeline history and
the WAL needed for the intended recovery target.

On Percona TDE and Mimus, `pgbackrest_tde_wal: true` decrypts WAL before
archiving and re-encrypts it on restore. Protect the repository separately.
This setting does not enable `pg_tde.wal_encrypt`.

The built-in Patroni templates set `restore_command` at bootstrap when pgBackRest is enabled, `pgbackrest_method` selects a non-`local` repository, and the inventory primary has no `pg_upstream`. Replicas fetch missing WAL from the cluster's stanza, which must be readable by every member.

On Mimus and Percona TDE, enabling `pgbackrest_tde_wal` also selects the TDE commands in Patroni's bootstrap configuration. The outer helper receives the WAL file name and path. Doubled percent signs pass the inner placeholders through to the helper.

For an existing cluster using **ordinary WAL**, set the command in Patroni's dynamic configuration. On a member of `pg-test`, run the following as the database OS user, then check `SHOW restore_command` on a replica. For Citus, pass the shard scope and `--group <n>` to `edit-config` and use the group's `pg_cluster` as the stanza.

```bash
patronictl -c /etc/patroni/patroni.yml edit-config pg-test \
  --set 'postgresql.recovery_conf.restore_command=/usr/bin/pgbackrest --stanza=pg-test archive-get "%f" "%p"'
```

For an existing **TDE WAL** cluster that uses the helpers and a shared repository, update both commands in the dynamic configuration. The example uses the default binary path and stanza `pg-test`. Check the current settings for custom commands first.

```bash
patronictl -c /etc/patroni/patroni.yml edit-config pg-test \
  --set 'postgresql.parameters.archive_command=/usr/pgsql/bin/pg_tde_archive_decrypt %f %p "pgbackrest --stanza=pg-test archive-push %%p"' \
  --set 'postgresql.recovery_conf.restore_command=/usr/pgsql/bin/pg_tde_restore_encrypt %f %p "pgbackrest --stanza=pg-test archive-get %%f %%p"'
```

Check `SHOW archive_command` on the primary and `SHOW restore_command` on each replica. Recheck after promotion and recovery. Confirm that a test standby can replay WAL from the archive with streaming disabled. A healthy streaming connection can conceal a broken archive command.

For Mimus with encrypted WAL and `pg_tde` installed in `public`, check key access on each promotion candidate and on a restored instance. A plain `SELECT 1` can succeed while encrypted data is unreadable. Run [the read-only probe](test/tde-readiness.sql) as a database administrator with a nonempty encrypted table in each physical database. Supply the physical PostgreSQL schema and table names. The probe reads a row without returning its contents and exits with an error on a failed check.

```bash
psql -X -d mimus -v probe_schema=dbo -v probe_table=heartbeat -f roles/pgsql/test/tde-readiness.sql
```

Use this as a manual preflight and repeat a representative read through the application endpoint. The role leaves Patroni elections and health checks unchanged.

### Maintenance

| Variable     | Default | Description                              |
|--------------|---------|------------------------------------------|
| `pg_crontab` | `[]`    | Crontab entries for the database OS user |

### Access

| Variable                  | Default        | Description                                                                   |
|---------------------------|----------------|-------------------------------------------------------------------------------|
| `pgbouncer_enabled`       | `true`         | Enable pgBouncer                                                              |
| `pgbouncer_port`          | `6432`         | pgBouncer port                                                                |
| `pgbouncer_poolmode`      | `transaction`  | Pooling mode                                                                  |
| `pg_service_provider`     | `''`           | `''` = local HAProxy on members, or a dedicated HAProxy group name            |
| `pg_default_service_dest` | `pgbouncer`    | Default service target (`postgres` or `pgbouncer`)                            |
| `pg_dns_suffix`           | `''`           | DNS suffix for the cluster record                                             |
| `pg_dns_target`           | `auto`         | Cluster DNS target (`auto`/`primary`/`vip`/`none`/IP)                         |
| `pg_vip_enabled`          | `false`        | Enable L2 VIP                                                                 |
| `pg_vip_address`          | `127.0.0.1/24` | VIP address                                                                   |
| `pg_vip_interface`        | `auto`         | VIP interface                                                                 |
| `pg_sans`                 | `[]`           | Extra DNS names, IPv4 or IPv6 addresses for the PostgreSQL server certificate |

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

| Variable        | Default | Description                  |
|-----------------|---------|------------------------------|
| `pg_users`      | `[]`    | Business user definitions    |
| `pg_databases`  | `[]`    | Database definitions         |
| `pg_services`   | `[]`    | Service definitions          |
| `pg_hba_rules`  | `[]`    | Custom PostgreSQL HBA rules  |
| `pgb_hba_rules` | `[]`    | Custom pgBouncer HBA rules   |

[Full PGSQL parameter reference](https://pigsty.io/docs/pgsql/param/)


## See Also

- `pg_id`: Get PostgreSQL identity information
- `pg_remove`: Remove PostgreSQL cluster
- `pg_monitor`: Setup monitoring exporters
- `pg_pitr`: Point-in-time recovery
- [`pg_tde`](../pg_tde/): OpenBao keys and table encryption on a single node
- `pg_exporters`: Remote monitoring setup
