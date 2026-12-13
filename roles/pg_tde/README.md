# Role: pg_tde

> Provision OpenBao keys and enable transparent data encryption for one PostgreSQL login

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql)                          |
|-------------------|----------------------------------------------------------------|
| **Docs**          | [OpenBao and pg_tde on a single node](../../conf/fork/tde.md)   |
| **Related Roles** | [`pgsql`](../pgsql/), [`vault`](../vault/)                       |


## Overview

Use `pg_tde` with [fork/mimus](../../conf/fork/mimus.yml) or [fork/pgtde](../../conf/fork/pgtde.yml).
PostgreSQL and OpenBao must run on the same single node.

The role checks the primary and existing providers, provisions separate database and WAL keys,
and installs a read-only token outside PGDATA. It saves a Raft snapshot and checks pgBackRest
archiving before setting the login defaults.

Reconnect as `tde_user` in `tde_database` to create encrypted tables with `tde_heap`.
Existing tables keep their storage format. WAL encryption requires a separate configuration
change and restart. See the [deployment and recovery guide](../../conf/fork/tde.md).


## Playbooks

Run [pgsql-tde.yml](../../pgsql-tde.yml) after `deploy.yml` and `vault.yml`.
The admin node needs the original PKI and OpenBao initialization file.

```bash
./pgsql-tde.yml -i pigsty.yml -l pg-meta --check   # check inventory and database state
./pgsql-tde.yml -i pigsty.yml -l pg-meta           # provision keys and set login defaults
```

Run the full play each time. The role has no task tags.


## File Structure

```text
roles/pg_tde/
├── tasks/
│   ├── main.yml              # Check prerequisites, register keys, back up and set login defaults
│   └── vault.yml             # Provision KV v2 mount, keys, reader policy and token
└── vars/
    └── main.yml              # OpenBao paths, key names, psql command and reader policy
```
