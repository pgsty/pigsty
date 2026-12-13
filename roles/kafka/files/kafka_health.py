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
            if re.search(r"\b(?:Leader|Follower)\s*$", line):
                return False, set()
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


def global_health(ns, parts=None):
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
    if parts is not None:
        try:
            parts.extend(partitions(ns, include_min_isr=(ns.mode == "pre")))
        except RuntimeError as exc:
            return False, voters, {"partitions": False}, {"error": str(exc)[-1000:]}
        bad = [(p["topic"], p["partition"]) for p in parts
               if p["leader"] not in p["isr"] or p["isr"] != p["replicas"]]
        return not bad, voters, {"quorum": True, "partitions": not bad}, {"degraded": bad[:10]}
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
    topic_min, expected, seen, result = {}, {}, set(), []
    for line in out.splitlines():
        name = re.match(r"^\s*Topic:\s+(\S+)", line)
        if not name:
            if line.strip() and not re.search(r"^(WARNING:|WARN |INFO |SLF4J:|Picked up (?:JAVA_TOOL_OPTIONS|_JAVA_OPTIONS):|\[.*?\] (WARN|INFO) |The consumer rebalance protocol)", line):
                raise RuntimeError("unrecognized kafka-topics output")
            continue
        topic = name.group(1)
        count = re.search(r"\bPartitionCount:\s*(\d+)", line)
        if count:
            if topic in expected or not int(count.group(1)):
                raise RuntimeError(f"invalid partition count for {topic}")
            expected[topic] = int(count.group(1))
            minimum = re.search(r"\bmin\.insync\.replicas=([0-9]+)", line)
            if minimum:
                topic_min[topic] = int(minimum.group(1))
            continue
        part = re.search(r"\bPartition:\s*(\d+)", line)
        leader = re.search(r"\bLeader:\s*(none|-?\d+)\b", line, re.I)
        replicas = re.search(r"\bReplicas: *(\d+(?:,\d+)*)(?=\s|$)", line)
        isr = re.search(r"\bIsr: *(\d+(?:,\d+)*)?(?=\s|$)", line)
        if not (part and leader and replicas and isr):
            raise RuntimeError(f"incomplete partition description for {topic}")
        index = int(part.group(1))
        if index >= expected.get(topic, 0) or (topic, index) in seen:
            raise RuntimeError(f"unexpected partition {topic}-{index}")
        seen.add((topic, index))
        result.append({"topic": topic, "partition": index,
                       "leader": -1 if leader[1].lower() == "none" else int(leader[1]),
                       "replicas": set(map(int, replicas[1].split(","))),
                       "isr": set(map(int, isr[1].split(","))) if isr[1] else set()})
        if not result[-1]["isr"] <= result[-1]["replicas"]:
            raise RuntimeError(f"unexpected ISR for {topic}-{index}")
    if sum(expected.values()) != len(result):
        raise RuntimeError("incomplete kafka-topics partition output")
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
    result = {}
    for line in out.splitlines():
        entry = re.search(r"\(id:\s*(\d+).*?isFenced:\s*(true|false)\)", line)
        if entry:
            if entry[2] == "false" and "ERROR" in line:
                raise RuntimeError(f"cannot confirm connectivity to unfenced broker {entry[1]}")
            result[int(entry[1])] = entry[2] == "false"
    if not result:
        raise RuntimeError("cannot read broker registrations")
    return result


def retire(ns):
    """Read-only preflight on a survivor. One member can leave per invocation."""
    rc, status = run("kafka-metadata-quorum.sh", client_args(ns) + ["describe", "--status"])
    cluster = re.search(r"(?m)^ClusterId:\s*(\S+)", status)
    current = re.search(r"(?m)^CurrentVoters:\s*(\[.*\])", status)
    if rc or not cluster or not current or cluster[1] != ns.cluster_id:
        raise RuntimeError("unreadable quorum or wrong cluster identity")
    voters = {v["id"]: v for v in json.loads(current[1])}
    remaining = set(voters) - {ns.node_id}
    if not remaining or remaining != ns.expected_voters:
        raise RuntimeError("surviving voters differ from inventory")
    member = voters.get(ns.node_id, {})
    directory = member.get("directoryId", "")
    if member and (not ns.controller or not directory or
                   (ns.directory_id and directory != ns.directory_id)):
        raise RuntimeError("selected controller and live voter directory disagree")
    if member and not ns.directory_id and not any(
            endpoint.endswith("://" + ns.endpoint) for endpoint in member.get("endpoints", [])):
        raise RuntimeError("cannot verify predecessor controller endpoint")
    rc, rows = run("kafka-metadata-quorum.sh", client_args(ns) + ["describe", "--replication"])
    entries = {int(row[1]): row for row in map(QUORUM_ROW_RE.match, rows.splitlines())
               if row and row[7] != "Observer"}
    leaders = [int(row[5]) for row in entries.values() if row[7] == "Leader"]
    if rc or set(entries) != set(voters) or len(leaders) != 1 or leaders[0] < 0:
        raise RuntimeError("cannot confirm voter liveness")
    recent = {n for n, row in entries.items() if int(row[5]) >= 0 and
              leaders[0] - int(row[5]) <= MAX_QUORUM_LAG_TIME_MS}
    caught = {n for n in recent if int(entries[n][6]) >= 0 and
              leaders[0] - int(entries[n][6]) <= MAX_QUORUM_LAG_TIME_MS}
    if len(caught & remaining) < len(remaining) // 2 + 1:
        raise RuntimeError("insufficient caught-up voters after removal")
    online = {n for n, ready in brokers(ns).items() if ready}
    if ns.offline and (ns.node_id in recent or ns.node_id in online):
        raise RuntimeError("selected Kafka process still active without verified local storage; isolate it first")
    if not ns.broker and ns.node_id in online:
        raise RuntimeError("selected node is also a live broker")
    surviving = online & ns.expected_brokers
    for part in partitions(ns, include_min_isr=False):
        if ns.node_id not in part["replicas"]:
            continue
        name = f"{part['topic']}-{part['partition']}"
        if not ns.broker:
            raise RuntimeError(f"{name} assigned to a declared controller-only node")
        if not ns.replace:
            raise RuntimeError(f"{name} still assigned; reassign first, or use kafka_replace=true for replacement")
        if not (part["isr"] & part["replicas"] & surviving):
            raise RuntimeError(f"{name} has no surviving live ISR; recover the replica before retirement")
    return {"directory": directory}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("discover", "cluster", "pre", "post", "login", "retire"))
    parser.add_argument("--bootstrap-server", required=True)
    parser.add_argument("--command-config", default="/etc/kafka/admin.properties")
    parser.add_argument("--node-id", type=int)
    parser.add_argument("--controller", action="store_true")
    parser.add_argument("--broker", action="store_true")
    parser.add_argument("--slot", choices=("a", "b"))
    for option in ("expected-voters", "expected-brokers"):
        parser.add_argument("--" + option, type=lambda s: set(map(int, s.split(","))))
    parser.add_argument("--cluster-id")
    parser.add_argument("--directory-id")
    parser.add_argument("--endpoint")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--offline", action="store_true")
    ns = parser.parse_args()
    if ns.mode == "retire":
        try:
            print(json.dumps(retire(ns)))
        except (RuntimeError, ValueError, TypeError, KeyError) as exc:
            print(f"Cannot safely retire node {ns.node_id}: {str(exc)[-500:]}", file=sys.stderr)
            return 1
        return 0
    if ns.mode == "login":
        if ns.slot is None:
            parser.error("--slot is required for login")
        return slot_login(ns)
    parts = [] if ns.broker and ns.mode in ("pre", "post") else None
    healthy, voters, checks, details = global_health(ns, parts)
    cluster_healthy = healthy
    if healthy and ns.expected_voters is not None and ns.expected_voters != voters:
        details["expected_voters"] = sorted(ns.expected_voters)
        healthy = False
    if healthy and ns.expected_brokers is not None:
        try:
            registered = {n for n, active in brokers(ns).items() if active}
            if registered != ns.expected_brokers:
                details.update(brokers=sorted(registered), expected_brokers=sorted(ns.expected_brokers))
                healthy = False
        except RuntimeError as exc:
            details["registration_error"] = str(exc)[-500:]
            healthy = False
    report = {"healthy": healthy, "checks": checks, "voters": sorted(voters)}
    if ns.mode == "discover":
        # Missing entrants must not force a healthy cluster off the serial join path.
        report["complete"] = healthy
        report["healthy"] = healthy = cluster_healthy
    if not healthy:
        report["details"] = details
        print(json.dumps(report, sort_keys=True))
        return 1
    if ns.mode in ("pre", "post"):
        if ns.node_id is None:
            parser.error("--node-id is required for pre/post")
        unsafe = []
        if ns.broker and ns.mode == "pre":
            unsafe, warnings = restart_risks(parts, ns.node_id)
            if warnings:
                report["warnings"] = warnings
            if unsafe:
                report["hint"] = (
                    "restart would block acks=all writes. Review min.insync.replicas or replication factor. "
                    "Apply reviewed topic changes with -t kafka_provision before rolling.")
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
