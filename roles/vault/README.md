# Role: vault

> Deploy VAULT Secret & Key Management Cluster (OpenBao)

| **Module**        | [VAULT](https://pigsty.io/docs/vault)              |
|-------------------|----------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/vault/                      |
| **Related Roles** | `vault_remove`, `pgsql` (pg_tde), `minio` (kes), `ca` |


## Overview

The `vault` role deploys an **OpenBao** cluster (MPL-2.0, Vault API compatible)
on the fixed group `vault`:

- Install `openbao` package
- Issue TLS certificates with Pigsty CA
- Generate a static auto-unseal key on the admin node
- Configure integrated Raft storage and launch OpenBao (`Type=notify`, listening on `0.0.0.0`)
- Initialize the cluster once, on the member with the smallest `vault_seq`
- Enable `secret/` (KV v2), `transit/`, and `approle/` for application use
- Configure file audit logging with logrotate, daily snapshots, and VictoriaMetrics registration

Consumer automation is separate: PGSQL `pg_mode: pgtde` clusters will use
`tde/<pg_cluster>`, and KES for MINIO will use `kes/<minio_cluster>`.
This role deploys and operates the Vault server itself.


## Playbooks

| Playbook / Wrapper | Description                               |
|--------------------|-------------------------------------------|
| `deploy.yml`       | Full deployment (optional `vault` play)   |
| `vault.yml`        | Deploy / update VAULT cluster             |
| `vault-rm.yml`     | Remove VAULT cluster or members           |
| `bin/vault-add`    | CLI wrapper to deploy / append VAULT      |
| `bin/vault-rm`     | CLI wrapper to shrink / remove VAULT      |

```bash
./vault.yml -l vault                                  # create or converge cluster
./vault.yml -l 10.10.10.14                            # append a new member
./vault.yml -l 'vault,!10.10.10.14' -t vault_config,vault_launch  # refresh existing members
./vault.yml -l vault -t vault_restart                 # finish an interrupted configuration rollout
bin/vault-add                                         # wrapper for create / converge
bin/vault-add 10.10.10.14                             # wrapper for append
```


## File Structure

```text
roles/vault/
├── defaults/main.yml         # Default variables
├── meta/main.yml             # Role metadata
├── tasks/
│   ├── main.yml              # Entry point
│   ├── data.yml              # Data directory checks shared with vault_remove
│   ├── config.yml            # [vault_config] certs, seal key, config
│   ├── init.yml              # [vault_init] one-time cluster init
│   ├── launch.yml            # [vault_launch] serialized restart and readiness
│   └── provision.yml         # [vault_provision] default engines & backup token
└── templates/
    ├── openbao.hcl           # OpenBao server config
    ├── openbao.svc           # Systemd service unit (Type=notify)
    ├── openbao.logrotate     # Audit log rotation
    ├── bao.sh                # CLI environment (/etc/profile.d)
    └── vault-backup          # Snapshot script (/usr/local/bin)
```


## Tags

```text
vault.yml tags
│
├── vault_assert               # Validate identity, derive topology (always)
├── vault_install              # Install openbao package
├── vault_dir                  # Create directories
├── vault_config               # Configure vault
│   ├── vault_cert             # TLS certificates
│   │   ├── vault_cert_issue   # Issue certificates on admin node
│   │   └── vault_cert_copy    # Copy certificates to node
│   ├── vault_seal             # Generate & copy static unseal key
│   └── vault_conf             # openbao.hcl, systemd, cli env, logrotate
├── vault_launch               # Start openbao (restart only on change, serialized)
├── vault_restart              # Explicit rolling restart, including unchanged members
├── vault_init                 # One-time init on the smallest seq member
├── vault_provision            # secret/, transit/, approle/, backup token
├── vault_backup               # vault-backup script & daily crontab
└── vault_register             # Register to monitoring [register, add_metrics]
```

In `deploy.yml`, the whole VAULT play is tagged `vault`.

Stopped members start in parallel. Running members restart one at a time only when
the current run changes their certificates, seal key, server config or systemd unit.
Before each rolling restart of an initialized member, all configured members must
respond as active or standby, with exactly one active. If a previous run stopped
after writing files, use `-t vault_restart` once the cluster is healthy.


## Variables

| Variable                | Level    | Default        | Description                                                |
|-------------------------|----------|----------------|------------------------------------------------------------|
| `vault_seq`             | INSTANCE | **required**   | Instance number; instance name `<vault_cluster>-<seq>`     |
| `vault_cluster`         | CLUSTER  | `vault`        | Cluster name (OpenBao `cluster_name`, cert/target prefix, `cls` label) |
| `vault_data`            | CLUSTER  | `/data/vault`  | Raft storage (`raft/`) and snapshots (`backup/`)           |
| `vault_port`            | GLOBAL   | `8200`         | API port; Raft cluster port is `vault_port + 1`            |
| `vault_domain`          | GLOBAL   | `vault.pigsty` | Service domain for cert SAN and all clients                |
| `vault_audit_retention` | CLUSTER  | `7`            | Rotated daily audit files to keep (`logrotate` `rotate N`) |

Removal protection is controlled by `vault_safeguard` (**true** by default) in the `vault_remove` role.


## Topology

Topology is derived from the member count of group `vault`; there is no profile parameter:

| Members | Fault Tolerance | Mode       | Entry                                               |
|---------|-----------------|------------|-----------------------------------------------------|
| 1       | 0               | Lab        | `vault.pigsty` -> the member                        |
| 2       | 0               | (warning)  | losing either member loses quorum                   |
| 3       | 1               | Production | `vault.pigsty` -> node VIP -> the member holding it |

For production, enable NODE L2 VIP on the `vault` group (existing NODE parameters):

```yaml
vault:
  hosts:
    10.10.10.11: { vault_seq: 1 }
    10.10.10.12: { vault_seq: 2 }
    10.10.10.13: { vault_seq: 3 }
  vars: { node_cluster: vault, vip_enabled: true, vip_vrid: 129, vip_address: 10.10.10.8 }
# all.vars
node_etc_hosts: [ '10.10.10.8 vault.pigsty' ]
```

OpenBao listens on `0.0.0.0:8200`, so whichever member holds the VIP answers on it, and
the VIP is included in every member's cert SAN. Raft and request forwarding stay on the
node IP (`:8201`). Standby reads are disabled (`disable_standby_reads = true`): a standby
forwards every request to the active member while preserving the client address for audit,
giving read-after-write consistency from any member.

Use the same `node_cluster` on all members so NODE derives identical VRRP credentials.
The VIP is owned by NODE (`keepalived`) and follows host/keepalived liveness rather than
OpenBao health: if OpenBao stays down or sealed on the VIP holder, `VaultVipDown` fires
and you hand the VIP over with `systemctl stop keepalived` on that host. When permanently
retiring a member, disable or remove its VAULT VRRP config (e.g. `systemctl disable --now keepalived`
on a dedicated node, or `bin/node-rm <ip>`), edit `pigsty.yml`, and run `./node.yml -l vault -t vip_refresh`
to update the surviving members' unicast peers (run `vip_refresh` after expanding a VIP-enabled
cluster as well). Configuration updates restart one member at a time and wait for it to rejoin
before continuing (brief VIP interruption only when the VIP holder itself restarts).

On vault nodes, `/etc/profile.d/bao.sh` sets `BAO_ADDR` and `BAO_CACERT` (preferring
world-readable `/etc/pki/ca.crt` so `bao status` works out of the box for both `dba`
and `root`).


## Key Material

Everything lives in `files/pki/vault/` on the admin node, alongside the CA (`files/pki/*` is git-ignored):

| File                  | Content                                                 |
|-----------------------|---------------------------------------------------------|
| `unseal.key`          | Static seal key (32 bytes); members auto-unseal with it |
| `init.json`           | Root token & 5/3 recovery keys from `bao operator init` |
| `backup.token`        | Snapshot-only token used by `vault-backup`              |
| `backup/*.snap`       | Initial snapshot, and the final one before full removal |
| `vault-<seq>.crt/key` | Server certificates                                     |

A snapshot and the matching `unseal.key` recover encrypted Raft storage (never pass
`-force` to `bao operator raft snapshot restore`: it skips the unseal key check). Keep
`init.json` as well for administrative access after restore, and recreate the service
config, TLS files, and writable `/var/log/openbao` directory before restoring (audit
device config is persisted inside the snapshot).


## Init Rule

`bao operator init` runs only when all three conditions hold, so expanding with `-l <ip>`
or rebuilding a member never bootstraps a second, empty cluster:

1. This member has the smallest `vault_seq` in group `vault`
2. Every member in group `vault` is reachable and reports *not initialized*
3. The admin node has no `init.json`, `backup.token` or `backup/vault-*.snap` under
   `files/pki/vault/`, and the bootstrap member has no pending init material

Init material lands on `/root/vault-init.json` (`0600`) first and is removed only after
being fetched and verified on the admin node (`files/pki/vault/init.json`, `0600`), so an
interrupted first run resumes cleanly without losing credentials. Once provisioned
(`backup.token` present), `init.json` may be moved offline without blocking day-2
`vault.yml` runs (`vault_provision` is skipped with a notice).
If the two copies of the init material differ, the play stops and retains both.
An existing `unseal.key` alone allows the first deployment to resume.

If every member unexpectedly reports an empty store, check the data mounts first.
For an intentional empty bootstrap, archive the old `init.json`, `backup.token` and
`backup/` outside `files/pki/vault/`. Keep the matching `unseal.key` for recovery.


## Backup

The default NODE packages include cron (cronie on EL) and logrotate. On minimal
images without NODE, install both and make sure the cron service is running.

Every member runs `/usr/local/bin/vault-backup` daily (staggered by `vault_seq`), pulling
a snapshot from the **active** member into `/data/vault/backup/` (retaining 7). Run
`sudo /usr/local/bin/vault-backup` for an ad-hoc snapshot. Copy snapshots off-cluster for disaster
recovery; the admin node only keeps the initial snapshot and the final pre-removal one.

With `init.json` available, `vault_provision` replaces a missing, empty or rejected
`backup.token`, or one with the wrong policies. Lookup errors stop the play.
`vault_backup` requires a nonempty token and tests a real snapshot when the script
or token changes. If the test fails, the next run retries it. To repair a token, run
`./vault.yml -l vault -t vault_provision,vault_backup` with `init.json` in place.

Each successful snapshot writes `vault_backup_last_success_timestamp_seconds` and
`vault_backup_size_bytes` (`0644`) to `/var/lib/node_exporter/textfile/vault.prom`.
`VaultBackupStale` fires if a member has no successful snapshot for 26h (or never).
Cron logs go to journald: `journalctl -t vault-backup`.


## Monitoring

Metrics are scraped from each member over HTTPS (`/v1/sys/metrics?format=prometheus`,
unauthenticated metrics access) and visualized in the `Vault Overview` dashboard.
Alert rules: `VaultDown`, `VaultSealed`, `VaultVipDown`, `VaultNoLeader`,
`VaultNoFailureTolerance`, `VaultAuditFailure`, `VaultBackupStale`.

If the audit disk fills up, OpenBao can return HTTP 500 even after committing a
write when it fails to log the response. Restore audit logging and check the
result before retrying. For KV v2, use check-and-set (CAS) with the expected version.


## See Also

- `vault_remove`: Remove VAULT cluster or members
- [VAULT Guide](https://pigsty.io/docs/vault/): Configuration & administration
- [OpenBao Docs](https://openbao.org/docs/)
