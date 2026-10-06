"""Tests for bounded frontend retry behavior after order-service failures."""

import json
import pathlib
import unittest
from unittest import mock

from shared.rpc import RPCError
from tests.test_baseline import import_isolated_module


ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND_COPIES = (
    "src/frontend_service/frontend_service.py",
    "src_paxos/frontend_service/frontend_service.py",
)


class FrontendOrderFailoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        for relative_path in FRONTEND_COPIES:
            source_path = ROOT / relative_path
            cls.modules.append(
                (relative_path, import_isolated_module(
                    "frontend_service",
                    source_path,
                    import_path=source_path.parent,
                ))
            )

    @staticmethod
    def configure(module):
        module.order_replicas_metadata["ENDPOINT"] = ("order-a.internal", 6175)
        module.order_replicas_metadata["CURRENT_LEADER"] = 1

    @staticmethod
    def message(action):
        return f'{action}:{{"name":"ACME","quantity":2}}'

    @staticmethod
    def response(result):
        return json.loads(result)

    def test_ambiguous_buy_and_sell_return_503_without_election_or_replay(self):
        for source, module in self.modules:
            for action in ("buy", "sell"):
                with self.subTest(source=source, action=action):
                    self.configure(module)
                    with mock.patch.object(
                        module,
                        "rpc_call",
                        side_effect=RPCError("reply lost", may_have_been_sent=True),
                    ) as rpc, mock.patch.object(module, "elect_new_leader") as election:
                        result = self.response(module.handle_order_service(self.message(action)))

                    self.assertEqual(result["error"]["code"], 503)
                    self.assertIn("outcome unknown", result["error"]["message"])
                    self.assertEqual(rpc.call_count, 1)
                    election.assert_not_called()

    def test_read_failure_may_elect_and_retry_once(self):
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module)

                def elect():
                    module.order_replicas_metadata["ENDPOINT"] = ("order-b.internal", 6175)
                    return 2

                with mock.patch.object(
                    module,
                    "rpc_call",
                    side_effect=[RPCError("lost reply", True), {"data": {"number": "8"}}],
                ) as rpc, mock.patch.object(module, "elect_new_leader", side_effect=elect) as election:
                    result = self.response(module.handle_order_service(self.message("get_order")))

                self.assertEqual(result, {"data": {"number": "8"}})
                self.assertEqual([call.args[0] for call in rpc.call_args_list], [
                    ("order-a.internal", 6175),
                    ("order-b.internal", 6175),
                ])
                self.assertEqual(rpc.call_count, 2)
                election.assert_called_once_with()

    def test_failed_connect_allows_one_write_retry(self):
        for source, module in self.modules:
            for action in ("buy", "sell"):
                with self.subTest(source=source, action=action):
                    self.configure(module)

                    def elect():
                        module.order_replicas_metadata["ENDPOINT"] = ("order-b.internal", 6175)
                        return 2

                    with mock.patch.object(
                        module,
                        "rpc_call",
                        side_effect=[RPCError("connect refused", False), {"data": {"transaction_number": 9}}],
                    ) as rpc, mock.patch.object(module, "elect_new_leader", side_effect=elect) as election:
                        result = self.response(module.handle_order_service(self.message(action)))

                    self.assertEqual(result, {"data": {"transaction_number": 9}})
                    self.assertEqual(rpc.call_count, 2)
                    election.assert_called_once_with()

    def test_all_unavailable_returns_503_after_bounded_attempts(self):
        for source, module in self.modules:
            with self.subTest(source=source):
                self.configure(module)
                with mock.patch.object(
                    module,
                    "rpc_call",
                    side_effect=RPCError("connection refused", False),
                ) as rpc, mock.patch.object(module, "elect_new_leader") as election:
                    result = self.response(module.handle_order_service(self.message("get_order")))

                self.assertEqual(result["error"]["code"], 503)
                self.assertEqual(rpc.call_count, 2)
                election.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
