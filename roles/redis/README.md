# Role: redis

> Deploy Redis Instances and Monitoring

| **Module**        | [REDIS](https://pigsty.io/docs/redis) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/redis/         |
| **Related Roles** | `redis_remove`, `node`                |


## Overview

The `redis` role deploys and manages Redis-compatible **Redis or Valkey** instances:

- Install the selected Redis or Valkey engine package
- Configure Redis node (directories, limits)
- Deploy Redis exporter for monitoring
- Create standalone, cluster-enabled, or Sentinel instances
- Register to monitoring system

**Idempotent**: Re-running the playbook will update config and restart services.
Only nodes with `redis_cluster` defined will be affected.

The role supports three instance modes:

- **Standalone**: Single instance or master-replica
- **Cluster**: Enable Redis Cluster mode on each instance
- **Sentinel**: Launch Redis Sentinel instances

The `redis` role deploys the engine instances, exporter, and monitoring targets.
In `redis.yml`, two additional post-role plays consume `redis_sentinel_monitor`
(`REDIS HA`, tag `redis-ha`) and `redis_cluster_replicas` (`REDIS JOIN`, tag
`redis-join`) to wire Sentinel monitored masters and form native Redis/Valkey
clusters automatically.


## Playbooks

| Playbook / Wrapper | Description                                           |
|--------------------|-------------------------------------------------------|
| `redis.yml`        | Deploy Redis/Valkey instances (+ Sentinel / Cluster)  |
| `redis-rm.yml`     | Remove Redis/Valkey cluster or single instance        |
| `bin/redis-add`    | CLI wrapper to deploy cluster or single port          |
| `bin/redis-rm`     | CLI wrapper to remove cluster or single port          |


## File Structure

```text
roles/redis/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Entry point
│   ├── node.yml              # [redis_node] Node setup
│   ├── exporter.yml          # [redis_exporter] Monitoring
│   └── instance.yml          # [redis_instance] Instance deployment
└── templates/
    ├── redis.conf            # Redis config template
    ├── redis-sentinel.conf   # Sentinel config template
    ├── redis.svc             # Systemd service template (unified for all modes)
    └── redis.yaml            # Vector logging config
```


## Tags

### Tag Hierarchy

```text
redis.yml
├── redis (role)
│   ├── redis-id (always)          # Validate identity parameters
│   ├── redis_node                 # Configure Redis node
│   │   ├── redis_install          # Install engine & redis_exporter packages
│   │   ├── redis_user             # Create redis OS user & group
│   │   ├── redis_dir              # Create data/conf/log directories
│   │   └── redis_selinux          # SELinux file contexts for data/run dirs
│   ├── redis_exporter             # Deploy redis_exporter
│   │   ├── redis_exporter_config  # Render exporter config & unit
│   │   └── redis_exporter_launch  # Launch exporter (when redis_exporter_enabled)
│   ├── redis_instance             # Deploy Redis instances (-e redis_port=<port> for one)
│   │   ├── redis_config           # Generate instance config & unit
│   │   └── redis_launch           # Start Redis service
│   └── redis_register             # Register to monitoring [register]
│       ├── add_metrics            # Register Victoria targets
│       └── add_logs               # Register Vector logging
├── redis-ha (play 2)              # Configure Sentinel monitored masters
└── redis-join (play 3)            # Form native Redis/Valkey Cluster
```


## Key Variables

### Identity (Required)

| Variable          | Level    | Description               |
|-------------------|----------|---------------------------|
| `redis_cluster`   | CLUSTER  | Redis cluster name        |
| `redis_node`      | INSTANCE | Node sequence number      |
| `redis_instances` | INSTANCE | Dict of port → config     |

### Mode Configuration

| Variable                 | Default      | Description                                    |
|--------------------------|--------------|------------------------------------------------|
| `redis_type`             | `redis`      | Engine package and binary prefix: redis/valkey |
| `redis_mode`             | `standalone` | Instance mode: standalone/cluster/sentinel     |
| `redis_conf`             | `redis.conf` | Config template name                           |
| `redis_bind_address`     | `0.0.0.0`    | Listen address                                 |
| `redis_cluster_replicas` | `1`          | Replicas per master in `redis-join` play       |
| `redis_sentinel_monitor` | `[]`         | Masters monitored by Sentinel (`redis-ha`)     |

`redis_type: valkey` installs the Valkey package from the Pigsty repository
and uses `valkey-server` / `valkey-cli`. Config paths, systemd service names,
monitoring jobs, and other module-facing names remain `redis` for compatibility.
Each rendered instance unit uses `Type=notify` with the selected engine binary.

### Filesystem

| Variable        | Default       | Description                                                                                        |
|-----------------|---------------|----------------------------------------------------------------------------------------------------|
| `redis_fs_main` | `/data/redis` | Redis data root directory; instance dirs are created under it (`/data` is rejected at deploy-time) |

### Resource Limits

| Variable           | Default       | Description              |
|--------------------|---------------|--------------------------|
| `redis_max_memory` | `1GB`         | Max memory per instance  |
| `redis_mem_policy` | `allkeys-lru` | Eviction policy          |

### Persistence

| Variable            | Default      | Description            |
|---------------------|--------------|------------------------|
| `redis_rdb_save`    | `['1200 1']` | RDB save directives    |
| `redis_aof_enabled` | `false`      | Enable AOF persistence |

### Security

| Variable                | Default | Description                |
|-------------------------|---------|----------------------------|
| `redis_password`        | `''`    | Auth password (empty=off)  |
| `redis_rename_commands` | `{}`    | Rename dangerous commands  |

### Monitoring

| Variable                  | Default | Description                                    |
|---------------------------|---------|------------------------------------------------|
| `redis_exporter_enabled`  | `true`  | Launch `redis_exporter` service                |
| `redis_exporter_port`     | `9121`  | Exporter listen port                           |
| `redis_exporter_options`  | `''`    | Extra CLI flags for `redis_exporter`           |


## Instance Definition

Define instances as a dict of port → config:

```yaml
redis-test:
  hosts:
    10.10.10.10:
      redis_node: 1
      redis_instances:
        6379: {}
        6380: { replica_of: '10.10.10.10 6379' }
```


## Deployment Modes

### Standalone (Default)

Single instance or master-replica pairs:

```yaml
redis_mode: standalone
redis_instances:
  6379: {}                                   # Leader
  6380: { replica_of: '10.10.10.10 6379' }   # Replica
```

### Native Cluster

Enable cluster mode and define instances across cluster members:

```yaml
redis_mode: cluster
redis_cluster_replicas: 1
redis_instances:
  6379: {}
```

Running `./redis.yml -l <cluster>` automatically executes the `REDIS JOIN` play
(`-t redis-join`) using `redis-cli --cluster create` (or `valkey-cli --cluster create`)
when the cluster has not yet been formed. For manual resharding or node join,
use the selected CLI directly.

### Sentinel

Launch Sentinel instances and declare monitored masters:

```yaml
redis_mode: sentinel
redis_instances:
  26379: {}
redis_sentinel_monitor:
  - { name: redis-ms, host: 10.10.10.11, port: 6379, password: '', quorum: 2 }
```

Running `./redis.yml -l <sentinel-group>` executes the `REDIS HA` play
(`-t redis-ha`), which sends `SENTINEL REMOVE` / `MONITOR` / `SET ... auth-pass`
commands to each running Sentinel instance via `redis-cli` / `valkey-cli`;
Sentinel is not restarted.


## See Also

- `redis_remove`: Remove Redis deployment
- `node`: Node provisioning
- [Redis Guide](https://pigsty.io/docs/redis/): Configuration documentation
