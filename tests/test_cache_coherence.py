"""Integration tests for frontend stock-cache expiry and invalidation races."""

import json
import pathlib
import socket
import threading
import unittest
from unittest import mock

from tests.test_baseline import import_isolated_module


ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND_PATH = ROOT / "src/frontend_service/frontend_service.py"


class FrontendCacheCoherenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = import_isolated_module(
            "active_frontend_service",
            FRONTEND_PATH,
            import_path=FRONTEND_PATH.parent,
        )

    def setUp(self):
        self.module.stock_cache = self.module.LRU(2)
        self.module.cache_generations.clear()
        self.module.config.update(
            USE_CACHE=True,
            CONNECTION_TIMEOUT_IN_SECS=10,
        )

    def start_http_handler(self, method, path):
        client, server = socket.socketpair()
        client.settimeout(3)
        server.settimeout(3)
        worker = threading.Thread(
            target=self.module.handle_client,
            args=(server, ("local", 0)),
            daemon=True,
        )
        worker.start()
        body = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode("ascii")
        client.sendall(body)
        client.shutdown(socket.SHUT_WR)
        return client, worker

    @staticmethod
    def receive_response(client, worker):
        chunks = []
        while True:
            chunk = client.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
        client.close()
        worker.join(timeout=3)
        if worker.is_alive():
            raise AssertionError("HTTP handler did not finish before its deadline")
        wire = b"".join(chunks)
        header, body = wire.split(b"\r\n\r\n", 1)
        status = int(header.split(b" ", 2)[1])
        return status, json.loads(body)

    def get_stock(self):
        client, worker = self.start_http_handler("GET", "/stocks/GameStart")
        return self.receive_response(client, worker)

    def test_expired_cached_stock_triggers_catalog_lookup(self):
        stale = json.dumps({"data": {"name": "GameStart", "price": 10, "quantity": 1}})
        fresh = {"data": {"name": "GameStart", "price": 10, "quantity": 9}}
        expired_at = self.module.time.monotonic() - self.module.CACHE_TTL_SECONDS - 1
        self.module.stock_cache.add_to_cache("GameStart", (stale, expired_at))

        with mock.patch.object(self.module, "call_catalog_service", return_value=json.dumps(fresh)) as lookup:
            status, result = self.get_stock()

        self.assertEqual(status, 200)
        self.assertEqual(result, fresh)
        lookup.assert_called_once_with("GameStart")

    def test_invalidation_during_catalog_lookup_prevents_stale_reinsertion(self):
        entered_lookup = threading.Event()
        release_lookup = threading.Event()
        old_result = {"data": {"name": "GameStart", "price": 10, "quantity": 1}}
        new_result = {"data": {"name": "GameStart", "price": 10, "quantity": 7}}
        lookup_count = 0

        def catalog_lookup(stock_name):
            nonlocal lookup_count
            self.assertEqual(stock_name, "GameStart")
            lookup_count += 1
            if lookup_count == 1:
                entered_lookup.set()
                if not release_lookup.wait(timeout=3):
                    raise AssertionError("test did not release the delayed catalog reply")
                return json.dumps(old_result)
            return json.dumps(new_result)

        get_client = None
        invalidate_client = None
        with mock.patch.object(self.module, "call_catalog_service", side_effect=catalog_lookup) as lookup:
            try:
                get_client, get_worker = self.start_http_handler("GET", "/stocks/GameStart")
                self.assertTrue(entered_lookup.wait(timeout=3), "GET never reached the catalog lookup")

                invalidate_client, invalidate_worker = self.start_http_handler(
                    "DELETE", "/invalidate/GameStart"
                )
                invalidate_status, invalidate_result = self.receive_response(
                    invalidate_client, invalidate_worker
                )
                invalidate_client = None
                self.assertEqual(invalidate_status, 200)
                self.assertEqual(invalidate_result["data"], "invalidate request complete")

                release_lookup.set()
                first_status, first_result = self.receive_response(get_client, get_worker)
                get_client = None
                self.assertEqual(first_status, 200)
                self.assertEqual(first_result["data"]["quantity"], 1)

                second_status, second_result = self.get_stock()
                self.assertEqual(second_status, 200)
                self.assertEqual(second_result["data"]["quantity"], 7)
                self.assertEqual(lookup.call_count, 2)
            finally:
                release_lookup.set()
                if get_client is not None:
                    get_client.close()
                if invalidate_client is not None:
                    invalidate_client.close()


if __name__ == "__main__":
    unittest.main()
