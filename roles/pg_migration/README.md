# Role: pg_migration

> Generate Migration Plan for PostgreSQL Logical Replication

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)  |
|-------------------|----------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql/migration |
| **Related Roles** | `pgsql`                                |


## Overview

The `pg_migration` role generates scripts and instructions for migrating between PostgreSQL clusters with **logical replication**. Plan a pause in application writes for the final synchronization and cutover.

This role does NOT perform the migration automatically. Instead, it generates:

- A detailed migration manual (`README.md`)
- Executable scripts for each migration step
- Pre-flight check scripts for validation

The actual migration is executed manually by operators following the generated plan.


## Playbooks

| Playbook              | Description             |
|-----------------------|-------------------------|
| `pgsql-migration.yml` | Generate migration plan |


## File Structure

```text
roles/pg_migration/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   └── main.yml              # Generate migration scripts
└── templates/
    ├── manual.md             # Migration manual template
    ├── activate              # Environment activation script
    ├── check-user            # User validation script
    ├── check-db              # Database validation script
    ├── check-hba             # HBA rules validation script
    ├── check-repl            # Replica identity validation
    ├── check-misc            # Miscellaneous checks
    ├── copy-schema           # Schema copy script
    ├── copy-seq              # Sequence sync script
    ├── copy-progress         # Replication progress monitor
    ├── copy-diff             # Table count diff checker
    ├── create-pub            # Create publication script
    ├── drop-pub              # Drop publication script
    ├── create-sub            # Create subscription script
    └── drop-sub              # Drop subscription script
```


## Tags

### Tag Hierarchy

```text
(untagged full run via pgsql-migration.yml)
├── check (always)             # Derive URLs and validate parameters
├── dir                        # Create <context_dir>/<src_cls>.<src_db>/ context
├── manual                     # Render README.md migration manual
└── script                     # Render all migration & check scripts
```


## Key Variables

### Required Parameters

| Variable  | Description                    |
|-----------|--------------------------------|
| `src_cls` | Source cluster name            |
| `src_db`  | Source database name           |
| `src_ip`  | Source cluster primary IP      |
| `dst_cls` | Destination cluster name       |
| `dst_db`  | Destination database name      |
| `dst_ip`  | Destination cluster primary IP |

### Optional Parameters

| Variable      | Default       | Description                    |
|---------------|---------------|--------------------------------|
| `context_dir` | `~/migration` | Migration context directory    |
| `src_pg`      | generated     | Source administrative URL      |
| `dst_pg`      | generated     | Destination administrative URL |
| `sub_conn`    | generated     | Subscription connection string |

### Credential Parameters

| Variable                  | Default      | Description                     |
|---------------------------|--------------|---------------------------------|
| `pg_replication_username` | `replicator` | User embedded in `sub_conn`     |
| `pg_admin_username`       | `dbuser_dba` | User embedded in generated URLs |

The role does not inject passwords. Authentication follows standard libpq
resolution (`.pgpass`, environment/service settings, or explicit connection strings).


## Generated Scripts

All artifacts are generated under `<context_dir>/<src_cls>.<src_db>/` (with `data/`, `log/`, and `sql/` subdirectories created by the `dir` task).

### Environment Setup

| Script     | Purpose                                                      |
|------------|--------------------------------------------------------------|
| `activate` | Export migration environment variables (`SRCPG`, `DSTPG`, …) |

### Pre-Flight Checks

| Script       | Purpose                                                                                 |
|--------------|-----------------------------------------------------------------------------------------|
| `check-user` | Inspect users on `SRCPG`, emit `pg_users` YAML snippet, and save `data/pg_users.json`   |
| `check-db`   | Inspect DB/extensions on `SRCPG`, emit `pg_databases` YAML, and save `data/pg_databases.json` |
| `check-hba`  | Query `pg_hba_file_rules` and `/pg/data/pg_hba.conf` on `SRCPG`                         |
| `check-repl` | Check table replica identities on `SRCPG` and generate `data/fix-replica-identity.sql`  |
| `check-misc` | Check non-replicated/special objects (materialized views, etc.) on `SRCPG`              |

### Data Migration

| Script          | Purpose                                                               |
|-----------------|-----------------------------------------------------------------------|
| `copy-schema`   | Dump schema (`pg_dump -Oscx`) from `SRCPG` and apply to `DSTPG`       |
| `copy-seq`      | Synchronize sequence values (with optional offset argument)           |
| `copy-progress` | Monitor logical replication sync states on `DSTPG`                    |
| `copy-diff`     | Compare row counts and review SQL errors separately                   |

### Logical Replication

| Script       | Purpose                                                                      |
|--------------|------------------------------------------------------------------------------|
| `create-pub` | Create publication on `SRCPG` (`FOR TABLE ...`, excluding system/ext schemas) |
| `drop-pub`   | Drop publication on `SRCPG`                                                  |
| `create-sub` | Create subscription on `DSTPG`                                               |
| `drop-sub`   | Disable and drop subscription on `DSTPG`                                     |


## Migration Workflow

### Overview

```text
┌─────────────────────────────────────────────────────────┐
│                    Migration Process                     │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  1. Pre-Flight Checks                                   │
│     └── check-user, check-db, check-hba, check-repl     │
│                                                         │
│  2. Schema Migration                                    │
│     └── copy-schema (pg_dump -s | psql)                 │
│                                                         │
│  3. Setup Logical Replication                           │
│     ├── create-pub (on source)                          │
│     └── create-sub (on destination)                     │
│                                                         │
│  4. Wait for Initial Sync                               │
│     └── copy-progress (monitor until 100%)              │
│                                                         │
│  5. Switchover                                          │
│     ├── Stop writes to source                           │
│     ├── copy-seq (sync sequences)                       │
│     ├── copy-diff (verify data)                         │
│     └── Switch application connections                  │
│                                                         │
│  6. Cleanup                                             │
│     ├── drop-sub (on destination)                       │
│     └── drop-pub (on source)                            │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### Detailed Steps

1. **Generate Plan**: Run `pgsql-migration.yml` with task definition
2. **Pre-Flight**: Execute `check-*` scripts on `SRCPG` and provision required users/DB/HBA on `DSTPG`
3. **Schema Copy**: Transfer schema without ownership/ACLs (`copy-schema`)
4. **Publication**: Create explicit table publication on source (`create-pub`)
5. **Subscription**: Create subscription on destination to replicate data (`create-sub`)
6. **Initial Sync**: Wait for logical replication tables to reach `r` (ready) state (`copy-progress`)
7. Stop source writes and wait for replication to catch up. Compare row counts and investigate any SQL errors from `copy-diff`.
8. Review the generated sequence plan, reconcile sequence state, and verify the first application write on the destination before redirecting traffic.
9. **Cleanup**: Remove subscription and publication (`drop-sub`, `drop-pub`)


## Limitations

- Requires PostgreSQL 10+ for logical replication
- Tables must have primary keys or replica identity
- Large objects (LOBs) are not replicated
- DDL changes during migration require manual handling
- Verify sequences independently at cutover. `copy-diff` calls `currval()` in fresh sessions, so both queries can fail and yield identical empty output.
- `copy-seq` skips null `pg_sequences.last_value` entries and uses two-argument `setval()`. Check `last_value`, `is_called`, and the increment for each sequence, including descending and restarted sequences. A positive offset can still cause duplicate keys. Rehearse the first write on an isolated copy.


## See Also

- `pgsql`: Deploy PostgreSQL cluster
- [Migration Guide](https://pigsty.io/docs/pgsql/migration): Detailed migration documentation
- [Logical Replication](https://www.postgresql.org/docs/current/logical-replication.html): PostgreSQL documentation
