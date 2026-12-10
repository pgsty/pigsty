# Role: etcd

> Deploy ETCD Distributed Key-Value Store Cluster

| **Module**        | [ETCD](https://pigsty.io/docs/etcd) |
|-------------------|-------------------------------------|
| **Docs**          | https://pigsty.io/docs/etcd/        |
| **Related Roles** | `etcd_remove`, `pgsql`, `ca`        |


## Overview

The `etcd` role deploys an **etcd cluster** for distributed consensus:

- Install etcd package
- Create data directories
- Generate TLS certificates
- Configure and launch etcd
- Enable RBAC authentication
- Register to monitoring

ETCD is used by Patroni for PostgreSQL HA consensus.


## Playbooks

| Playbook / Wrapper | Description                            |
|--------------------|----------------------------------------|
| `deploy.yml`       | Full deployment (includes `etcd`)      |
| `etcd.yml`         | Deploy ETCD cluster                    |
| `slim.yml`         | Slim deployment (includes `etcd`)      |
| `etcd-rm.yml`      | Remove ETCD cluster                    |
| `bin/etcd-add`     | CLI wrapper to expand ETCD cluster     |
| `bin/etcd-rm`      | CLI wrapper to shrink/remove ETCD      |


## File Structure

```text
roles/etcd/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Entry point
│   └── config.yml            # [etcd_config] Configuration
└── templates/
    ├── etcd.conf             # ETCD configuration
    ├── etcd.svc              # Systemd service unit
    ├── etcd.pass             # Root password file
    └── etcdctl.sh            # CLI environment setup
```


## Tags

### Tag Hierarchy

```text
etcd (in deploy.yml; untagged full run in etcd.yml)
│
├── etcd_assert                # Validate identity parameters
│
├── etcd_install               # Install etcd package
│
├── etcd_dir                   # Create directories
│
├── etcd_config                # Configure etcd
│   ├── etcd_conf              # Generate config files (etcd.conf, etcd.pass, etcd.svc, etcdctl.sh)
│   └── etcd_cert              # TLS certificates
│       ├── etcd_cert_issue    # Issue certificates on localhost
│       └── etcd_cert_copy     # Copy certificates to node
│
├── etcd_member                # Add member to existing cluster
│
├── etcd_launch                # Start etcd service
│
├── etcd_auth                  # Enable RBAC authentication
│
└── etcd_register              # Register to monitoring [register, add_metrics]
```


## Key Variables

### Identity (Required)

| Variable       | Level    | Default    | Description              |
|----------------|----------|------------|--------------------------|
| `etcd_cluster` | CLUSTER  | `etcd`     | ETCD cluster name        |
| `etcd_seq`     | INSTANCE | (required) | Instance sequence number |

### Configuration

| Variable                  | Default      | Description                   |
|---------------------------|--------------|-------------------------------|
| `etcd_port`               | `2379`       | Client port                   |
| `etcd_peer_port`          | `2380`       | Peer port                     |
| `etcd_data`               | `/data/etcd` | Data directory                |
| `etcd_init`               | `new`        | Init mode: new/existing       |
| `etcd_learner`            | `false`      | Add as learner node           |
| `etcd_election_timeout`   | `1000`       | Election timeout in ms        |
| `etcd_heartbeat_interval` | `100`        | Heartbeat interval in ms      |

The backend quota is fixed at 8 GiB in the managed configuration.

### Security

| Variable             | Default     | Description        |
|----------------------|-------------|--------------------|
| `etcd_root_password` | `Etcd.Root` | Root user password |

Removal protection is controlled by `etcd_safeguard` in the `etcd_remove` role.


## Cluster Topology

For useful fault tolerance, deploy an odd number of members. Pigsty commonly
uses 1, 3, 5, or 7 nodes:

| Nodes | Fault Tolerance | Recommended |
|-------|-----------------|-------------|
| 1     | 0               | Demo / Dev  |
| 3     | 1               | Minimum HA  |
| 5     | 2               | Production  |
| 7     | 3               | Large scale |

Even-sized etcd clusters are technically valid but add no failure tolerance
over the preceding odd size, so they are not recommended.


## TLS Configuration

ETCD uses TLS encryption for all communication by default. Client/peer cert authentication is not enforced unless you explicitly enable `client-cert-auth` / `peer-client-cert-auth` in the config:

- **Control Node PKI**: `files/pki/ca/ca.crt`, `files/pki/etcd/<etcd_cluster>-<etcd_seq>.{crt,key}`
- **Target Node CA**: `/etc/etcd/ca.crt`
- **Target Node Cert/Key**: `/etc/etcd/server.crt`, `/etc/etcd/server.key`


## RBAC Authentication

ETCD RBAC is enabled by default after cluster bootstrap:

```bash
# Connect with authentication
etcdctl --user root:Etcd.Root member list
```

The managed unit is written to `/etc/systemd/system/etcd.service`; the
`etcdctl` environment helper is `/etc/profile.d/etcdctl.sh` with mode `0644`.


## Expanding Cluster

To add a new member to an initialized cluster:

1. Add the new host to the `etcd` group in `pigsty.yml`
2. Run `bin/etcd-add <new_ip>` (or `./etcd.yml -e etcd_init=existing -l <new_ip>`) so the role calls `etcdctl member add` automatically
3. Refresh the peer list on existing members one at a time: `./etcd.yml -l '<etcd>,!<new_ip>' -t etcd_config,etcd_launch -f 1`
4. Update the DCS endpoints for Patroni (`./pgsql.yml -t pg_conf,patroni_reload -e pg_reload=true`) and vip-manager if enabled (`./pgsql.yml -t pg_vip`)


## See Also

- `etcd_remove`: Remove ETCD cluster
- `pgsql`: PostgreSQL (uses ETCD for HA)
- [ETCD Guide](https://pigsty.io/docs/etcd/): Configuration documentation
