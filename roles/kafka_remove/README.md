# Role: kafka_remove

> Remove Kafka Cluster & Instances from Node

| **Module**        | [KAFKA](https://pigsty.io/docs/kafka) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/kafka/admin    |
| **Related Roles** | `kafka`                               |


## Overview

The `kafka_remove` role removes a Kafka node from a cluster, the mirror of the
`kafka` role. It is invoked by the `kafka-rm.yml` playbook and never by `kafka.yml`,
so cluster expansion (`kafka.yml`) and shrink/teardown (`kafka-rm.yml`) stay on
separate, explicit paths.

Use the original inventory and keep the departing member in it until retirement succeeds.
The play checks the selection, unique node IDs and both local storage identities before removal.

- **Full cluster** requires the exact group name. The default deletes Kafka storage
  and its recovery files. Set `kafka_rm_data=false` to keep both.
- **Shrink** accepts one member. Reassign all replicas first, including internal
  topics. Data is retained by default. To remove verified storage as well,
  set `kafka_rm_data=true` during retirement.
- **Replace** accepts one member with `-e kafka_replace=true`. Isolate the old
  machine first. Its data, packages and assignments are retained. Every assigned
  partition must have another live in-sync replica. An unreachable host is left
  untouched. If Kafka is still active there the play refuses to proceed.

For partial removal a surviving broker checks the live cluster, remaining voter
majority and assignments. The role removes the voter before stopping services,
then unregisters the broker. It removes monitoring targets and runtime files
before any requested storage or package removal. Keep a reachable survivor
and allow no concurrent membership changes or reassignments.

## Parameters

| Name              | Default       | Description                                              |
|-------------------|---------------|----------------------------------------------------------|
| `kafka_cluster`   | —             | Required cluster identifier                              |
| `kafka_seq`       | —             | Required numeric KRaft node ID                           |
| `kafka_safeguard` | `false`       | prevent purging a running kafka cluster when `true`      |
| `kafka_rm_data`   | `null`        | Delete storage and recovery files by default for a whole cluster only |
| `kafka_rm_pkg`    | `false`       | uninstall kafka & kafka-exporter packages during removal |
| `kafka_data`      | `/data/kafka` | kafka data directory (must match the `kafka` role)       |


When the data root is a mount point, cleanup removes the two verified Kafka
directories and preserves the mount and `lost+found`. Other unrelated entries
block deletion. Use the data and package switches to control cleanup. Skipping
individual removal phases is refused.

## Tags

| Tag                | Description                                                     |
|--------------------|-----------------------------------------------------------------|
| `kafka-id`         | validate and derive removal identity (`always`)                 |
| `kafka_safeguard`  | evaluate the safeguard gate (`always`)                          |
| `kafka_deregister` | remove monitoring targets from infra (`deregister`, `rm_metrics`) |
| `kafka`            | stop kafka & kafka_exporter services                            |
| `kafka_retire`     | retire voter and broker registration via a survivor             |
| `kafka_config`     | stop services; remove runtime integration                       |
| `kafka_data`       | retire partial member, stop services, remove data/runtime state |
| `kafka_pkg`        | stop services and uninstall kafka-stack packages               |


## Example

```bash
./kafka-rm.yml -l kf-main                        # remove cluster kf-main (keep packages)
./kafka-rm.yml -l kf-main -e kafka_rm_data=false # keep data and recovery state; remove service integration
./kafka-rm.yml -l kf-main -e kafka_rm_pkg=true   # also uninstall the kafka-stack packages
```

For a single member, preview the same operation with `--check` first.

```bash
./kafka-rm.yml -l 10.10.10.13 --check
./kafka-rm.yml -l 10.10.10.13                    # permanent shrink after reassignment
./kafka-rm.yml -l 10.10.10.13 -e kafka_replace=true  # alternative for replacement
```

After a shrink remove the member from inventory. For replacement provision a
fresh host with the same address and node ID, then run `./kafka.yml -l kf-main`.
