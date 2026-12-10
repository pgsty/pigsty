# Role: minio_remove

> Remove a Silo instance from a node

| **Module**        | [MINIO](https://pigsty.io/docs/minio) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/minio/admin    |
| **Related Roles** | `minio`                               |


## Overview

The `minio_remove` role removes Silo instances (`minio_type` defaults to `silo`,
and any non-`silo` value is rejected):

- Check safeguard protection
- Pause for confirmation (3 seconds)
- Deregister from Victoria Metrics
- Remove DNS records (dnsmasq and /etc/hosts)
- Stop Silo service (graceful then force)
- Remove data directories (optional)
- Uninstall packages (optional)

**WARNING**: Removing Silo will destroy all stored objects. Ensure backups exist.


## Playbooks

| Playbook       | Description           |
|----------------|-----------------------|
| `minio-rm.yml` | Remove Silo instance  |


## File Structure

```text
roles/minio_remove/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
└── tasks/
    └── main.yml              # Removal logic
```


## Tags

### Tag Hierarchy

```text
(untagged full run via minio-rm.yml)
│
├── minio-id (always)          # Calculate identity/data paths
│
├── minio_safeguard (always)   # Safeguard check
│
├── minio_pause                # Pause for confirmation (3s)
│
├── minio_deregister           # Deregister from monitoring [deregister]
│   ├── rm_metrics             # Remove Victoria targets
│   └── rm_dns                 # Remove DNS records (dnsmasq & /etc/hosts)
│
├── minio_svc                  # Stop Silo service [minio_stop, minio]
│
├── minio_config               # Stop service and remove config/unit (if minio_rm_data)
│
├── minio_data                 # Stop service and remove data/config (if minio_rm_data)
│
└── minio_pkg                  # Uninstall packages (if minio_rm_pkg)
```


## Key Variables

| Variable          | Default       | Description                      |
|-------------------|---------------|----------------------------------|
| `minio_cluster`   | —             | Required cluster identifier      |
| `minio_seq`       | —             | Required instance identifier     |
| `minio_type`      | `silo`        | Engine selector (`silo` only)    |
| `minio_user`      | `minio`       | OS service account               |
| `minio_data`      | `/data/minio` | Data directory expression        |
| `minio_safeguard` | `false`       | Prevent accidental removal       |
| `minio_rm_data`   | `true`        | Remove data and config files     |
| `minio_rm_pkg`    | `false`       | Uninstall Silo and mcli packages |


## Safeguard Protection

Enable safeguard to prevent accidental removal:

```yaml
minio:
  vars:
    minio_safeguard: true
```

Override with:
```bash
./minio-rm.yml -l <target> -e minio_safeguard=false
```


## Removal Scope

| Component    | What's Removed                             |
|--------------|--------------------------------------------|
| Monitoring   | `/infra/targets/minio/<cluster>-<seq>.yml` |
| DNS          | `/etc/dnsmasq.d/pigsty/<cluster>-<seq>`, `/etc/hosts` entries |
| Service      | `silo.service` (systemd)                   |
| Config       | `/etc/default/{silo,minio}`, `{silo,minio}.service`, `/home/<minio_user>/.minio` (if `minio_rm_data`) |
| Data         | All expanded directories in `minio_data` (if `minio_rm_data`) |
| Logging      | via syslog                                 |
| Packages     | `silo` and `mcli` (if enabled)             |


## Service Shutdown

The role uses a graceful shutdown sequence:

1. `systemctl stop silo`
2. Wait and retry if process still running
3. `kill` remaining processes
4. `kill -9` if still not terminated

Configuration and the service unit are removed only when `minio_rm_data=true`.


## See Also

- `minio`: Deploy Silo cluster
- [MinIO Admin](https://pigsty.io/docs/minio/admin): Administration guide
