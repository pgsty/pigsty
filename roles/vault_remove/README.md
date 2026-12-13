# Role: vault_remove

> Remove VAULT (OpenBao) Cluster or Members

| **Module**        | [VAULT](https://pigsty.io/docs/vault) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/vault/admin    |
| **Related Roles** | `vault`                               |


## Overview

The `vault_remove` role removes VAULT members or the entire cluster:

- Honor `vault_safeguard` (**true by default**, like `mysql_remove`)
- List known `tde/*` and `kes/*` mounts before full removal. Check other consumers separately.
- Save a final snapshot to the admin node before removing the entire cluster, **aborting**
  if the snapshot fails or if `files/pki/vault/unseal.key` on the admin node is missing or
  differs from the member's key
- Run `bao operator raft remove-peer` on a surviving member one host at a time during
  partial removal, **aborting** on Raft errors or when `vault_instance` and Raft address
  disagree (wrong `vault_seq` in the inventory)
- Deregister from VictoriaMetrics
- Stop OpenBao, drop cron/metrics, and remove data, config, and node key copies
- Optionally uninstall the `openbao` package

Existing admin-node material in `files/pki/vault/*` (unseal key, init material, snapshots)
and `/var/log/openbao` (audit trail) are **never** deleted.

Removal deletes only `raft/` and `backup/` under `vault_data`, leaving the parent
directory and unrelated files in place. A nonempty data directory must contain
an OpenBao-owned `raft/`. Full removal first takes a final snapshot and fetches
it (`0600`) to `files/pki/vault/backup/`.
To remove a broken or never-initialized cluster that cannot take a snapshot, pass
`--skip-tags vault_snapshot`.


## Playbooks

| Playbook       | Description                     |
|----------------|---------------------------------|
| `vault-rm.yml` | Remove VAULT cluster or members |

```bash
./vault-rm.yml -l vault -e vault_safeguard=false          # remove entire cluster
./vault-rm.yml -l 10.10.10.13 -e vault_safeguard=false    # remove one member
bin/vault-rm                                              # entire cluster (prompts for cluster name)
bin/vault-rm 10.10.10.13                                  # shrink only: remove specific members by IP
```

When permanently retiring a member, edit `pigsty.yml` and run
`./vault.yml -l vault -t vault_config,vault_launch` on the surviving members so the
OpenBao `retry_join` list drops the retired peer. On a VIP-enabled cluster, disable or
remove the retired member's VRRP config first (e.g. `systemctl disable --now keepalived`
on a dedicated node, or `bin/node-rm <ip>` before editing `pigsty.yml`), then also run
`./node.yml -l vault -t vip_refresh` so keepalived drops the retired peer.

Partial removal needs `files/pki/vault/init.json` on the admin node. The role checks
all selected peers before removing any. If one removal fails, it stops before the
next peer and before local cleanup. Check membership before retrying.


## Tags

```text
vault-rm.yml tags
│
├── vault_safeguard      # Abort unless vault_safeguard=false (always)
├── vault_consumer       # List tde/* kes/* consumers (entire cluster only)
├── vault_pause          # Pause 5s for confirmation
├── vault_snapshot       # Verify 32-byte unseal.key on all members & fetch final snapshot (entire cluster only)
├── vault_leave          # Preflight verify & serialized raft remove-peer (partial only)
├── vault_deregister     # Remove VictoriaMetrics targets [deregister, rm_metrics]
├── vault_svc            # Remove cron/metrics & stop OpenBao
├── vault_data           # Consumer/pause/snapshot or raft leave, stop OpenBao, remove data, config, TLS, key copies, snapshots
└── vault_pkg            # Uninstall openbao package (vault_rm_pkg=true)
```

> `vault_consumer`, `vault_pause`, `vault_snapshot`, `vault_leave`, and `vault_svc` also carry
> `vault_data` so `-t vault_data` still warns about consumers, pauses, takes the final snapshot
> (or leaves Raft on partial removal), and stops OpenBao before deleting files. Passing
> `--skip-tags vault_snapshot` or `--skip-tags vault_leave` still skips those checks for broken
> clusters. The role refuses to remove data with `--skip-tags vault_svc`.


## Variables

| Variable          | Default       | Description                                |
|-------------------|---------------|--------------------------------------------|
| `vault_seq`       | **required**  | Member sequence number                     |
| `vault_cluster`   | `vault`       | Cluster name (target & cert prefix)        |
| `vault_data`      | `/data/vault` | Raft storage and local snapshot root       |
| `vault_port`      | `8200`        | API port (Raft cluster port is `port + 1`) |
| `vault_safeguard` | `true`        | Prevent removal; override with `-e`        |
| `vault_rm_data`   | `true`        | Remove data, config, and node keys         |
| `vault_rm_pkg`    | `false`       | Uninstall `openbao` package                |


## Danger

Destroying the VAULT cluster destroys the keys of `pg_tde` clusters and KES objects:
encrypted data **and all its backups** become permanently unreadable unless VAULT is
restored from a snapshot with the matching `files/pki/vault/unseal.key`.

To deliberately bootstrap an empty cluster after full removal, archive `init.json`,
`backup.token` and `backup/` outside `files/pki/vault/` first. Keep the original
`unseal.key` for recovery. The unseal key alone allows initialization to resume.
