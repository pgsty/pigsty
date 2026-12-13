# Role: pg_pitr

> Point-In-Time Recovery for PostgreSQL Clusters

| **Module**        | [PGSQL](https://pigsty.io/docs/pgsql) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/pgsql/backup/restore/ |
| **Related Roles** | `pgsql`, `pg_id`, `node_id`           |


## Overview

The `pg_pitr` role performs **Point-In-Time Recovery** (PITR) for PostgreSQL clusters using pgBackRest. It allows you to:

- Restore a cluster to a specific point in time
- Restore to a specific transaction ID (XID)
- Restore to a specific Log Sequence Number (LSN)
- Restore to a named restore point
- Replay the continuous WAL available to PostgreSQL (default target)
- Restore from one cluster's backup to another cluster

**WARNING**: This is a **DANGEROUS** operation that will replace existing data. Always verify backups and test in non-production environments first.


## Playbooks

| Playbook         | Description           |
|------------------|-----------------------|
| `pgsql-pitr.yml` | Execute PITR recovery |


## File Structure

```text
roles/pg_pitr/
├── defaults/
│   └── main.yml              # Default variables and pg_pitr schema
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Check cluster scope, recovery plan and backup path
│   ├── print.yml             # [print] Display PITR plan
│   ├── pause.yml             # [pause] Pause Patroni HA
│   ├── stop.yml              # [stop] Stop services
│   ├── pitr.yml              # [pitr] Execute PITR restore
│   ├── etcd.yml              # [etcd] Clean up DCS metadata
│   ├── start.yml             # [start] Hand the verified primary to Patroni
│   └── replica.yml           # [replica] Join replicas in parallel and verify streaming
├── files/
│   ├── pg-recovery           # Verify archive recovery and finish at the target
│   ├── pg-pitr-backup        # Publish and consume one new-timeline incremental backup
│   └── pg-clone-replica      # Streaming fallback for replicas without a compatible backup chain
├── templates/
│   ├── command               # pgBackRest restore command
│   ├── pg-restore            # Restore wrapper script
│   └── pitr.conf             # PITR configuration file
└── test/
    └── shutdown-retry.sh     # Shutdown-target retry harness
```


## Tags

### Tag Hierarchy

```text
pg_pitr (full role)
│
├── print (always)             # Display PITR plan
│
├── down                       # Shutdown phase
│   ├── pause                  # Pause Patroni auto-failover
│   └── stop                   # Stop services
│       ├── stop_patroni       # Stop Patroni
│       │   ├── stop_replica   # Stop replica Patroni first
│       │   └── stop_primary   # Stop primary Patroni
│       └── stop_postgres      # Stop PostgreSQL
│
├── pitr                       # Restore the primary and prepare selected replicas
│   ├── config                 # Generate pgBackRest config
│   ├── backup                 # Backup existing data (optional)
│   ├── restore / pgbackrest   # Execute pgBackRest restore
│   ├── recovery               # Start recovery and wait
│   └── verify                 # Verify recovery success
│
└── up                         # Startup phase
    ├── etcd                   # Clean DCS metadata
    │   └── pg_meta            # Remove cluster metadata
    └── start                  # Start services
        ├── primary            # Start the primary
        ├── resume             # Resume Patroni HA
        └── replica            # Restore the verified standby backup in parallel
            └── clonefrom      # Disable clonefrom before launch
```

Select the whole cluster and supply the same `pg_pitr` settings for each stage.
`down` stops Patroni on every member and disables its automatic startup.
`pitr` lets pgBackRest select the source backup on the inventory primary.
With `pg_pitr.replica: delta`, replicas start checksum delta restores from
that exact label while the primary is restoring. The play records the
numeric source timeline before replay, including when the plan says
`latest`. At an explicit target replicas pause and
shut down. For the default target their restored files stay
offline. Standalone recovery accepts local socket connections only.

With `pg_pitr: {}`, PostgreSQL replays the WAL it can read in sequence.
After the consistency point, a missing segment or archive read error can end
recovery even when later segments exist. Specify an LSN or named restore
point when the recovery must reach a known position.

The driver checks PostgreSQL's target message and terminal state in a log
unique to the physical restore UUID and startup attempt. The operator link
`/pg/tmp/recovery.log` points to the current attempt. An unreachable target
fails recovery and blocks handoff to Patroni. Correct the target and rerun `pitr`.
The `up` stage requires a verified restore for the supplied plan and, for
Patroni handoff, its configured data directory and port.

### Usage Examples

```bash
# Use the plan in pitr.yml for all three stages.
./pgsql-pitr.yml -i pigsty.yml -l pg-meta -e @pitr.yml -t down
./pgsql-pitr.yml -i pigsty.yml -l pg-meta -e @pitr.yml -t pitr
# Inspect the target on the primary before handing it back to Patroni.
./pgsql-pitr.yml -i pigsty.yml -l pg-meta -e @pitr.yml -t up
```


## Key Variables

### pg_pitr Configuration Object

The `pg_pitr` variable defines the recovery target:

```yaml
pg_pitr:
  # Source cluster (stanza name), defaults to pg_cluster
  cluster: "pg-meta"

  # Choose one target. Omit the target for continuous WAL replay.
  time: "2025-01-01 10:00:00+00"  # UTC timestamp
  # xid: "100000"                  # Transaction ID
  # name: "restore_point_name"     # Named restore point
  # lsn: "0/3000000"               # Log Sequence Number
  # type: immediate                # First consistent point

  # Backup set to restore from
  set: latest                      # 'latest' or specific backup label

  # Target timeline
  timeline: latest                 # 'latest' or integer timeline ID

  # Exclude the target point?
  exclusive: false

  # Primary post-recovery action: pause, promote, shutdown
  action: pause

  # Prepare replicas early with delta, retain their data until up with
  # preserve (default), or request a streaming clone with basebackup
  replica: preserve
  # Set true only for a POSIX repository mounted at the same path on every node
  repo_shared: false

  # Preserve archive settings after recovery? (set false for exploratory PITR)
  archive: true

  # Database filtering
  db_include: []                   # Include only these databases
  db_exclude: []                   # Exclude these databases

  # PGDATA symlink mappings, for example pg_wal
  link_map: {}

  # Parallel restore processes (defaults to CPU count)
  process: 4

  # Custom repository configuration
  repo: {}

  # Backup existing data before restore?
  backup: false

  # Restore destination and recovered PostgreSQL port
  data: /pg/data
  port: 5432
```

### Recovery Target Types

| Type        | Description              | Example                  |
|-------------|--------------------------|--------------------------|
| `default`   | End of readable WAL      | `pg_pitr: {}`            |
| `time`      | Specific timestamp (UTC) | `2025-12-25 12:00:00+00` |
| `xid`       | Transaction ID           | `250000`                 |
| `name`      | Named restore point      | `before_migration`       |
| `lsn`       | Log Sequence Number      | `0/4001C80`              |
| `immediate` | First consistent point   | After base backup        |

### Post-Recovery Actions

| Action     | Description                          |
|------------|--------------------------------------|
| `pause`    | Keep cluster paused for verification |
| `promote`  | Promote to read-write immediately    |
| `shutdown` | Shutdown after recovery              |


## PITR Process

### Recovery Workflow

```text
1. Print PITR Plan           [print]
   └── Display recovery target and parameters

2. Shutdown Phase            [down]
   ├── Check <data>-backup on the inventory primary if backup is enabled
   ├── Pause Patroni         [pause]
   │   └── Disable auto-failover
   └── Stop Services         [stop]
       ├── Stop replicas first
       └── Stop primary

3. Execute PITR              [pitr]
   ├── Generate Config       [config]
   ├── Backup Existing       [backup] (optional)
   │   └── Move <data> to <data>-backup
   ├── Restore Data          [restore]
   │   └── Restore the chosen label in parallel on participating nodes
   ├── Start Recovery        [recovery]
   │   └── Start PostgreSQL in recovery mode
   └── Verify                [verify]
       └── Check pg_controldata

4. Startup Phase             [up]
   ├── Finish recovery at the target (resume a target pause or restart a target shutdown)
   ├── Clean old DCS metadata on the primary when the etcd group is populated
   ├── Start Patroni and verify leadership and read-write transactions
   ├── Take one incremental backup on the recovered primary for all replicas
   ├── Resume Patroni HA     [resume]
   └── Restore the exact label in standby mode in parallel and verify WAL replay
```

### Data Safety

The role can optionally backup existing data before restore:

```yaml
pg_pitr:
  backup: true  # Moves the restore destination to <data>-backup
```

With `backup: true`, the inventory primary checks that `<data>-backup` is
unused **before pausing Patroni or stopping services**. A separate `-t pitr`
or `-t backup` run checks again. The move happens during `pitr` and covers
only a self-contained primary data directory. Back up external WAL,
tablespaces and mounts separately.

If the path already exists, keep the previous copy. To save the current
directory too, check free space and rename the previous copy before retrying.
For an in-place retry, set `backup: false` in the plan. The `--delta` restore
can overwrite the current data directory and leaves `<data>-backup` intact.

Set replica policy per member and keep the target fields identical. Selecting `delta`
overwrites that replica's old files during `pitr`, even if the target later
proves unreachable. Select `preserve` on a member to keep its old PGDATA up
to handoff. Exploratory restores to an alternate path/port or with
`archive: false` also defer replica preparation.

`up` finishes recovery on the primary and checks Patroni leadership. It
then takes one incremental backup in the **destination** stanza, annotated
with the restore UUID. Each replica verifies the label, system identifier,
timeline and backup stop LSN, restores with `--delta --type=standby`, and
starts Patroni. The play waits for read-only recovery, a streaming receiver
on the new timeline and replay through the backup stop LSN. Retries reuse
the annotated backup and completed replica restores.

Object storage is accessed directly. For a node-local POSIX repository
replicas use pgBackRest SSH transport to the primary as the database OS
user. Set `repo_shared: true` for a shared mount. An unavailable configured
repository fails the operation. A disabled archive, a missing compatible
destination backup chain, or an explicit `replica: basebackup` uses a
streaming base backup from the recovered primary. A single-node recovery
does not need a replica backup.

For a cross-cluster restore, `pg_pitr.cluster` and `pg_pitr.repo` select
the source. Ongoing archiving uses the destination stanza and repository in
`/etc/pgbackrest/pgbackrest.conf`. If the old destination stanza belongs
to a different system identifier, configure a fresh destination repository
path and create its stanza. Verify archiving with `pgbackrest --stanza=TARGET
check` and take a full backup on the recovered primary.

If a streaming clone is interrupted and leaves an unrecognised partial
PGDATA, inspect the failed replica and provide an empty clone destination
before retrying `up`. Completed replicas reuse their existing data.


## Troubleshooting

### Common Issues

1. **Recovery target not found**: Ensure the target time/xid/lsn exists in WAL archives
2. **Stanza not found**: Verify pgBackRest stanza is initialized
3. **Permission denied**: Check postgres user permissions on backup repo
4. **Timeline mismatch**: Use `timeline: latest` or specify correct timeline

### Verification Commands

```bash
# Check backup info
pgbackrest --stanza=pg-meta info

# Inspect backup and archive metadata
pgbackrest --stanza=pg-meta info --output=json
```

pgBackRest does not provide a restore dry-run. Confirm that the target falls
within the available backup/WAL range, then test the restore on a non-production
cluster.


## See Also

- `pgsql`: Deploy PostgreSQL cluster
- [Backup Guide](https://pigsty.io/docs/pgsql/backup): Backup configuration
- [Restore Guide](https://pigsty.io/docs/pgsql/backup/restore): Detailed restore procedures
- [pgBackRest Docs](https://pgbackrest.org/user-guide.html): pgBackRest documentation
