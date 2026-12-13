#!/usr/bin/env python3
"""Converge Pigsty-owned Kafka users, ACLs, quotas, topics, and minISR."""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from decimal import Decimal, InvalidOperation

BIN = "/opt/kafka/bin"
ETC = "/etc/kafka"
QUOTA_KEYS = ("producer_byte_rate", "consumer_byte_rate",
              "request_percentage", "controller_mutation_rate")


# Operations accepted by Kafka for the resources managed by this role.
ACL_OPS = {
    "topic": {"READ", "WRITE", "CREATE", "DELETE", "ALTER", "DESCRIBE",
              "DESCRIBE_CONFIGS", "ALTER_CONFIGS"},
    "group": {"READ", "DELETE", "DESCRIBE", "DESCRIBE_CONFIGS", "ALTER_CONFIGS"},
    "transactional_id": {"WRITE", "DESCRIBE", "TWO_PHASE_COMMIT"},
    "cluster": {"CREATE", "ALTER", "DESCRIBE", "CLUSTER_ACTION", "DESCRIBE_CONFIGS",
                "ALTER_CONFIGS", "IDEMPOTENT_WRITE"},
}
RESERVED = {"pigsty-broker-a", "pigsty-broker-b", "pigsty-monitor"}


class Failure(RuntimeError):
    pass


def text(value):
    """Render a declared config value the way Kafka reports it back."""
    return str(value).lower() if isinstance(value, bool) else str(value)


def invoke(script, common, args, check=True, sensitive=False):
    command = [f"{BIN}/{script}"] + common + args
    proc = subprocess.run(command, universal_newlines=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=120)
    if check and proc.returncode:
        detail = "<sensitive output redacted>" if sensitive else proc.stdout[-3000:]
        raise Failure(f"{script} failed ({proc.returncode}): {detail}")
    return proc.returncode, proc.stdout


def escape_property_value(value):
    """Encode a value for java.util.Properties.load(InputStream) (ISO-8859-1 + \\uXXXX)."""
    parts = []
    for ch in str(value):
        if ch == "\\":
            parts.append("\\\\")
        elif ch == "\n":
            parts.append("\\n")
        elif ch == "\r":
            parts.append("\\r")
        elif ch == "\t":
            parts.append("\\t")
        elif ch == "\f":
            parts.append("\\f")
        elif 0x20 <= ord(ch) <= 0x7E:
            parts.append(ch)
        else:
            raw = ch.encode("utf-16-be")
            for idx in range(0, len(raw), 2):
                parts.append(f"\\u{int.from_bytes(raw[idx:idx + 2], 'big'):04x}")
    escaped = "".join(parts)
    return "\\" + escaped if escaped.startswith(" ") else escaped


def properties_call(script, common, prefix, values, sensitive=False):
    fd, path = tempfile.mkstemp(prefix=".pigsty-kafka-", dir=ETC, text=True)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            for key, value in values.items():
                stream.write(f"{key}={escape_property_value(value)}\n")
        invoke(script, common, prefix + ["--add-config-file", path], sensitive=sensitive)
    finally:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def resource_args(resource, name, pattern):
    if resource == "cluster":
        return ["--cluster"]
    flag = {"topic": "--topic", "group": "--group",
            "transactional_id": "--transactional-id"}[resource]
    return [flag, name, "--resource-pattern-type", pattern]


def desired_acls(user):
    result = set()
    acls = user.get("acls", [])
    if not isinstance(acls, list):
        raise Failure(f"expected an ACL list for {user['name']}")
    for acl in acls:
        if not isinstance(acl, dict) or set(acl) - {"name", "resource", "pattern", "operations"}:
            raise Failure(f"invalid ACL fields for {user['name']}")
        resource = acl.get("resource")
        if resource not in ACL_OPS:
            raise Failure(f"unsupported ACL resource {resource!r} for user {user['name']}")
        pattern = str(acl.get("pattern", "literal")).lower()
        if pattern not in ("literal", "prefixed"):
            raise Failure(f"unsupported ACL pattern {pattern!r} for user {user['name']}")
        if resource == "cluster" and pattern != "literal":
            raise Failure(f"cluster ACL for user {user['name']} only supports literal pattern")
        name = "kafka-cluster" if resource == "cluster" else acl.get("name")
        if (not isinstance(name, str) or not name.strip() or any(c in name for c in "\r\n\0")
                or (resource == "cluster" and acl.get("name", name) != name)):
            raise Failure(f"ACL resource name is required for user {user['name']}")
        operations = acl.get("operations") or []
        if not isinstance(operations, list) or not operations:
            raise Failure(f"ACL operations are required for user {user['name']}")
        for operation in operations:
            canonical = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", operation).upper()
            if canonical not in ACL_OPS[resource] and canonical != "ALL":
                raise Failure(f"unsupported {resource} ACL operation {operation!r} for {user['name']}")
            result.add((resource, name, pattern, canonical))
    return result


def validate(spec):
    """Validate the whole inventory before changing even the first principal."""
    users, topics = spec["users"], spec["topics"]
    if not isinstance(users, list) or not isinstance(topics, list):
        raise Failure("kafka_users and kafka_topics must be lists")
    if users and spec["security"] != "scram":
        raise Failure("kafka_users requires kafka_security=scram")
    principals = set(RESERVED)
    for user in users:
        if not isinstance(user, dict) or set(user) - {"name", "password", "acls", "quota"}:
            raise Failure("invalid kafka_users entry or unknown field")
        name = user.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._@-]+", name) or name in principals:
            raise Failure("invalid, duplicate or reserved Kafka principal")
        principals.add(name)
        password = user.get("password")
        if not isinstance(password, str) or len(password) < 12 or any(c in password for c in "\r\n\0"):
            raise Failure(f"{name} requires a single-line password of at least 12 characters")
        desired_acls(user)
        quota = user.get("quota", {})
        if not isinstance(quota, dict) or set(quota) - set(QUOTA_KEYS):
            raise Failure(f"invalid quota fields for {name}")
        for key, value in quota.items():
            if (isinstance(value, bool) or not math.isfinite(float(value)) or float(value) <= 0
                    or (key.endswith("_byte_rate") and not float(value).is_integer())):
                raise Failure(f"invalid {key} quota for {name}")
    names = set()
    for topic in topics:
        if not isinstance(topic, dict) or set(topic) - {"name", "partitions", "replication_factor", "config"}:
            raise Failure("invalid kafka_topics entry or unknown field")
        name = topic.get("name")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{1,249}", name)
                or name in names or name in (".", "..")):
            raise Failure("invalid or duplicate topic name")
        names.add(name)
        config = topic.get("config", {})
        if not isinstance(config, dict) or not all(
                re.fullmatch(r"[A-Za-z0-9._-]+", key) and isinstance(value, (bool, str, float, int))
                and not any(c in text(value) for c in "\r\n\0") for key, value in config.items()):
            raise Failure(f"invalid config mapping for {name}")
        rf = topic.get("replication_factor")
        minimum = config.get("min.insync.replicas", spec["min_insync_replicas"])
        if not all(str(v).isdigit() and 0 < int(v) <= 2147483647
                   for v in (rf, topic.get("partitions"), minimum)):
            raise Failure(f"{name} requires positive integral partitions, replication_factor and min.insync.replicas")
        if not int(minimum) <= int(rf) <= int(spec["broker_count"]):
            raise Failure(f"{name} requires min.insync.replicas <= replication_factor <= broker count")


def cli_operation(operation):
    """Return KafkaAclCommand's CamelCase spelling for a canonical operation."""
    return "".join(part.title() for part in operation.split("_"))


def current_acls(common, principal):
    _, out = invoke("kafka-acls.sh", common, ["--list", "--principal", principal])
    result = set()
    current = None
    resource_re = re.compile(
        r"ResourcePattern\(resourceType=(TOPIC|GROUP|TRANSACTIONAL_ID|CLUSTER),\s*"
        r"name=(.+),\s*patternType=(LITERAL|PREFIXED)\)")
    entry_re = re.compile(
        r"principal=([^,]+),\s*host=([^,]+),\s*operation=([^,]+),\s*"
        r"permissionType=([^\)]+)")
    reverse = {"TOPIC": "topic", "GROUP": "group",
               "TRANSACTIONAL_ID": "transactional_id", "CLUSTER": "cluster"}
    for line in out.splitlines():
        found = resource_re.search(line)
        if found:
            current = (reverse[found.group(1)], found.group(2),
                       found.group(3).strip().lower())
            continue
        if "ResourcePattern(" in line:
            current = None
        entry = entry_re.search(line)
        if current and entry and entry.group(1).strip() == principal \
                and entry.group(2).strip() == "*" \
                and entry.group(4).strip().upper() == "ALLOW":
            result.add(current + (entry.group(3).strip().upper(),))
    return result


def converge_acls(common, user, changed):
    principal = f"User:{user['name']}"
    desired = desired_acls(user)
    actual = current_acls(common, principal)
    for resource, name, pattern, operation in sorted(desired - actual):
        args = ["--add", "--allow-principal", principal,
                "--operation", cli_operation(operation)] + resource_args(resource, name, pattern)
        invoke("kafka-acls.sh", common, args)
        changed.append(f"acl-add:{user['name']}:{resource}:{name}:{operation}")
    for resource, name, pattern, operation in sorted(actual - desired):
        args = ["--remove", "--force", "--allow-principal", principal,
                "--operation", cli_operation(operation)] + resource_args(resource, name, pattern)
        invoke("kafka-acls.sh", common, args)
        changed.append(f"acl-remove:{user['name']}:{resource}:{name}:{operation}")


def parse_configs(out):
    return dict(re.findall(
        r"(?m)^\s*([A-Za-z0-9._-]+)=(.*?)\s+sensitive=(?:true|false)\b", out))


def parse_quotas(out):
    names = "|".join(QUOTA_KEYS)
    return dict(re.findall(rf"(?:^|[\s,])({names})=([^\s,]+)", out))


def numerically_equal(actual, desired):
    if actual is None:
        return False
    try:
        return Decimal(actual) == Decimal(desired)
    except InvalidOperation:
        return actual == desired


def converge_user(common, user, cache, salt, changed):
    name = user["name"]
    password = user.get("password")
    _, out = invoke("kafka-configs.sh", common,
                    ["--entity-type", "users", "--entity-name", name, "--describe"])
    if password is not None:
        digest = hashlib.sha256((salt + password).encode()).hexdigest()
        live_scram = "SCRAM-SHA-512" in out
        if not live_scram or cache.get(name) != digest:
            properties_call("kafka-configs.sh", common,
                            ["--entity-type", "users", "--entity-name", name, "--alter"],
                            {"SCRAM-SHA-512": f"iterations=8192,password={password}"},
                            sensitive=True)
            cache[name] = digest
            changed.append(f"credential:{name}")
    converge_acls(common, user, changed)
    quota = user.get("quota", {})
    if quota:
        actual = parse_quotas(out)
        updates = {key: str(value) for key, value in quota.items()
                   if not numerically_equal(actual.get(key), str(value))}
        if updates:
            properties_call("kafka-configs.sh", common,
                            ["--entity-type", "users", "--entity-name", name,
                             "--alter"], updates)
            changed.append(f"quota:{name}:{','.join(sorted(updates))}")


def topic_description(common, name):
    pattern = re.escape(name)
    rc, out = invoke("kafka-topics.sh", common,
                     ["--describe", "--topic", pattern], check=False)
    if rc:
        if "does not exist as expected" in out:
            return None
        raise Failure(f"could not describe topic {name}: {out[-500:]}")
    header = next((
        line for line in out.splitlines()
        if "PartitionCount:" in line and
        re.match(rf"^\s*Topic:\s+{pattern}\s", line)), "")
    partitions = re.search(r"PartitionCount:\s*(\d+)", header)
    replication = re.search(r"ReplicationFactor:\s*(\d+)", header)
    if not partitions or not replication:
        raise Failure(f"incomplete topic description for {name}")
    return int(partitions.group(1)), int(replication.group(1))


def check_topic(common, topic):
    """Read current shape before applying any part of the resource spec."""
    name = topic["name"]
    state = topic_description(common, name)
    if state is None:
        return None
    partitions, rf = state
    if int(topic["replication_factor"]) != rf:
        raise Failure(f"topic {name} has replication factor {rf}, requested {topic['replication_factor']}. "
                      "Use a reviewed kafka-reassign-partitions.sh plan to change replication.")
    if int(topic["partitions"]) < partitions:
        raise Failure(f"topic {name} has {partitions} partitions. Partition count cannot decrease.")
    return partitions


def converge_topic(common, topic, current_partitions, changed):
    name = topic["name"]
    desired_partitions = int(topic["partitions"])
    if current_partitions is None:
        args = ["--create", "--if-not-exists", "--topic", name,
                "--partitions", str(desired_partitions),
                "--replication-factor", str(topic["replication_factor"])]
        for key, value in topic.get("config", {}).items():
            if text(value) != "" and "=" not in text(value):
                args += ["--config", f"{key}={text(value)}"]
        invoke("kafka-topics.sh", common, args)
        changed.append(f"topic-create:{name}")
        current_partitions = check_topic(common, topic)
        if current_partitions is None:
            raise Failure(f"topic {name} is not describable after creation")
    if desired_partitions > current_partitions:
        invoke("kafka-topics.sh", common,
               ["--alter", "--topic", re.escape(name), "--partitions", str(desired_partitions)])
        changed.append(f"topic-partitions:{name}:{current_partitions}->{desired_partitions}")
    desired_config = {key: text(value) for key, value in topic.get("config", {}).items()}
    if desired_config:
        _, out = invoke("kafka-configs.sh", common,
                        ["--entity-type", "topics", "--entity-name", name,
                         "--describe", "--all"])
        actual = parse_configs(out)
        updates = {key: value for key, value in desired_config.items()
                   if actual.get(key) != value}
        if updates:
            properties_call("kafka-configs.sh", common,
                            ["--entity-type", "topics", "--entity-name", name,
                             "--alter"], updates)
            changed.append(f"topic-config:{name}:{','.join(sorted(updates))}")


def converge_cluster_min_isr(common, value, changed):
    _, out = invoke("kafka-configs.sh", common,
                    ["--entity-type", "brokers", "--entity-default", "--describe"])
    actual = parse_configs(out).get("min.insync.replicas")
    desired = str(value)
    if actual != desired:
        invoke("kafka-configs.sh", common,
               ["--entity-type", "brokers", "--entity-default", "--alter",
                "--add-config", f"min.insync.replicas={desired}"])
        changed.append(f"cluster-min-isr:{actual or 'unset'}->{desired}")


def replication_warnings(common, spec):
    """Report, never repair: the frozen bootstrap RF is not upgraded in place,
    and a topic with exactly min.insync.replicas replicas blocks every roll."""
    cluster_min = int(spec["min_insync_replicas"])
    warnings = [
        f"topic {topic['name']} has replication factor {topic['replication_factor']} "
        "equal to its min.insync.replicas: rolling restarts refuse to take any of its "
        "replicas down; lower its min.insync.replicas or raise its replication factor"
        for topic in spec.get("topics", [])
        if 1 < int(topic["replication_factor"]) <=
        int(topic.get("config", {}).get("min.insync.replicas", cluster_min))]
    state = topic_description(common, "__consumer_offsets")
    frozen = spec.get("replication_factor")
    if state is not None and frozen is not None and state[1] != int(frozen):
        warnings.append(
            f"__consumer_offsets replication factor {state[1]} differs from frozen "
            f"bootstrap RF {frozen}; the role performs no automatic reassignment, "
            "use an explicit reviewed plan")
    return warnings


def main():
    if sys.argv[1:] == ["--validate"]:
        try:
            validate(json.load(sys.stdin))
        except Failure as exc:
            print(exc)
            return 1
        except (KeyError, TypeError, ValueError, OverflowError):
            print("invalid or missing field in kafka_users or kafka_topics")
            return 1
        return 0
    if len(sys.argv) != 3:
        print("usage: kafka_provision.py BOOTSTRAP COMMAND_CONFIG < SPEC.json", file=sys.stderr)
        return 2
    bootstrap, command_config = sys.argv[1:]
    spec = json.load(sys.stdin)
    common = ["--bootstrap-server", bootstrap, "--command-config", command_config]
    cache_path = os.path.join(ETC, ".pigsty-user-digests.json")
    try:
        with open(cache_path, encoding="utf-8") as stream:
            cache = json.load(stream)
    except (FileNotFoundError, json.JSONDecodeError):
        cache = {}
    original = cache.copy()
    changed = []
    try:
        topics = [(topic, check_topic(common, topic)) for topic in spec.get("topics", [])]
        converge_cluster_min_isr(common, spec["min_insync_replicas"], changed)
        for user in spec.get("users", []):
            converge_user(common, user, cache, spec.get("cluster_id", ""), changed)
        for topic, partitions in topics:
            converge_topic(common, topic, partitions, changed)
        warnings = replication_warnings(common, spec)
    except (Failure, subprocess.TimeoutExpired, OSError,
            KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"ok": False, "changed": changed, "error": str(exc)}))
        return 1
    if cache != original:
        fd, temp_path = tempfile.mkstemp(prefix=".pigsty-user-digests-", dir=ETC, text=True)
        with os.fdopen(fd, "w") as stream:
            json.dump(cache, stream, sort_keys=True)
            stream.write("\n")
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, cache_path)
    print(json.dumps({"ok": True, "changed": changed, "warnings": warnings}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
