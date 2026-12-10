# Role: redis_remove

> Remove Redis Instances from Node

| **Module**        | [REDIS](https://pigsty.io/docs/redis) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/redis/admin    |
| **Related Roles** | `redis`                               |


## Overview

The `redis_remove` role removes Redis instances from a node:

- Check safeguard protection (`redis_safeguard`)
- Deregister from Victoria Metrics
- Deregister from Vector logging
- Stop redis_exporter service
- Stop Redis instance services
- Remove data directories (`redis_rm_data`)
- Uninstall the selected engine and exporter packages (`redis_rm_pkg`)

The playbook skips hosts without `redis_cluster`. Every selected host must also
define `redis_node` and the `redis_instances` mapping; the role validates these
inputs before removal. It supports removing one instance (via `redis_port`) or
the entire node.


## Playbooks

| Playbook / Wrapper | Description                                  |
|--------------------|----------------------------------------------|
| `redis-rm.yml`     | Remove Redis/Valkey node or single instance  |
| `bin/redis-rm`     | CLI wrapper for `redis-rm.yml`               |


## File Structure

```text
roles/redis_remove/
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
(untagged full run via redis-rm.yml)
│
├── redis-id (always)          # Validate removal identity
│
├── redis_safeguard (always)   # Safeguard check
│
├── redis_deregister           # Deregister from monitoring [deregister]
│   ├── rm_metrics             # Remove Victoria targets (rewrite without port if redis_port set)
│   └── rm_logs                # Remove Vector config (full-node removal)
│
├── redis_exporter             # Stop redis_exporter (full-node removal)
│
├── redis                      # Stop Redis service(s)
│
├── redis_data                 # Remove data directories (if redis_rm_data)
│
└── redis_pkg                  # Uninstall packages (if redis_rm_pkg, full-node)
```


## Key Variables

| Variable          | Default       | Description                               |
|-------------------|---------------|-------------------------------------------|
| `redis_cluster`   | —             | Required cluster identifier               |
| `redis_node`      | —             | Required node sequence/name               |
| `redis_instances` | —             | Required mapping of declared instances    |
| `redis_safeguard` | `false`       | Prevent accidental removal                |
| `redis_rm_data`   | `true`        | Remove data directories                   |
| `redis_rm_pkg`    | `false`       | Uninstall engine and exporter packages    |
| `redis_type`      | `redis`       | Engine package to uninstall: redis/valkey |
| `redis_fs_main`   | `/data/redis` | Redis data root directory used by cleanup |


## CLI Arguments

### Remove Entire Node

```bash
./redis-rm.yml -l <host>
```

### Remove Single Instance

```bash
./redis-rm.yml -l <host> -e redis_port=6379
```


## Safeguard Protection

Enable safeguard to prevent accidental removal:

```yaml
redis-cluster:
  vars:
    redis_safeguard: true
```

Override with:
```bash
./redis-rm.yml -l <target> -e redis_safeguard=false
```


## Removal Scope

| Component  | What's Removed                                                                                                                  |
|------------|---------------------------------------------------------------------------------------------------------------------------------|
| Monitoring | `/infra/targets/redis/<cluster>-<node>.yml` (deleted on full-node removal, rewritten without the port when `redis_port` is set) |
| Logging    | `/etc/vector/redis.yaml` (full-node removal only)                                                                               |
| Services   | `<cluster>-<node>-<port>.service` stopped & disabled (+ `redis_exporter` on full-node); unit and config files are kept          |
| Data       | `<redis_fs_main>/<cluster>-<node>-<port>` for single port, or `redis_fs_main` on full-node (when `redis_rm_data=true`); legacy `redis_fs_main=/data` is compat-mapped to `/data/redis` |
| Packages   | Selected engine (`redis` or `valkey`) and `redis-exporter` (full-node removal when `redis_rm_pkg=true`)                         |


## See Also

- `redis`: Deploy Redis cluster
- [Redis Admin](https://pigsty.io/docs/redis/admin): Administration guide
