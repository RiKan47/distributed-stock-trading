#!/usr/bin/env python3
"""Show replay, conflicting keys, a post-commit crash, and restart persistence."""
import pathlib
import tempfile

from walkthrough import Cluster, ROOT, listening, request, wait_for


def demonstrate(cluster):
    port = cluster.frontend
    body = {"name": "GameStart", "quantity": 1, "type": "buy"}
    key = "durability-demo-intent"
    marker = cluster.directory / "fault-marker.txt"
    print("DURABLE TRADES - inventory and request identity share one commit")
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 1000
    cluster.stop("order3")
    cluster.start_order(3, script=ROOT / "scripts/fault_order.py", extra={"FAULT_MARKER": str(marker)})
    wait_for("fault-injected order3", lambda: listening(cluster.orders[2]))

    failed = request(port, "POST", "/orders", body, request_id=key, expected_status=503)
    assert "unknown" in failed["error"]["message"].lower()
    wait_for("post-commit crash marker", marker.exists)
    assert cluster.rows(3) == []
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 999
    print("  Order3 crashed after the SQLite commit and before its CSV projection.")
    print("  Client received HTTP 503; inventory is 999 and the durable order exists.")

    committed = request(port, "POST", "/orders", body, request_id=key)
    assert committed["transaction_number"] == 0
    assert committed["request_id"] == key
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 999
    replayed = request(port, "POST", "/orders", body, request_id=key)
    assert replayed == committed
    assert len(cluster.rows(2)) == 1
    print("  Retry through order2 returned order 0; another replay changed no inventory.")

    request(port, "POST", "/orders", {**body, "quantity": 2}, request_id=key, expected_status=409)
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 999
    print("  Reusing the key for a different quantity returned HTTP 409.")

    cluster.stop("catalog")
    cluster.start("catalog", "catalog_service/catalog_service.py")
    wait_for("restarted catalog", lambda: listening(cluster.catalog))
    assert request(port, "POST", "/orders", body, request_id=key) == committed
    assert request(port, "GET", "/orders/0")["request_id"] == key
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 999
    print("  Catalog restart preserved inventory, the request key, and its original result.")

    cluster.stop("order3")
    cluster.start_order(3)
    wait_for("restarted order3", lambda: listening(cluster.orders[2]))
    wait_for("projection recovery", lambda: len(cluster.rows(3)) == 1)
    assert cluster.rows(1) == cluster.rows(2) == cluster.rows(3)
    print("  Restarted order3 rebuilt its missing projection from the authoritative ledger.")
    print("Durability demo passed. The catalog is a single authority, not a consensus cluster.")


def main():
    with tempfile.TemporaryDirectory(prefix="stock-durability-") as directory:
        with Cluster(directory) as cluster:
            demonstrate(cluster)


if __name__ == "__main__":
    main()
