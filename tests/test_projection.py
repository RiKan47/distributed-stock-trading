"""Tests for the order service's durable CSV projection of catalog trades."""

import csv
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from tests.test_baseline import import_isolated_module


ROOT = pathlib.Path(__file__).resolve().parents[1]
ORDER_SERVICE_PATH = ROOT / "src/order_service/order_service.py"


class OrderProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = import_isolated_module(
            "active_order_service",
            ORDER_SERVICE_PATH,
            import_path=ORDER_SERVICE_PATH.parent,
        )

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_path = pathlib.Path(self.temp_dir.name) / "nested" / "orders.csv"
        self.module.config.update(
            ORDER_LOG_FILE=str(self.log_path),
            REPLICA_ID=0,
            LEADER_REPLICA_ID=1,
            ORDER_REPLICA_URLS="",
        )
        self.module.transaction_counter = -1
        self.module.order_ids_cache = self.module.LRU(20)
        self.module.init_order_log()

    def tearDown(self):
        self.temp_dir.cleanup()

    def rows(self):
        with self.log_path.open(newline="") as stream:
            return list(csv.DictReader(stream))

    def test_persisted_transaction_id_deduplicates_after_cache_is_cleared(self):
        row = [7, "ACME", "buy", 3]
        self.module.log_order_to_file(*row)
        self.module.order_ids_cache = self.module.LRU(20)

        self.module.log_order_to_file(*row)

        self.assertEqual(self.rows(), [{
            "transaction_number": "7",
            "name": "ACME",
            "type": "buy",
            "quantity": "3",
        }])

    def test_failed_replication_append_can_be_retried(self):
        row = [7, "ACME", "buy", 3]
        with mock.patch.object(self.module, "log_order_to_file", side_effect=OSError("disk unavailable")):
            self.assertEqual(self.module.add_order({"row": row}), {"data": "failure"})
        self.assertEqual(self.module.add_order({"row": row}), {"data": "success"})
        self.assertEqual(len(self.rows()), 1)

    def test_conflicting_row_with_existing_id_is_rejected_without_file_change(self):
        self.module.log_order_to_file(4, "ACME", "buy", 3)
        before = self.log_path.read_bytes()

        with self.assertRaisesRegex(ValueError, "conflicting order number"):
            self.module.log_order_to_file(4, "BETA", "sell", 1)

        self.assertEqual(self.log_path.read_bytes(), before)

    def test_malformed_header_is_rejected_without_overwriting_existing_file(self):
        original = b"wrong,header\nkeep,this\n"
        self.log_path.write_bytes(original)

        with self.assertRaisesRegex(ValueError, "invalid header"):
            self.module.init_order_log()

        self.assertEqual(self.log_path.read_bytes(), original)

    def test_recovery_starts_before_highest_local_id_and_repairs_hole(self):
        self.module.log_order_to_file(1, "BETA", "sell", 2)
        catalog_rows = [
            {"transaction_number": 0, "name": "ACME", "type": "buy", "quantity": 1},
            {"transaction_number": 1, "name": "BETA", "type": "sell", "quantity": 2},
        ]

        with mock.patch.object(
            self.module,
            "rpc_call",
            return_value={"data": {"rows": catalog_rows}},
        ) as rpc:
            result = self.module.recover_from_crash(txn_num=1)

        self.assertEqual(result, {"data": "projection recovered"})
        rpc.assert_called_once_with(
            (self.module.config["CATALOG_SERVICE_HOST"], self.module.config["CATALOG_SERVICE_PORT"]),
            "orders_since",
            {"after": -1},
        )
        self.assertEqual([int(row["transaction_number"]) for row in self.rows()], [1, 0])
        self.assertEqual(len(self.rows()), 2)

    def test_committed_catalog_trade_with_projection_failure_returns_pending_503(self):
        committed = {
            "data": {
                "transaction_number": 11,
                "request_id": "req-11",
                "name": "ACME",
                "type": "buy",
                "quantity": 2,
                "new_quantity": 8,
            }
        }
        with mock.patch.object(self.module, "rpc_call", return_value=committed) as rpc, mock.patch.object(
            self.module,
            "log_order_to_file",
            side_effect=OSError("projection disk unavailable"),
        ) as project:
            result = self.module.handle_buy_order(
                {"request_id": "req-11", "name": "ACME", "quantity": 2}
            )

        self.assertEqual(result["error"]["code"], 503)
        self.assertIn("Trade committed", result["error"]["message"])
        self.assertIn("projection pending", result["error"]["message"])
        rpc.assert_called_once()
        project.assert_called_once_with(11, "ACME", "buy", 2)


if __name__ == "__main__":
    unittest.main()
