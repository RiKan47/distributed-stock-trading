"""Baseline behavior and focused audit observations for the original demo."""

import importlib.util
import json
import pathlib
import queue
import sys
import types
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]


def import_isolated_module(module_name, source_path, import_path=None):
    """Import a source file under a unique name, restoring temporary import state."""
    source_path = pathlib.Path(source_path)
    unique_name = f"_baseline_{module_name}_{abs(hash(source_path))}"
    old_path = list(sys.path)
    old_cached_lru = sys.modules.pop("lru_cache", None) if import_path else None
    if import_path:
        sys.path.insert(0, str(import_path))
    try:
        spec = importlib.util.spec_from_file_location(unique_name, source_path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[unique_name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = old_path
        if import_path:
            sys.modules.pop("lru_cache", None)
            if old_cached_lru is not None:
                sys.modules["lru_cache"] = old_cached_lru


class OriginalLRUBaselineTests(unittest.TestCase):
    """Exercise all checked-in original LRU copies without module-name collisions."""

    @classmethod
    def setUpClass(cls):
        service_dirs = (
            ROOT / "src/order_service",
            ROOT / "src/frontend_service",
            ROOT / "src_paxos/order_service",
            ROOT / "src_paxos/frontend_service",
        )
        cls.caches = [
            (path.parent.relative_to(ROOT).as_posix(), import_isolated_module("lru", path).LRU)
            for service_dir in service_dirs
            for path in [service_dir / "lru_cache.py"]
        ]

    def test_eviction_removes_least_recently_used_entry_after_refresh(self):
        for source, lru_type in self.caches:
            with self.subTest(source=source):
                cache = lru_type(2)
                cache.add_to_cache("a", "A")
                cache.add_to_cache("b", "B")
                self.assertEqual(cache.look_up("a"), "A")  # refresh a; b is now oldest
                cache.add_to_cache("c", "C")
                self.assertIsNone(cache.look_up("b"))
                self.assertEqual(cache.look_up("a"), "A")
                self.assertEqual(cache.look_up("c"), "C")

    def test_lookup_refreshes_recency_before_the_next_eviction(self):
        for source, lru_type in self.caches:
            with self.subTest(source=source):
                cache = lru_type(2)
                cache.add_to_cache("first", 1)
                cache.add_to_cache("second", 2)
                cache.look_up("first")
                cache.add_to_cache("third", 3)
                self.assertIsNone(cache.look_up("second"))
                self.assertEqual(cache.look_up("first"), 1)

    def test_invalidation_removes_entry_and_allows_it_to_be_added_again(self):
        for source, lru_type in self.caches:
            with self.subTest(source=source):
                cache = lru_type(2)
                cache.add_to_cache("key", "old")
                cache.invalidate("key")
                self.assertIsNone(cache.look_up("key"))
                cache.add_to_cache("key", "new")
                self.assertEqual(cache.look_up("key"), "new")


class ExperimentalPaxosAuditTests(unittest.TestCase):
    """Record observed limitations; these are not tests of correct Paxos."""

    @classmethod
    def setUpClass(cls):
        order_service_dir = ROOT / "src_paxos/order_service"
        # The original module is safe to import (its server startup is main-guarded).
        # readerwriterlock is only needed by request handlers, so provide the minimal
        # unused import shim when the optional runtime dependency is not installed.
        missing_lock_dependency = "readerwriterlock" not in sys.modules
        if missing_lock_dependency:
            try:
                import readerwriterlock  # noqa: F401
                missing_lock_dependency = False
            except ImportError:
                pass
        patcher = None
        if missing_lock_dependency:
            rwlock = types.SimpleNamespace(RWLockFair=lambda: None)
            patcher = mock.patch.dict(sys.modules, {"readerwriterlock": types.SimpleNamespace(rwlock=rwlock)})
            patcher.start()
        try:
            cls.module = import_isolated_module(
                "paxos_order_service",
                order_service_dir / "order_service.py",
                import_path=order_service_dir,
            )
        finally:
            if patcher:
                patcher.stop()

    def setUp(self):
        self.module.paxos_data.update(curr_proposal_id=-1, accepted_id=-1, accepted_value=None)
        self.module.config.update(
            REPLICA_ID=0,
            LEADER_REPLICA_ID=0,
            ORDER_REPLICA_URLS="http://replica1:6175,http://replica2:6175,http://replica3:6175",
            USE_PAXOS=True,
        )
        self.module.transaction_counter = -1
        self.module.txn_queue = queue.Queue()

    def test_prepare_does_not_carry_forward_an_existing_accepted_value(self):
        """Observed limitation: run_paxos ignores accepted values in prepare replies."""
        requested = [12, "ACME", "buy", 4]
        earlier_accepted = [7, "WIDGET", "sell", 2]
        accept_values = []

        def reply(url, message):
            action, raw_data = message.split(":", 1)
            data = json.loads(raw_data)
            if action == "paxos_prepare":
                return {
                    "prepared": True,
                    "accepted_id": 41,
                    "accepted_value": earlier_accepted,
                }
            if action == "paxos_accept":
                accept_values.append(data["value"])
                return {"accepted": True}
            return {"status": "applied"}

        with mock.patch.object(self.module, "send_msg_to_socket", side_effect=reply):
            self.module.run_paxos(requested)

        self.assertEqual(accept_values, [requested] * 3)

    def test_transaction_number_is_returned_while_consensus_queue_is_pending(self):
        """Observed limitation: API-side enqueue returns before a worker runs consensus."""
        transaction_number = self.module.log_buy_sell_order("ACME", "buy", 4)

        self.assertEqual(transaction_number, 0)
        self.assertEqual(self.module.txn_queue.qsize(), 1)
        with self.module.txn_queue.mutex:
            self.assertEqual(list(self.module.txn_queue.queue), [[0, "ACME", "buy", 4]])

    def test_run_paxos_returns_after_ignored_learn_failures(self):
        """Observed limitation: failed learn replies do not change the success path."""
        actions = []

        def reply(url, message):
            action = message.split(":", 1)[0]
            actions.append(action)
            if action == "paxos_prepare":
                return {"prepared": True}
            if action == "paxos_accept":
                return {"accepted": True}
            return {"error": "replica did not apply learned value"}

        with mock.patch.object(self.module, "send_msg_to_socket", side_effect=reply):
            result = self.module.run_paxos([20, "ACME", "sell", 1])

        self.assertIsNone(result)
        self.assertEqual(actions.count("paxos_learn"), 3)


if __name__ == "__main__":
    unittest.main()
