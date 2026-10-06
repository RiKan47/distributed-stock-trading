"""Tests for resolving a leader ID to its configured replica endpoint."""

import pathlib
import sys
import types
import unittest
from unittest import mock

from tests.test_baseline import import_isolated_module


ROOT = pathlib.Path(__file__).resolve().parents[1]


class RecoveryEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        missing_lock_dependency = "readerwriterlock" not in sys.modules
        if missing_lock_dependency:
            try:
                import readerwriterlock  # noqa: F401
                missing_lock_dependency = False
            except ImportError:
                pass
        dependency_shim = mock.patch.dict(
            sys.modules,
            {"readerwriterlock": types.SimpleNamespace(rwlock=types.SimpleNamespace(RWLockFair=lambda: None))},
        ) if missing_lock_dependency else mock.patch.dict(sys.modules, {})

        with dependency_shim:
            for relative_path in (
                "src/order_service/order_service.py",
                "src_paxos/order_service/order_service.py",
            ):
                source_path = ROOT / relative_path
                cls.modules.append(
                    (relative_path, import_isolated_module(
                        "recovery_order_service",
                        source_path,
                        import_path=source_path.parent,
                    ))
                )

    def configure(self, module, urls, leader_id):
        module.config["ORDER_REPLICA_URLS"] = ",".join(urls)
        module.config["LEADER_REPLICA_ID"] = leader_id

    def test_loopback_and_arbitrary_dns_endpoint_is_selected_by_reported_id(self):
        urls = ["http://localhost:6175", "http://db.internal:6175", "http://replica-c:6175"]
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module, urls, 2)
                with mock.patch.object(
                    module,
                    "send_msg_to_socket",
                    side_effect=[{"data": {"id": 0}}, {"data": {"id": 2}}],
                ) as send:
                    self.assertEqual(module.get_leader_url_from_id(), urls[1])

                self.assertEqual([call.args[0] for call in send.call_args_list], urls[:2])
                self.assertTrue(all(call.args[1] == "ping:{}" for call in send.call_args_list))

    def test_unavailable_and_missing_id_replies_are_skipped(self):
        urls = ["http://down:6175", "http://no-id:6175", "http://empty-data:6175", "http://leader:6175"]
        replies = [
            {"error": "connection refused"},
            {},
            {"data": {}},
            {"data": {"id": 4}},
        ]
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module, urls, 4)
                with mock.patch.object(module, "send_msg_to_socket", side_effect=replies) as send:
                    self.assertEqual(module.get_leader_url_from_id(), urls[3])
                self.assertEqual(send.call_count, len(urls))

    def test_absent_leader_returns_empty_string(self):
        urls = ["http://replica-a:6175", "http://replica-b:6175"]
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module, urls, 9)
                with mock.patch.object(
                    module,
                    "send_msg_to_socket",
                    side_effect=[{"data": {"id": 1}}, {"data": {"id": 2}}],
                ):
                    self.assertEqual(module.get_leader_url_from_id(), "")

    def test_hostname_suffix_cannot_override_the_reported_replica_id(self):
        urls = ["http://replica-7.internal:6175", "http://orders-blue.internal:6175"]
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module, urls, 7)
                with mock.patch.object(
                    module,
                    "send_msg_to_socket",
                    side_effect=[{"data": {"id": 3}}, {"data": {"id": 7}}],
                ) as send:
                    self.assertEqual(module.get_leader_url_from_id(), urls[1])
                self.assertEqual(send.call_count, 2)


if __name__ == "__main__":
    unittest.main()
