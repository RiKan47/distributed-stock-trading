"""Tests for durable local inventory and idempotent trade operations."""

import concurrent.futures
import pathlib
import sqlite3
import tempfile
import threading
import unittest

from shared.ledger import TradeLedger


class TradeLedgerTests(unittest.TestCase):
    def test_memory_database_cannot_be_used_as_a_durable_ledger(self):
        with self.assertRaises(ValueError):
            TradeLedger(":memory:", {})

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = pathlib.Path(self.temp_dir.name) / "ledger.sqlite3"
        self.stocks = {
            "ACME": {"name": "ACME", "price": 12.5, "quantity": 20},
            "BETA": {"name": "BETA", "price": 4, "quantity": 7},
        }
        self.ledger = TradeLedger(self.database_path, self.stocks)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_same_key_concurrently_mutates_once_and_returns_stable_result(self):
        workers = 8
        start = threading.Barrier(workers)

        def submit_trade(_):
            start.wait(timeout=3)
            return self.ledger.trade("request-shared", "ACME", "buy", 3)

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            responses = list(executor.map(submit_trade, range(workers)))

        self.assertTrue(all(response == responses[0] for response in responses))
        self.assertEqual(responses[0]["data"]["transaction_number"], 0)
        self.assertEqual(self.ledger.lookup("ACME")["quantity"], 17)
        self.assertEqual(len(self.ledger.orders_since(-1)), 1)

    def test_independent_concurrent_trades_have_unique_ids_and_consistent_stock(self):
        workers = 8
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            responses = list(
                executor.map(
                    lambda index: self.ledger.trade(f"request-{index}", "ACME", "buy", 1),
                    range(workers),
                )
            )

        transaction_numbers = sorted(response["data"]["transaction_number"] for response in responses)
        resulting_quantities = sorted(response["data"]["new_quantity"] for response in responses)
        self.assertEqual(transaction_numbers, list(range(workers)))
        self.assertEqual(resulting_quantities, list(range(12, 20)))
        self.assertEqual(self.ledger.lookup("ACME")["quantity"], 12)

    def test_key_conflict_precedes_stock_validation_and_changes_nothing(self):
        original = self.ledger.trade("same-key", "ACME", "buy", 1)
        before = self.ledger.lookup("ACME")

        conflict = self.ledger.trade("same-key", "ACME", "buy", 999)

        self.assertEqual(conflict["error"]["code"], 409)
        self.assertEqual(self.ledger.lookup("ACME"), before)
        self.assertEqual(self.ledger.get_order(0)["request_id"], "same-key")
        self.assertEqual(original["data"]["transaction_number"], 0)

    def test_failed_trade_insert_rolls_back_inventory_change(self):
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                """CREATE TRIGGER reject_trade BEFORE INSERT ON trades
                   BEGIN SELECT RAISE(ABORT, 'injected insert failure'); END"""
            )
            connection.commit()
        finally:
            connection.close()

        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected insert failure"):
            self.ledger.trade("rollback-key", "ACME", "buy", 4)

        self.assertEqual(self.ledger.lookup("ACME")["quantity"], 20)
        self.assertEqual(self.ledger.orders_since(-1), [])

    def test_restart_preserves_inventory_and_idempotent_result(self):
        first = self.ledger.trade("persistent-key", "ACME", "sell", 2)
        reopened = TradeLedger(
            self.database_path,
            {"ACME": {"name": "ACME", "price": 999, "quantity": 999}},
        )

        self.assertEqual(reopened.lookup("ACME"), {"name": "ACME", "price": 12.5, "quantity": 22})
        self.assertEqual(reopened.trade("persistent-key", "ACME", "sell", 2), first)
        following = reopened.trade("next-key", "BETA", "buy", 1)
        self.assertEqual(following["data"]["transaction_number"], 1)

    def test_invalid_quantities_and_insufficient_stock_are_not_committed(self):
        for request_id, quantity in (
            ("zero", 0),
            ("negative", -1),
            ("bool", True),
            ("float", 1.0),
        ):
            with self.subTest(quantity=quantity):
                response = self.ledger.trade(request_id, "ACME", "buy", quantity)
                self.assertEqual(response["error"]["code"], 422)

        insufficient = self.ledger.trade("insufficient", "ACME", "buy", 21)
        self.assertEqual(insufficient["error"]["code"], 422)
        self.assertEqual(self.ledger.lookup("ACME")["quantity"], 20)
        self.assertEqual(self.ledger.orders_since(-1), [])

        corrected = self.ledger.trade("zero", "ACME", "buy", 1)
        self.assertEqual(corrected["data"]["transaction_number"], 0)

    def test_lookup_missing_stock_and_unknown_stock_trade(self):
        self.assertIsNone(self.ledger.lookup("MISSING"))
        missing = self.ledger.trade("unknown", "MISSING", "buy", 1)
        self.assertEqual(missing["error"]["code"], 404)

    def test_request_id_must_be_ascii_token_within_byte_limit(self):
        for request_id in ("", "has space", "é", "a" * 129):
            with self.subTest(request_id=request_id[:12]):
                response = self.ledger.trade(request_id, "ACME", "buy", 1)
                self.assertEqual(response["error"]["code"], 400)

    def test_get_order_and_ascending_paging(self):
        for index in range(5):
            response = self.ledger.trade(f"page-{index}", "ACME", "sell", 1)
            self.assertEqual(response["data"]["transaction_number"], index)

        first_page = self.ledger.orders_since(-1, limit=2)
        second_page = self.ledger.orders_since(first_page[-1]["transaction_number"], limit=2)
        final_page = self.ledger.orders_since(second_page[-1]["transaction_number"], limit=2)
        self.assertEqual([row["transaction_number"] for row in first_page], [0, 1])
        self.assertEqual([row["transaction_number"] for row in second_page], [2, 3])
        self.assertEqual([row["transaction_number"] for row in final_page], [4])
        self.assertEqual(
            self.ledger.get_order(3),
            {"number": 3, "name": "ACME", "type": "sell", "quantity": 1, "request_id": "page-3"},
        )
        self.assertIsNone(self.ledger.get_order(99))
        for invalid_limit in (0, -1, 101, True, 1.5):
            with self.subTest(limit=invalid_limit):
                with self.assertRaises(ValueError):
                    self.ledger.orders_since(-1, invalid_limit)


if __name__ == "__main__":
    unittest.main()
