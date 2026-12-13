# Role: kafka

> Deploy Apache Kafka 4.1+ clusters in native dynamic KRaft mode

| **Module**        | [KAFKA](https://pigsty.io/docs/kafka) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/kafka          |
| **Related Roles** | `node_id`, `kafka_remove`             |


## Overview

The `kafka` role deploys Kafka 4.1+ clusters with:

- **Dynamic KRaft** quorum: no ZooKeeper, no static `controller.quorum.voters`
- **Bootstrap manifest** freezing cluster identity, initial controllers, and replication policy
- **Safe lifecycle**: parallel bootstrap for fresh clusters, one-at-a-time gated broker
  admission and rolling restart for healthy clusters; a no-change run restarts nothing
- **Declarative resources**: topics, users, ACLs, and quotas reconciled against live metadata
- **Security profiles**: `plaintext` for trusted networks, or the `scram` production profile
  with Pigsty-CA node certs, controller mTLS, SASL_SSL + SCRAM-SHA-512, and default-deny ACLs
- **Monitoring**: optional per-JVM JMX exporter plus at most two protocol exporter replicas,
  registered to VictoriaMetrics on infra nodes

The role converges one cluster to its declared state in a single idempotent pass and
never wipes an existing cluster: teardown lives in `kafka_remove`.


## Playbooks

| Playbook       | Description                                |
|----------------|--------------------------------------------|
| `kafka.yml`    | Init / converge kafka cluster (id + kafka) |
| `kafka-rm.yml` | Remove cluster (use `kafka_remove`)        |

Every selected `kafka_cluster` must be complete (partial member selection is
refused); one cluster, several clusters, or a bare run over the whole
inventory are all fine — orchestration is serial within a cluster and
concurrent across clusters:

The playbook skips hosts without `kafka_cluster`. Selected members must provide
a cluster name matching the role's identifier rules and a numeric, unique
`kafka_seq`; `kafka-id` asserts both before convergence.

```bash
./kafka.yml --check -l kf-main    # dry run first
./kafka.yml -l kf-main            # bootstrap, or converge to declared state
./kafka.yml                       # create / converge ALL kafka clusters
```


## File Structure

```text
roles/kafka/
├── defaults/
│   └── main.yml              # Public API: 16 persistent variables
├── files/
│   ├── kafka_state.py        # Read-only storage and recovery checks
│   ├── kafka_health.py       # Role-owned health predicate (pigsty-kafka-health)
│   └── kafka_provision.py    # Declarative provision helper (pigsty-kafka-provision)
├── vars/
│   └── main.yml              # Listeners, SCRAM identities and reserved properties
├── meta/
│   └── main.yml              # Role metadata
├── tasks/
│   ├── main.yml              # Entry point: orchestrates all subtasks
│   ├── identity.yml          # [kafka-id] Derive & assert identity and topology
│   ├── read.yml              # Read both storage identities and local recovery files
│   ├── state.yml             # Check manifest, credentials and declared resources
│   ├── install.yml           # [kafka_install] Create OS user & install packages
│   ├── config.yml            # [kafka_config] Manifest, security, config, format, lifecycle
│   ├── security.yml          # Secrets, certs, pem bundle, admin channels (part of kafka_config)
│   ├── launch.yml            # [kafka_launch] Converge / enter / roll / commission
│   ├── node.yml              # Join or restart one node at a time
│   ├── provision.yml         # [kafka_provision] Users, ACLs, quotas & topics
│   └── monitor.yml           # [kafka_monitor] Exporters & victoria registration
└── templates/
    ├── server.properties.j2  # Kafka server configuration
    ├── admin.properties.j2   # Role-owned broker admin channel
    ├── controller.properties.j2  # Role-owned controller admin channel
    ├── kafka.env.j2          # JVM heap & agent environment
    ├── kafka.service         # Kafka systemd unit
    ├── kafka_exporter.env.j2 # Protocol exporter options
    ├── kafka_exporter.service # Protocol exporter systemd unit
    ├── jmx_exporter.yml.j2   # Bounded JMX metric rules
    └── log4j2.yaml.j2        # Journald logging configuration
```

Each cluster member stores its own copies of
`/etc/kafka/manifest.yml` (cluster identity, initial controllers, frozen
replication policy) and `/etc/kafka/secrets.yml` (role-owned scram secrets).
The admin node holds no kafka state: issued node certificates live in the
shared pki tree (`files/pki/kafka/<cluster>-<seq>.{key,crt}`, CSRs under
`files/pki/csr/`) and are simply re-signed from the pigsty CA when absent.
A commissioned manifest paired with empty data disks still fails closed; an
uncommissioned one left by a first bootstrap that failed before any format is
discarded and regenerated on the next run.

Use a dedicated absolute `kafka_data` path without symlinks, repeated separators
or a trailing slash. The role checks both `metadata/meta.properties` and
`data/meta.properties`. A joining controller of a commissioned cluster requires
a readable quorum and a live broker. If the cluster is offline, restore the
surviving services before bringing in a new disk.


## Tags

```text
kafka (full role)
│
├── kafka-id                   # Derive & assert identity (always runs)
│
├── kafka_install              # Software installation
│   ├── kafka_user             # Create kafka OS user & group
│   └── kafka_pkg              # Install kafka-stack & java-runtime packages
│
├── kafka_config               # Manifest, secrets & certs, config, format, lifecycle
│
├── kafka_launch               # Converge, enter new nodes, rolling restart, commission
│
├── kafka_provision            # Provision users, ACLs, quotas & topics
│
└── kafka_monitor              # Protocol exporter & monitoring [monitor]
    └── kafka_register         # Register targets [register, add_metrics]
```

Use `kafka_install`, `kafka_provision` or `register` independently. Other phases
depend on earlier facts. Use the full play for installation, upgrades, static
changes, rotation and recovery. Targets must include every member of each cluster.

### Usage Examples

```bash
# Apply resource changes on an existing deployment
./kafka.yml -l kf-main -t kafka_provision

# Full deployment / convergence
./kafka.yml -l kf-main

# Install packages only
./kafka.yml -l kf-main -t kafka_install

# Re-register victoria monitoring targets
./kafka.yml -l kf-main -t register

# Gated rolling restart of every node, e.g. after a kafka / jdk package upgrade
./kafka.yml -l kf-main -e kafka_restart=true

# Protected credential / certificate rotation (scram clusters): one gated roll
# each; the retired slot credential is revoked once every member runs the new one
./kafka.yml -l kf-main -e kafka_rotate_credentials=true  -e kafka_rotate_confirm=kf-main
./kafka.yml -l kf-main -e kafka_rotate_certificates=true -e kafka_rotate_confirm=kf-main

# Remove a cluster (honors kafka_safeguard)
./kafka-rm.yml -l kf-main
```


## Key Variables

### Identity (Required)

| Variable        | Level        | Description                                  |
|-----------------|--------------|----------------------------------------------|
| `kafka_cluster` | **CLUSTER**  | Cluster name (required)                      |
| `kafka_seq`     | **INSTANCE** | Unique KRaft `node.id` (required)            |
| `kafka_role`    | **INSTANCE** | `combined` (default), `broker`, `controller` (all or none) |

### Cluster

| Variable                | Default         | Description                                      |
|-------------------------|-----------------|--------------------------------------------------|
| `kafka_data`            | `/data/kafka`   | Role-owned data root                             |
| `kafka_heap_opts`       | `-Xms1G -Xmx1G` | JVM heap options                                 |
| `kafka_port`            | `9092`          | Broker / client listener                         |
| `kafka_controller_port` | `9093`          | KRaft controller listener                        |
| `kafka_rack`            | unset           | Optional broker placement label (all or none)    |
| `kafka_parameters`      | `{}`            | Extra non-role-owned broker settings             |
| `kafka_cluster_id`      | unset           | Recovery/adoption assertion; bootstrap is random |

### Security

| Variable         | Default     | Description                                     |
|------------------|-------------|-------------------------------------------------|
| `kafka_security` | `plaintext` | `plaintext` or the production `scram` profile   |
| `kafka_users`    | `[]`        | Declarative credential, ACL, and quota objects  |
| `kafka_topics`   | `[]`        | Declarative topic objects                       |
| `cert_validity`  | `7300d`     | Node cert validity (shared Pigsty CA parameter) |

### Monitoring

| Variable                     | Default | Description                            |
|------------------------------|---------|----------------------------------------|
| `kafka_jmx_exporter_enabled` | `true`  | Enable the embedded JMX exporter agent |
| `kafka_jmx_exporter_port`    | `9404`  | JMX exporter port                      |
| `kafka_exporter_port`        | `9308`  | Protocol exporter port                 |

Changing `kafka_jmx_exporter_enabled` requires a full `./kafka.yml` convergence
because the Kafka JVMs must be rolling restarted; `-t register` alone only
updates VictoriaMetrics target files. When JMX is disabled on an instance, its
JVM, KRaft, broker, and per-instance liveness metrics and alerts are unavailable;
reliable `KafkaControllerCountMismatch` evaluation requires JMX coverage on every
controller-capable member. Disabling JMX cluster-wide also removes that cluster
from Kafka Overview and Kafka Instance discovery, and `KafkaDown` can no longer
detect it. The separate `kafka_exporter` replicas remain active, so topic,
partition, and consumer-group metrics continue to work.

Topology, listeners, storage paths, replication safety, authorizer, TLS, and SASL
keys are role-owned and cannot be overridden through `kafka_parameters`.

Full parameter reference: [KAFKA Configuration](https://pigsty.io/docs/kafka/config)


## Operation Notes

- New clusters bootstrap with a **random Cluster ID** and random initial controller
  directory IDs; after first healthy convergence the manifest is `commissioned` and
  those identities are frozen.
- Initial replication policy derives from broker count:
  `RF = min(3, brokers)`, `minISR = max(1, RF - 1)`, then freezes in the manifest.
- A healthy cluster with static changes performs a strict one-at-a-time rolling
  restart with pre/post quorum, offline-partition, under-replicated, minISR, and
  ISR catch-up gates; expansion admits newly formatted pure brokers one at a time.
- The minISR preflight blocks any restart that would make a replicated
  partition lose acks=all writability: because Kafka clamps `min.insync.replicas`
  to the partition's replica count (`effectiveMinIsr`), any topic with `RF > 1`
  and `min.insync.replicas >= RF` stops the roll immediately with that fix named.
  A single-replica topic has no redundancy to protect, so its partitions on the
  restarting node just go offline with a warning. Declared `kafka_topics` must
  have a `replication_factor` no lower than their effective
  `min.insync.replicas` (topic `config`, else the frozen cluster value).
- A running node restarts exactly when a static input (server config, log4j,
  JMX rules, env, unit, and in `scram` mode its pem bundle and the CA) is newer
  than its Kafka process. No extra state is kept: a change rendered by a run
  that failed before the restart is picked up by the next run.
- Use `./kafka.yml -l <cls> -t kafka_provision` to repair topic minISR before
  a roll, or manage users, quotas and topics without rendering static files or
  restarting services. It also applies the frozen cluster minISR and monitor
  principal. It requires readable member state and a live broker. It updates the
  resource helper on the admin broker when needed. Check mode validates the
  declarations locally and skips online reconciliation. On apply, the helper
  checks every declared topic for an impossible partition decrease or replication
  change before updating any resource. Kafka applies individual operations
  separately. A later CLI failure can still leave some changes applied.
- Declare users and topics consistently across the cluster. Principal names
  use letters, digits, dots, underscores, hyphens and `@`. Byte-rate quotas
  use positive integers. To create an RF=1 topic in a cluster with minISR=2,
  explicitly set `config: { min.insync.replicas: 1 }` and accept the loss of redundancy.
- Each declared user owns the supported ALLOW grants for host `*`. Omitting
  `acls` has the same effect as an empty list and removes those grants.
  Missing quota keys are left alone. Additions run before removals.
- A plain rerun resumes interrupted credential distribution only when the two
  copies form a verified rotation pair and the new slot authenticates. Otherwise
  verify the live credentials and restore consistent copies before retrying.
- On formatted storage, changing the role, listener or data path requires a
  planned migration. A changed server configuration must pass Kafka's storage
  inspection before installation. This check runs on apply.
- A sole controller/broker cannot restart without downtime: such a restart
  proceeds with a logged warning and a brief unavoidable outage. A two-controller
  quorum likewise loses its majority while either one restarts: the roll keeps
  the broker minISR preflight, warns, and proceeds.
- In `scram` mode the role owns three principals: two super-user slots
  (`pigsty-broker-a|b`), whose active one carries inter-broker traffic and the
  role's admin channel `/etc/kafka/admin.properties`, and `pigsty-monitor` for
  kafka_exporter. Credential rotation re-keys the standby slot and the monitor
  password; the slot the members ran before stays valid through the roll and is
  re-keyed to a password nobody keeps at its end, so a leaked credential is dead
  after one rotation. A run interrupted mid-rotation is finished by rerunning
  without the flag, and a new rotation is refused until then.
- The role re-keys scram credentials and never deletes one, and neither should
  you by hand: up to Kafka 4.4 (KAFKA-20774, fixed in 4.5), a node that
  rebuilds its metadata from an empty base after a deletion (restarted before
  its next metadata snapshot, about an hour, or joining with an empty disk)
  may load no scram credential at all, and rejects every client and peer.
  It depends on user names; `pigsty-broker-a` triggers it.
  - To recover, give each deleted user a password again so that no deletion
    is left to replay, then restart the broken brokers.
  - A broken broker makes admin clients fail even when they bootstrap from a
    healthy one: stop the broken brokers first.
  - If all of them are broken, go through a temporary mTLS listener on one
    node, where its own certificate is the super user:
    1. add `RESCUE://<ip>:19094` to `listeners` and `advertised.listeners`,
       `RESCUE:SSL` to `listener.security.protocol.map`, and
       `listener.name.rescue.ssl.client.auth=required`;
    2. restart that node;
    3. run `kafka-configs.sh --bootstrap-server <ip>:19094 --command-config
       /etc/kafka/controller.properties --entity-type users --entity-name <user>
       --alter --add-config 'SCRAM-SHA-512=[iterations=8192,password=<random>]'`;
    4. restore `server.properties` and restart every broker.
  - A broken node that already wrote its next snapshot has lost every user
    on its own disk: after re-adding, replace it (`kafka-rm.yml -l <ip> -e kafka_replace=true`,
    then `kafka.yml`) instead of restarting it.
- Node certificates carry the cluster's own CN, `pigsty-kafka-<cluster>`, frozen
  in the manifest; it is the controller mTLS super user, so a node of another
  cluster signed by the same Pigsty CA is refused there. Clusters bootstrapped
  before this keep the shared legacy `pigsty-controller` CN (the lifecycle line
  says so) until they are rebuilt.
- The manifest is a **birth certificate**: after first commission, live quorum
  membership is authoritative. A wiped or newly declared controller-capable node
  is formatted fresh (`--no-initial-controllers`), catches up as an observer, and
  is promoted with a gated `add-controller` — one node at a time.
- To replace one failed node, isolate the old machine. Run
  `./kafka-rm.yml -l <ip> -e kafka_replace=true` with the original inventory.
  Each assigned partition needs a surviving live ISR member. The old data and
  assignments are retained. Provision a fresh host at the same IP and
  `kafka_seq` with `./node.yml -l <ip>`, then run `./kafka.yml -l <cls>`.
  For permanent removal, reassign replicas first and omit the replacement flag.
- `default.replication.factor` and existing topic RF never change automatically after
  expansion; use a reviewed `kafka-reassign-partitions.sh` plan.
- Clients must resolve and reach every broker's `inventory_hostname` directly:
  do not front the Kafka data plane with haproxy / VIP / L4 LB.
- The default 1GiB heap suits ≥4GiB nodes; pair smaller lab nodes with a smaller heap.


## See Also

- `kafka_remove`: Remove kafka cluster (`kafka_safeguard` protected)
- `node_id`: Node identity & package alias resolution
- [KAFKA Docs](https://pigsty.io/docs/kafka): Config, playbook, admin, monitor, FAQ
