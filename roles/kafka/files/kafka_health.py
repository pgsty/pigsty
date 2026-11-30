#!/usr/bin/env python3
"""Single role-owned Kafka lifecycle predicate; JMX is intentionally not used."""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile

BIN = "/opt/kafka/bin"
SECRETS = "/etc/kafka/secrets.yml"
MAX_QUORUM_LAG_TIME_MS = 5000


def run(name, args, timeout=20):
    command = [f"{BIN}/{name}"] + args
    try:
        proc = subprocess.run(command, universal_newlines=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 124, str(exc)
    return proc.returncode, proc.stdout


def client_args(ns):
    return ["--bootstrap-server", ns.bootstrap_server,
            "--command-config", ns.command_config]


QUORUM_ROW_RE = re.compile(
    r"^\s*(-?\d+)\s+(\S+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+"
    r"(Leader|Follower|Observer)\s*$")


def parse_quorum_replication(out):
    """Evaluate every KRaft voter from `describe --replication` rows."""
    leaders, followers = [], []
    for line in out.splitlines():
        found = QUORUM_ROW_RE.match(line)
        if not found:
            continue
        row = {"node_id": int(found.group(1)), "leo": int(found.group(3)),
               "lag": int(found.group(4)), "last_fetch": int(found.group(5)),
               "last_caught_up": int(found.group(6)), "status": found.group(7)}
        if row["status"] == "Leader":
            leaders.append(row)
        elif row["status"] == "Follower":
            followers.append(row)
    voters = {row["node_id"] for row in leaders + followers if row["node_id"] >= 0}
    if len(leaders) != 1 or len(voters) != len(leaders) + len(followers):
        return False, voters
    leader = leaders[0]
    if (leader["leo"] < 0 or leader["last_fetch"] < 0 or
            leader["last_caught_up"] < 0 or not voters):
        return False, voters
    # an idle leader appends a no-op record every 500ms, so a healthy follower
    # is routinely a record behind at the sampling instant: caught-up means it
    # reached the leader's end offset recently, not that its lag is zero now
    caught_up = all(
        follower["last_fetch"] >= 0 and
        follower["last_caught_up"] >= 0 and
        leader["last_fetch"] - follower["last_fetch"] <= MAX_QUORUM_LAG_TIME_MS and
        leader["last_caught_up"] - follower["last_caught_up"] <= MAX_QUORUM_LAG_TIME_MS
        for follower in followers)
    return caught_up, voters


def quorum(ns):
    rc, out = run("kafka-metadata-quorum.sh",
                  client_args(ns) + ["describe", "--replication"])
    ok, voters = parse_quorum_replication(out)
    return rc == 0 and ok, voters, out


def topic_lines_present(out):
    """kafka-topics.sh filter output indents partition lines with a tab."""
    return re.search(r"(?m)^\s*Topic:\s", out) is not None


def topic_filter(ns, flag):
    rc, out = run("kafka-topics.sh", client_args(ns) + ["--describe", flag])
    return rc == 0 and not topic_lines_present(out), out


def listener_reachable(bootstrap_servers):
    """Accept any reachable broker from Kafka's comma-separated bootstrap list."""
    for endpoint in bootstrap_servers.split(","):
        try:
            host, port = endpoint.strip().rsplit(":", 1)
            with socket.create_connection((host, int(port)), timeout=2):
                return True
        except (OSError, ValueError):
            continue
    return False


def global_health(ns):
    """Quorum caught up, every partition led and fully in sync.

    No separate under-min-isr filter: a partition below its effective
    min.insync.replicas is under-replicated (caught here), and the restart
    preflight checks each topic's effective min.insync.replicas before taking
    any replica down.
    """
    if not listener_reachable(ns.bootstrap_server):
        return False, set(), {"listener": False}, {"listener": "unreachable"}
    q_ok, voters, q_out = quorum(ns)
    checks = {}
    details = {"quorum": q_out[-2000:]}
    if not q_ok:
        return False, voters, {"quorum": False}, details
    for flag in ("--unavailable-partitions", "--under-replicated-partitions"):
        ok, out = topic_filter(ns, flag)
        checks[flag] = ok
        if not ok:
            details[flag] = out[-2000:]
    return q_ok and all(checks.values()), voters, {"quorum": q_ok, **checks}, details


def cluster_min_isr(ns):
    rc, out = run("kafka-configs.sh", client_args(ns) +
                  ["--entity-type", "brokers", "--entity-default", "--describe"])
    if rc:
        raise RuntimeError(out)
    found = re.search(r"min\.insync\.replicas=([0-9]+)", out)
    return int(found.group(1)) if found else 1


def parse_partitions(out):
    topic_min = {}
    result = []
    for line in out.splitlines():
        name = re.search(r"\bTopic:\s+(\S+)", line)
        if not name:
            continue
        topic = name.group(1)
        if "PartitionCount:" in line:
            found = re.search(r"min\.insync\.replicas=([0-9]+)", line)
            if found:
                topic_min[topic] = int(found.group(1))
            continue
        part = re.search(r"\bPartition:\s+(\d+)", line)
        replicas = re.search(r"\bReplicas:\s*([0-9,]*)", line)
        isr = re.search(r"\bIsr:\s*([0-9,]*)", line)
        if part and replicas and isr:
            parse = lambda value: {int(x) for x in value.split(",") if x}
            result.append({"topic": topic, "partition": int(part.group(1)),
                           "replicas": parse(replicas.group(1)),
                           "isr": parse(isr.group(1))})
    return topic_min, result


def partitions(ns, include_min_isr=True):
    rc, out = run("kafka-topics.sh", client_args(ns) + ["--describe"])
    if rc:
        raise RuntimeError(out)
    topic_min, result = parse_partitions(out)
    if include_min_isr:
        default_min = cluster_min_isr(ns)
        for item in result:
            item["min_isr"] = topic_min.get(item["topic"], default_min)
    return result


def restart_risks(parts, node_id):
    """Split the partitions a restart of node_id drops below effective minISR.

    Kafka clamps min.insync.replicas to the partition's replica count
    (Partition.effectiveMinIsr), so a replicated partition with minISR >= RF
    is acks=all writable before the restart and loses writability during it.
    Blocking: any replicated partition (RF > 1) that the restart drops below
    its effective minISR. Warned only: a single-replica partition (no
    redundancy by choice, offline until the node is back).
    """
    unsafe, warnings = [], []
    for part in parts:
        if node_id not in part["replicas"]:
            continue
        replicas = len(part["replicas"])
        effective_min = min(part["min_isr"], replicas)
        remaining = len(part["isr"] - {node_id})
        if remaining >= effective_min:
            continue
        item = {"topic": part["topic"], "partition": part["partition"],
                "replicas": replicas, "remaining_isr": remaining,
                "min_isr": part["min_isr"], "effective_min_isr": effective_min}
        if replicas > 1:
            unsafe.append(item)
        else:
            warnings.append(item)
    return unsafe, warnings


def is_permanent_min_isr_block(unsafe):
    """True when every preflight blocker is a topic with RF == effective minISR."""
    return bool(unsafe) and all(
        "effective_min_isr" in item and item["replicas"] == item["effective_min_isr"]
        for item in unsafe)


def stored_password(text, slot):
    """The broker slot password kept in secrets.yml (to_nice_yaml may quote it)."""
    found = re.search(rf"(?m)^broker_{slot}_password:\s*(['\"]?)([^'\"\s]+)\1\s*$", text)
    return found.group(2) if found else None


def slot_login(ns):
    """0 when broker slot `ns.slot` still authenticates with its stored password
    (members may run it), 1 when the cluster rejects it (retired or never
    created), 2 when that cannot be told."""
    try:
        with open(SECRETS, encoding="utf-8") as stream:
            password = stored_password(stream.read(), ns.slot)
    except OSError:
        return 2
    if password is None:
        return 1
    fd, path = tempfile.mkstemp(prefix=".pigsty-kafka-", dir=os.path.dirname(SECRETS), text=True)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write("security.protocol=SASL_SSL\nsasl.mechanism=SCRAM-SHA-512\n"
                         "sasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule "
                         f'required username="pigsty-broker-{ns.slot}" password="{password}";\n'
                         "ssl.truststore.type=PEM\nssl.truststore.location=/etc/pki/ca.crt\n")
        rc, out = run("kafka-broker-api-versions.sh",
                      ["--bootstrap-server", ns.bootstrap_server, "--command-config", path])
    finally:
        os.unlink(path)
    if rc == 0:
        return 0
    return 1 if "SaslAuthenticationException" in out else 2


def brokers(ns):
    rc, out = run("kafka-broker-api-versions.sh", client_args(ns))
    if rc:
        raise RuntimeError(out)
    return {int(node): fenced.lower() == "false" for node, fenced in re.findall(
        r"\(id:\s*(\d+).*?isFenced:\s*(true|false)\)", out)}


def selftest():
    """Regression fixtures for the output-parsing predicates.

    kafka-topics.sh indents partition detail lines with a leading tab; an
    anchored `^Topic:` regex once classified every degraded cluster as healthy
    (all three partition filter checks silently passed). These fixtures replay
    that captured output so any parser regression fails the role at deploy time.
    """
    degraded = (
        "\tTopic: test.spread\tPartition: 1\tLeader: 3\tReplicas: 3,4\t"
        "Isr: 3\tElr: 4\tLastKnownElr: \n"
        "\tTopic: test.spread\tPartition: 2\tLeader: 1\tReplicas: 4,1\t"
        "Isr: 1\tElr: 4\tLastKnownElr: \n")
    banner = ("The consumer rebalance protocol (KIP-848) is production-ready! "
              "Set group.protocol=consumer to try it out.\n")
    describe = (
        "Topic: test.events\tTopicId: fWGbjHduTpq\tPartitionCount: 2\t"
        "ReplicationFactor: 3\tConfigs: min.insync.replicas=2\n"
        "\tTopic: test.events\tPartition: 0\tLeader: 3\tReplicas: 3,1,2\tIsr: 3,1,2\n"
        "\tTopic: test.events\tPartition: 1\tLeader: 1\tReplicas: 1,2,3\tIsr: 1,2\n")
    quorum_header = (
        "NodeId\tDirectoryId           \tLogEndOffset\tLag\t"
        "LastFetchTimestamp\tLastCaughtUpTimestamp\tStatus  \t\n")
    quorum_single = quorum_header + (
        "1     \tAAAAAAAAAAAAAAAAAAAAAA\t420         \t0  \t"
        "1762795200500     \t1762795200500        \tLeader  \t\n")
    quorum_three = quorum_single + (
        "2     \tBBBBBBBBBBBBBBBBBBBBBB\t420         \t0  \t"
        "1762795200400     \t1762795200400        \tFollower\t\n"
        "3     \tCCCCCCCCCCCCCCCCCCCCCC\t420         \t0  \t"
        "1762795200300     \t1762795200300        \tFollower\t\n"
        "4     \tDDDDDDDDDDDDDDDDDDDDDD\t420         \t0  \t"
        "-1                \t-1                   \tObserver\t\n")
    quorum_uncaught = quorum_single + (
        "2     \tBBBBBBBBBBBBBBBBBBBBBB\t420         \t0  \t"
        "1762795200400     \t1762795200400        \tFollower\t\n"
        "3     \tCCCCCCCCCCCCCCCCCCCCCC\t0           \t420\t"
        "-1                \t-1                   \tFollower\t\n")
    quorum_one_behind = quorum_single + (
        "2     \tBBBBBBBBBBBBBBBBBBBBBB\t420         \t0  \t"
        "1762795200400     \t1762795200400        \tFollower\t\n"
        "3     \tCCCCCCCCCCCCCCCCCCCCCC\t419         \t1  \t"
        "1762795200300     \t1762795199900        \tFollower\t\n")
    quorum_stale_tie = quorum_single + (
        "2     \tBBBBBBBBBBBBBBBBBBBBBB\t420         \t0  \t"
        "1762795200400     \t1762795200400        \tFollower\t\n"
        "3     \tCCCCCCCCCCCCCCCCCCCCCC\t420         \t0  \t"
        "1762795190000     \t1762795190000        \tFollower\t\n")
    topic_min, parts = parse_partitions(describe)
    risk = lambda replicas, min_isr: {"topic": "t", "partition": 0, "min_isr": min_isr,
                                      "replicas": set(replicas), "isr": set(replicas)}
    risks = lambda *parts: tuple(len(found) for found in restart_risks(list(parts), 1))
    cases = [
        ("tab-indented partition lines fail the filter checks",
         topic_lines_present(degraded)),
        ("column-zero topic headers fail the filter checks",
         topic_lines_present("Topic: t\tTopicId: x\tPartitionCount: 1\n")),
        ("empty filter output stays healthy", not topic_lines_present("")),
        ("warning banners alone stay healthy", not topic_lines_present(banner)),
        ("describe parsing keeps per-topic min isr", topic_min == {"test.events": 2}),
        ("describe parsing sees every partition", len(parts) == 2),
        ("describe parsing keeps isr membership",
         parts and parts[1]["isr"] == {1, 2} and parts[1]["replicas"] == {1, 2, 3}),
        ("single-voter replication table stays healthy",
         parse_quorum_replication(quorum_single) == (True, {1})),
        ("three-voter replication table excludes observers from voters",
         parse_quorum_replication(quorum_three) == (True, {1, 2, 3})),
        ("uncaught-up follower (-1 timestamp) fails quorum check",
         parse_quorum_replication(quorum_uncaught) == (False, {1, 2, 3})),
        ("follower one no-op record behind an idle leader stays healthy",
         parse_quorum_replication(quorum_one_behind) == (True, {1, 2, 3})),
        ("stalled follower tied at zero lag fails quorum check",
         parse_quorum_replication(quorum_stale_tie) == (False, {1, 2, 3})),
        ("empty replication output fails quorum check",
         parse_quorum_replication("") == (False, set())),
        ("restart keeping min isr is neither blocked nor warned",
         risks(risk({1, 2, 3}, 2), risk({1, 2}, 1), risk({2, 3}, 2)) == (0, 0)),
        ("restart dropping a replicated partition below min isr blocks",
         risks(risk({1, 2}, 2), risk({1, 2, 3}, 3)) == (2, 0)),
        ("restart of a single-replica partition only warns",
         risks(risk({1}, 1), risk({1}, 2)) == (0, 2)),
        ("restart of a partition with min isr above replicas blocks (effectiveMinIsr clamp)",
         risks(risk({1, 2}, 3)) == (1, 0)),
        ("permanent min isr fast-fail matches RF == effective minISR and ignores controller blockers",
         is_permanent_min_isr_block(restart_risks([risk({1, 2}, 3)], 1)[0]) and
         not is_permanent_min_isr_block([{"reason": "controller_majority"}]) and
         not is_permanent_min_isr_block([])),
        ("stored slot passwords are read plain or quoted",
         stored_password("broker_a_password: Ab1\nbroker_b_password: '123'\n", "a") == "Ab1" and
         stored_password("broker_a_password: Ab1\nbroker_b_password: '123'\n", "b") == "123"),
        ("a slot without a stored password has none",
         stored_password("broker_active: a\n", "b") is None),
    ]
    failed = [name for name, ok in cases if not ok]
    print(json.dumps({"healthy": not failed, "checks": len(cases),
                      "failed": failed}, sort_keys=True))
    return 1 if failed else 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("cluster", "pre", "post", "login"))
    parser.add_argument("--bootstrap-server", required=True)
    parser.add_argument("--command-config", default="/etc/kafka/admin.properties")
    parser.add_argument("--node-id", type=int)
    parser.add_argument("--controller", action="store_true")
    parser.add_argument("--broker", action="store_true")
    parser.add_argument("--slot", choices=("a", "b"))
    ns = parser.parse_args()
    if ns.mode == "login":
        if ns.slot is None:
            parser.error("--slot is required for login")
        return slot_login(ns)
    healthy, voters, checks, details = global_health(ns)
    report = {"healthy": healthy, "checks": checks, "voters": sorted(voters)}
    if not healthy:
        report["details"] = details
        print(json.dumps(report, sort_keys=True))
        return 1
    if ns.mode != "cluster":
        if ns.node_id is None:
            parser.error("--node-id is required for pre/post")
        unsafe = []
        if ns.broker:
            try:
                parts = partitions(ns, include_min_isr=(ns.mode == "pre"))
            except RuntimeError as exc:
                report.update(healthy=False, error=str(exc)[-2000:])
                print(json.dumps(report, sort_keys=True))
                return 1
            if ns.mode == "pre":
                unsafe, warnings = restart_risks(parts, ns.node_id)
                if warnings:
                    report["warnings"] = warnings
                if unsafe:
                    report["hint"] = (
                        "these partitions have effective min.insync.replicas equal to "
                        "their replication factor: restarting any replica stops acks=all "
                        "writes. Lower the topic's min.insync.replicas or raise its "
                        "replication factor, then rerun")
            else:
                unsafe = [{"topic": part["topic"], "partition": part["partition"],
                           "reason": "target_not_caught_up"}
                          for part in parts
                          if ns.node_id in part["replicas"] and ns.node_id not in part["isr"]]
        if ns.controller:
            majority = len(voters) // 2 + 1
            if ns.mode == "pre" and len(voters - {ns.node_id}) < majority:
                unsafe.append({"reason": "controller_majority", "voters": sorted(voters),
                               "required": majority})
            if ns.mode == "post" and ns.node_id not in voters:
                unsafe.append({"reason": "controller_not_in_voter_set",
                               "voters": sorted(voters)})
        if ns.mode == "post" and ns.broker:
            try:
                registered = brokers(ns)
            except RuntimeError as exc:
                unsafe.append({"reason": "broker_registration_query_failed",
                               "error": str(exc)[-1000:]})
            else:
                if not registered.get(ns.node_id, False):
                    unsafe.append({"reason": "broker_not_registered_or_fenced",
                                   "brokers": sorted(registered)})
        report["unsafe"] = unsafe
        report["healthy"] = not unsafe
    print(json.dumps(report, sort_keys=True))
    if report["healthy"]:
        return 0
    if ns.mode == "pre" and is_permanent_min_isr_block(report.get("unsafe")):
        return 3
    return 1


if __name__ == "__main__":
    sys.exit(main())
