# Role: node_id

> Derive Node Identity and Operating System Information

| **Module**        | [NODE](https://pigsty.io/docs/node)            |
|-------------------|------------------------------------------------|
| **Docs**          | https://pigsty.io/docs/node/                   |
| **Related Roles** | `node`, `node_monitor`, `node_remove`, `pg_id` |


## Overview

The `node_id` role gathers and calculates **node identity** information. It runs as a prerequisite for most node operations and always runs with the `always` tag.

This role collects:

- Operating system information (vendor, version, architecture)
- Node resources (CPU count, memory size)
- Node identity (nodename, node_cluster)
- OS-specific variables (package manager, paths)

It runs on **target hosts** to gather facts, then processes them on the **control node**.


## Playbooks

This role is included in most playbooks as a prerequisite:

| Playbook    | Description            |
|-------------|------------------------|
| `node.yml`  | Full node provisioning |
| `pgsql.yml` | PostgreSQL deployment  |
| `redis.yml` | Redis deployment       |
| `etcd.yml`  | ETCD deployment        |
| `minio.yml` | Silo deployment        |


## File Structure

```text
roles/node_id/
├── defaults/
│   └── main.yml              # Default identity parameters
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   └── main.yml              # Identity derivation logic
└── vars/                     # OS-specific variables and package aliases
    ├── el7.x86_64.yml        # EL7 x86_64 (legacy, EOL)
    ├── el8.x86_64.yml        # EL8 x86_64
    ├── el8.aarch64.yml       # EL8 ARM64
    ├── el9.x86_64.yml        # EL9 x86_64
    ├── el9.aarch64.yml       # EL9 ARM64
    ├── el10.x86_64.yml       # EL10 x86_64
    ├── el10.aarch64.yml      # EL10 ARM64
    ├── d12.x86_64.yml        # Debian 12 x86_64
    ├── d12.aarch64.yml       # Debian 12 ARM64
    ├── d13.x86_64.yml        # Debian 13 x86_64
    ├── d13.aarch64.yml       # Debian 13 ARM64
    ├── u22.x86_64.yml        # Ubuntu 22 x86_64
    ├── u22.aarch64.yml       # Ubuntu 22 ARM64
    ├── u24.x86_64.yml        # Ubuntu 24 x86_64
    ├── u24.aarch64.yml       # Ubuntu 24 ARM64
    ├── u26.x86_64.yml        # Ubuntu 26 x86_64
    └── u26.aarch64.yml       # Ubuntu 26 ARM64
```


## Tags

```text
node-id (always)               # Node identity derivation
```

The role runs with `tags: [always, node-id]`, ensuring it executes regardless of tag filters.


## Derived Variables

### Operating System

| Variable          | Example    | Description                     |
|-------------------|------------|---------------------------------|
| `os_vendor`       | `ubuntu`   | OS distribution                 |
| `os_version`      | `26`       | Major version number            |
| `os_version_full` | `26.04`    | Full version string             |
| `os_codename`     | `resolute` | Debian/Ubuntu codename or `el9` |
| `os_arch`         | `x86_64`   | CPU architecture                |
| `os_package`      | `deb`      | Package manager type (deb/rpm)  |

### Node Resources

| Variable         | Example      | Description               |
|------------------|--------------|---------------------------|
| `node_cpu`       | `4`          | Number of CPU cores       |
| `node_mem_bytes` | `8589934592` | Memory in bytes           |
| `node_mem_mb`    | `8192`       | Memory in MB              |
| `node_mem_gb`    | `8`          | Memory in GB (rounded up) |
| `node_pages`     | `2097152`    | Total memory page count   |
| `node_page_size` | `4096`       | Memory page size in bytes |

### Node Identity

| Variable          | Example      | Description                      |
|-------------------|--------------|----------------------------------|
| `nodename`        | `pg-test-1`  | Node name                        |
| `node_cluster`    | `pg-test`    | Node cluster name                |
| `node_hostname`   | `node-1`     | Original hostname                |
| `node_user`       | `dba`        | Admin user running Ansible tasks |
| `node_os_code`    | `el9`, `u26` | Short OS code                    |
| `node_os_code_fb` | `el10`       | Fallback OS code if unmapped     |


## Input Variables

| Variable             | Default | Description                            |
|----------------------|---------|----------------------------------------|
| `nodename`           | (auto)  | Override node name                     |
| `node_cluster`       | `nodes` | Default cluster name                   |
| `node_id_from_pg`    | `true`  | Derive nodename from pg_cluster/pg_seq |
| `nodename_overwrite` | `true`  | Overwrite hostname with nodename       |
| `nodename_exchange`  | `false` | Exchange nodename among play hosts     |

> **Note**: `nodename_overwrite` and `nodename_exchange` are defined here but
> used by the `node` role. They control whether the derived nodename
> is applied to the system hostname and shared across hosts via `/etc/hosts`.


## Identity Derivation

The `nodename` is determined by priority:

1. **PostgreSQL identity**: If `node_id_from_pg=true` (default) and `pg_cluster`/`pg_seq` are defined, `<pg_cluster>-<pg_seq>` takes precedence (unless `-e nodename=...` is passed at higher Ansible precedence or `node_id_from_pg: false` is set)
2. **Explicit `nodename`**: If set to a non-empty string in inventory (when `node_id_from_pg=false` or on non-PG hosts), use it directly
3. **System hostname**: Fallback to the node's original hostname

The `node_cluster` follows similar logic:

1. **Explicit `node_cluster`**: If set to a non-empty value other than `nodes`, use it directly
2. **PostgreSQL cluster**: If `node_id_from_pg=true` and `pg_cluster` exists, use `pg_cluster`
3. **Default**: Use `nodes`


## OS-Specific Variables

Each vars file (`vars/<os_code>.<arch>.yml`) defines 9 OS-specific variables:

- `package_map`: Package groups and extension aliases for this distribution and architecture
- `repo_packages_default` / `repo_extra_packages_default`: Default repository package sets
- `node_packages_default`: Default node packages to install
- `infra_packages_default`: Infrastructure packages
- `repo_upstream_default`: Upstream repository configurations
- `pg_home_map`: PostgreSQL installation paths by major version/kernel
- `syslog_path` / `node_tuned_profile_dir`: Platform log and tuned profile paths

The package aliases cover PostgreSQL 15–18 on EL8 and 15–19 on EL9/10, Debian 12/13, and Ubuntu 22.04/24.04/26.04, on both `x86_64` and `aarch64`. EL7 retains a legacy `x86_64` map.

Individual extension aliases are available on every supported platform. They use the catalog's package template when present and the conventional RPM or DEB name otherwise. An `N/A` comment means the [extension matrix](https://pgext.cloud/matrix) lists no builds for that platform. Versioned category groups include only available, visible packages. For example, `pg_strom` remains a valid alias even when hidden from `pg18-olap`.

Generic extension groups such as `pgsql-olap` use the PostgreSQL 19 package list. Changing `pg_version` substitutes the major in package names but keeps that list. For other majors, use the versioned group, such as `pg18-olap`, to match the target's available extensions.

Kafka uses `java-runtime` for a headless Java runtime. EL10 and Debian 13 use Java 21. Other supported platforms use Java 17. Install development tools separately if needed.

China-region repository routes in these vars files now prefer Tencent Cloud
for PGDG, operating-system, Docker, Grafana, Percona, and supported MongoDB
mirrors. PGDG APT entries use Tencent Cloud directly, while PGDG YUM entries
put Tencent Cloud first and retain the Pigsty mirror as a compatibility
fallback. EL operating-system and Docker entries retain Huawei Cloud and
Aliyun fallbacks where declared. MySQL and Kubernetes use USTC. Treat each `repo_upstream_default` entry as authoritative.

**Fallback Mechanism**: If the detected OS code doesn't have a vars file,
the role falls back to: `el10` (rpm), `u24` (ubuntu), `d12` (debian).


## Supported Operating Systems

| OS            | Code   | Package | Note                     |
|---------------|--------|---------|--------------------------|
| RHEL/Rocky 7  | `el7`  | rpm     | Legacy, x86_64 only, EOL |
| RHEL/Rocky 8  | `el8`  | rpm     |                          |
| RHEL/Rocky 9  | `el9`  | rpm     |                          |
| RHEL/Rocky 10 | `el10` | rpm     |                          |
| Debian 12     | `d12`  | deb     |                          |
| Debian 13     | `d13`  | deb     |                          |
| Ubuntu 22.04  | `u22`  | deb     |                          |
| Ubuntu 24.04  | `u24`  | deb     |                          |
| Ubuntu 26.04  | `u26`  | deb     |                          |


## See Also

- `node`: Node provisioning
- `pg_id`: PostgreSQL identity derivation
- [NODE Configuration](https://pigsty.io/docs/node/config): Configuration documentation
