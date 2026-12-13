#!/usr/bin/env python3
# -*- coding: utf-8 -*- #
#==============================================================#
# File      :   check-kafka.py
# Desc      :   test Kafka storage, lifecycle and resource management offline
# Ctime     :   2026-12-13
# Mtime     :   2026-12-13
# Path      :   bin/check-kafka.py
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
"""Offline regression checks for the Kafka role. No Kafka or Ansible required."""

import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "roles/kafka/files"))
import kafka_health as health
import kafka_provision as provision
import kafka_state as state

HEADER = "Topic: events\tPartitionCount: 1\tReplicationFactor: 3\tConfigs: min.insync.replicas=2\n"
PART = "\tTopic: events\tPartition: 0\tLeader: 3\tReplicas: 3,1,2\tIsr: 3,1,2\tElr: \n"


class Storage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "kafka"
        self.etc = self.root.parent / "etc"
        for name in ("metadata", "data"):
            directory = self.root / name
            directory.mkdir(parents=True)
            (directory / "meta.properties").write_text(f"cluster.id=c\nnode.id=3\ndirectory.id={name}\n")

    def test_both_disks_and_node_id_must_match(self):
        self.assertEqual(state.inspect(self.root, 3, etc=self.etc)["meta"]["node.id"], "3")
        with self.assertRaises(ValueError):
            state.inspect(self.root, 2, etc=self.etc)
        disk = self.root / "data/meta.properties"
        disk.write_text(disk.read_text().replace("cluster.id=c", "cluster.id=d"))
        with self.assertRaises(ValueError):
            state.inspect(self.root, 3, etc=self.etc)
        disk.unlink()
        with self.assertRaises(ValueError):
            state.inspect(self.root, 3, etc=self.etc)

    def test_refuse_unrelated_files_and_links(self):
        (self.root / "unrelated").touch()
        with self.assertRaises(ValueError):
            state.inspect(self.root, 3, wipe=True, etc=self.etc)
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root)
        with self.assertRaises(ValueError):
            state.inspect(alias, 3, etc=self.etc)

    def test_lost_found_is_only_preserved_on_a_mount(self):
        (self.root / "lost+found").mkdir()
        with self.assertRaises(ValueError):
            state.inspect(self.root, 3, wipe=True, etc=self.etc)
        with patch.object(state.os.path, "ismount", return_value=True):
            self.assertTrue(state.inspect(self.root, 3, wipe=True, etc=self.etc)["mounted"])

    def test_server_properties_only_returns_safe_fields(self):
        self.etc.mkdir()
        (self.etc / "server.properties").write_text("listeners=internal\nprivate.field=hidden\n")
        config = state.inspect(self.root, 3, etc=self.etc)["config"]
        self.assertEqual(config["listeners"], "internal")
        self.assertNotIn("private.field", config)


class Lifecycle(unittest.TestCase):
    def test_discovery_allows_join_but_cannot_certify_missing_broker(self):
        args = ["--bootstrap-server", "host:9092", "--expected-brokers", "1,2", "--expected-voters", "1"]
        for mode, code in (("discover", 0), ("cluster", 1)):
            with patch.object(sys, "argv", ["health", mode, *args]), \
                    patch.object(health, "global_health", return_value=(True, {1}, {}, {})), \
                    patch.object(health, "brokers", return_value={1: True}), \
                    patch.object(sys, "stdout", new_callable=io.StringIO) as out:
                self.assertEqual(health.main(), code)
                if mode == "discover":
                    self.assertFalse(json.loads(out.getvalue())["complete"])

    def test_cli_and_rolling_predicates(self):
        # Real CLI fixtures include tab-indented partition lines and idle voters.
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
        topic_min, parts = health.parse_partitions(describe)
        risk = lambda replicas, min_isr: {"topic": "t", "partition": 0, "min_isr": min_isr,
                                          "replicas": set(replicas), "isr": set(replicas)}
        risks = lambda *parts: tuple(len(found) for found in health.restart_risks(list(parts), 1))
        cases = [
            ("tab-indented partition lines fail the filter checks",
             health.topic_lines_present(degraded)),
            ("column-zero topic headers fail the filter checks",
             health.topic_lines_present("Topic: t\tTopicId: x\tPartitionCount: 1\n")),
            ("empty filter output stays healthy", not health.topic_lines_present("")),
            ("warning banners alone stay healthy", not health.topic_lines_present(banner)),
            ("describe parsing keeps per-topic min isr", topic_min == {"test.events": 2}),
            ("describe parsing sees every partition", len(parts) == 2),
            ("describe parsing keeps isr membership",
             parts and parts[1]["isr"] == {1, 2} and parts[1]["replicas"] == {1, 2, 3}),
            ("single-voter replication table stays healthy",
             health.parse_quorum_replication(quorum_single) == (True, {1})),
            ("three-voter replication table excludes observers from voters",
             health.parse_quorum_replication(quorum_three) == (True, {1, 2, 3})),
            ("uncaught-up follower (-1 timestamp) fails quorum check",
             health.parse_quorum_replication(quorum_uncaught) == (False, {1, 2, 3})),
            ("follower one no-op record behind an idle leader stays healthy",
             health.parse_quorum_replication(quorum_one_behind) == (True, {1, 2, 3})),
            ("stalled follower tied at zero lag fails quorum check",
             health.parse_quorum_replication(quorum_stale_tie) == (False, {1, 2, 3})),
            ("empty replication output fails quorum check",
             health.parse_quorum_replication("") == (False, set())),
            ("restart keeping min isr is neither blocked nor warned",
             risks(risk({1, 2, 3}, 2), risk({1, 2}, 1), risk({2, 3}, 2)) == (0, 0)),
            ("restart dropping a replicated partition below min isr blocks",
             risks(risk({1, 2}, 2), risk({1, 2, 3}, 3)) == (2, 0)),
            ("restart of a single-replica partition only warns",
             risks(risk({1}, 1), risk({1}, 2)) == (0, 2)),
            ("restart of a partition with min isr above replicas blocks (effectiveMinIsr clamp)",
             risks(risk({1, 2}, 3)) == (1, 0)),
            ("permanent min isr fast-fail matches RF == effective minISR and ignores controller blockers",
             health.is_permanent_min_isr_block(health.restart_risks([risk({1, 2}, 3)], 1)[0]) and
             not health.is_permanent_min_isr_block([{"reason": "controller_majority"}]) and
             not health.is_permanent_min_isr_block([])),
            ("stored slot passwords are read plain or quoted",
             health.stored_password("broker_a_password: Ab1\nbroker_b_password: '123'\n", "a") == "Ab1" and
             health.stored_password("broker_a_password: Ab1\nbroker_b_password: '123'\n", "b") == "123"),
            ("a slot without a stored password has none",
             health.stored_password("broker_active: a\n", "b") is None),
        ]
        for label, result in cases:
            with self.subTest(label=label):
                self.assertTrue(result)


class Retirement(unittest.TestCase):
    def setUp(self):
        self.ns = Namespace(bootstrap_server="server:9092", command_config="admin.properties",
                            cluster_id="c", node_id=3, directory_id="d3", endpoint="host:9093",
                            controller=True, broker=True, offline=False, replace=True,
                            expected_voters={1, 2}, expected_brokers={1, 2})
        voters = [{"id": n, "directoryId": f"d{n}", "endpoints": ["CONTROLLER://host:9093"]}
                  for n in (1, 2, 3)]
        self.status = "ClusterId: c\nCurrentVoters: " + json.dumps(voters)
        self.rows = ("1 d1 7 0 10000 10000 Leader\n"
                     "2 d2 7 0 10000 10000 Follower\n"
                     "3 d3 7 0 10000 10000 Follower\n")
        self.brokers = "".join(f"host (id: {n} rack: null isFenced: false)\n" for n in (1, 2, 3))
        self.topics = HEADER + PART

    def retire(self):
        responses = [(0, msg) for msg in (self.status, self.rows, self.brokers, self.topics)]
        with patch.object(health, "run", side_effect=responses):
            return health.retire(self.ns)

    def test_assignment_requires_explicit_replacement(self):
        self.assertEqual(self.retire()["directory"], "d3")
        self.ns.replace = False
        with self.assertRaisesRegex(RuntimeError, "still assigned"):
            self.retire()

    def test_refuse_wrong_disk(self):
        self.ns.directory_id = "other"
        with self.assertRaisesRegex(RuntimeError, "directory"):
            self.retire()

    def test_unfenced_broker_query_error(self):
        self.brokers = self.brokers.replace("1 rack: null isFenced: false)", "1 rack: null isFenced: false) -> ERROR")
        with self.assertRaisesRegex(RuntimeError, "connectivity"):
            self.retire()

    def test_wrong_cluster(self):
        self.ns.cluster_id = "other"
        with self.assertRaisesRegex(RuntimeError, "identity"):
            self.retire()

    def test_offline_ssh_does_not_imply_dead_member(self):
        self.ns.offline, self.ns.directory_id = True, None
        with self.assertRaisesRegex(RuntimeError, "still active"):
            self.retire()
        self.rows = self.rows.replace("3 d3 7 0 10000 10000", "3 d3 6 1 1 1")
        self.brokers = self.brokers.replace("3 rack: null isFenced: false", "3 rack: null isFenced: true")
        self.assertEqual(self.retire()["directory"], "d3")
        self.ns.endpoint = "wrong:9093"
        with self.assertRaisesRegex(RuntimeError, "endpoint"):
            self.retire()

    def test_lagging_survivor(self):
        self.rows = self.rows.replace("2 d2 7 0 10000 10000", "2 d2 1 6 10000 1")
        with self.assertRaisesRegex(RuntimeError, "caught-up"):
            self.retire()

    def test_last_live_isr(self):
        self.topics = HEADER + PART.replace("Isr: 3,1,2", "Isr: 3,1")
        self.brokers = self.brokers.replace("1 rack: null isFenced: false", "1 rack: null isFenced: true")
        with self.assertRaisesRegex(RuntimeError, "no surviving"):
            self.retire()

    def test_partial_output(self):
        for output in (HEADER, PART, HEADER + PART * 2, HEADER + "unknown", HEADER + PART[:-14]):
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                health.parse_partitions(output)
        _, rows = health.parse_partitions(HEADER + PART.replace("Isr: 3,1,2", "Isr: "))
        self.assertEqual(rows[0]["isr"], set())


class Resources(unittest.TestCase):
    def setUp(self):
        self.acl = dict(resource="topic", name="events", operations=["Write"])
        self.user = dict(name="app", password="x" * 16, acls=[self.acl])
        self.topic = dict(name="events", partitions=2, replication_factor=3)
        self.spec = dict(security="scram", users=[self.user], topics=[self.topic],
                         broker_count=3, min_insync_replicas=2)

    def test_invalid_operation_before_changes(self):
        self.acl["operations"] = ["Reed"]
        with patch.object(provision, "invoke") as invoke, self.assertRaises(provision.Failure):
            provision.validate(self.spec)
        invoke.assert_not_called()

    def test_acl_add_failure_preserves_existing_grant(self):
        old = {("topic", "events", "literal", "READ")}
        with patch.object(provision, "current_acls", return_value=old), \
                patch.object(provision, "invoke", side_effect=provision.Failure) as command:
            with self.assertRaises(provision.Failure):
                provision.converge_acls([], self.user, [])
            self.assertEqual(command.call_count, 1)
            self.assertIn("--add", command.call_args[0][2])

    def test_invalid_topics(self):
        provision.validate(self.spec)
        for change in (dict(partitions=1.5), dict(replication_factor=4), dict(name=".."),
                       dict(replication_factor=1), dict(config={"min.insync.replicas": 0})):
            with self.subTest(change=change), self.assertRaises(provision.Failure):
                provision.validate(dict(self.spec, topics=[dict(self.topic, **change)]))

    def test_invalid_quotas(self):
        for quota in ({"typo": 1}, {"producer_byte_rate": 0.5}, {"request_percentage": "nan"}):
            self.user["quota"] = quota
            with self.assertRaises(provision.Failure):
                provision.validate(self.spec)

    def test_bad_last_topic_precedes_all_resource_writes(self):
        for shape in ((3, 3), (2, 2)):
            spec = dict(self.spec, topics=[dict(self.topic, name="first"), self.topic])
            with patch.object(sys, "argv", ["provision", "localhost:9092", "admin"]), \
                    patch.object(sys, "stdin", io.StringIO(json.dumps(spec))), \
                    patch.object(sys, "stdout", new_callable=io.StringIO) as report, \
                    patch.object(provision, "topic_description", side_effect=[None, shape]), \
                    patch.object(provision, "invoke") as command:
                self.assertEqual(provision.main(), 1)
                self.assertEqual(json.loads(report.getvalue())["changed"], [])
                command.assert_not_called()

    def test_unknown_topic_query_failure_does_not_create(self):
        for response in ((1, "timeout"), (0, "truncated")):
            with patch.object(provision, "invoke", return_value=response) as command:
                with self.assertRaises(provision.Failure):
                    provision.check_topic([], self.topic)
                self.assertEqual(command.call_count, 1)


if __name__ == "__main__":
    unittest.main()
