#!/usr/bin/env python3
"""Run an isolated stock-trading cluster and explain its observed behavior."""

import argparse
import csv
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]


def unused_ports(count):
    reservations = []
    try:
        for _ in range(count):
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            reservations.append(sock)
        return [sock.getsockname()[1] for sock in reservations]
    finally:
        for sock in reservations:
            sock.close()


def wait_for(description, condition, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise RuntimeError(f"timed out waiting for {description}")


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return True
    except OSError:
        return False


def request(port, method, path, body=None, request_id=None, expected_status=200):
    payload = json.dumps(body).encode() if body is not None else b""
    key = f"Idempotency-Key: {request_id or uuid.uuid4()}\r\n" if method == "POST" else ""
    headers = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n{key}\r\n".encode()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        sock.sendall(headers + payload)
        reader = sock.makefile("rb")
        status = int(reader.readline().split()[1])
        length = None
        while line := reader.readline():
            if line == b"\r\n":
                break
            name, value = line.split(b":", 1)
            if name.lower() == b"content-length":
                length = int(value)
        if length is None:
            raise RuntimeError("response omitted Content-Length")
        result = json.loads(reader.read(length))
        if status != expected_status:
            raise RuntimeError(f"{method} {path}: {status}, {result}")
        return result["data"] if status == 200 else result


class Cluster:
    def __init__(self, directory, paxos=False):
        self.directory = pathlib.Path(directory)
        self.source = ROOT / ("src_paxos" if paxos else "src")
        self.frontend, self.catalog, *self.orders = unused_ports(5)
        self.processes = {}
        self.logs = []
        urls = ",".join(f"http://127.0.0.1:{port}" for port in self.orders)
        self.environment = {
            **os.environ, "HOST": "127.0.0.1",
            "FRONTEND_SERVICE_HOST": "127.0.0.1", "FRONTEND_SERVICE_PORT": str(self.frontend),
            "CATALOG_SERVICE_HOST": "127.0.0.1", "CATALOG_SERVICE_PORT": str(self.catalog),
            "ORDER_REPLICA_URLS": urls, "FRONTEND_SERVICE_USE_CACHE": "True",
            "FRONTEND_SERVICE_CACHE_SIZE": "2", "CATALOG_FILE": str(self.directory / "catalog.csv"),
            "ORDER_SERVICE_USE_PAXOS": str(paxos),
        }

    def start(self, name, source, extra=None):
        log = (self.directory / f"{name}-{len(self.logs)}.log").open("w")
        self.logs.append(log)
        self.processes[name] = subprocess.Popen(
            [sys.executable, "-u", str(self.source / source)],
            env={**self.environment, **(extra or {})}, cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT,
        )

    def start_order(self, replica, script=None, extra=None):
        self.start(f"order{replica}", script or "order_service/order_service.py", {
            "ORDER_SERVICE_ID": str(replica), "ORDER_SERVICE_PORT": str(self.orders[replica-1]),
            "ORDER_LOG_FILE": str(self.directory / f"orders{replica}.csv"),
            **(extra or {}),
        })

    def stop(self, name):
        process = self.processes.pop(name, None)
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)

    def __enter__(self):
        try:
            self.start("catalog", "catalog_service/catalog_service.py")
            wait_for("catalog", lambda: listening(self.catalog))
            for replica in range(1, 4):
                self.start_order(replica)
                wait_for(f"order{replica}", lambda r=replica: listening(self.orders[r-1]))
            self.start("frontend", "frontend_service/frontend_service.py")
            wait_for("frontend", lambda: listening(self.frontend))
            return self
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise

    def __exit__(self, kind, error, traceback):
        for name in list(self.processes):
            self.stop(name)
        for log in self.logs:
            log.close()
        if error:
            for path in self.directory.glob("*.log"):
                print(f"\n{path.name}:\n{path.read_text()[-4000:]}", file=sys.stderr)

    def rows(self, replica):
        with (self.directory / f"orders{replica}.csv").open() as stream:
            return list(csv.DictReader(stream))


def demonstrate(cluster):
    port = cluster.frontend
    print("DISTRIBUTED STOCK TRADING - isolated local walkthrough")
    print("\n1. The frontend chooses the highest responding order replica")
    assert request(port, "GET", "/order_leader")["id"] == 3
    print("  Leader: order3 (frontend-coordinated selection, not Raft).")

    print("\n2. Lookup, buy, and catalog-triggered cache invalidation")
    initial = request(port, "GET", "/stocks/GameStart")
    assert initial["quantity"] == 1000
    assert request(port, "GET", "/stocks/GameStart") == initial
    order = request(port, "POST", "/orders", {"name": "GameStart", "quantity": 2, "type": "buy"})
    number = order["transaction_number"]
    wait_for("order log", lambda: bool(cluster.rows(3)))
    assert int(request(port, "GET", f"/orders/{number}")["quantity"]) == 2
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 998
    print("  Buy order recorded; repeated lookup observes quantity 998.")

    print("\n3. Inspect the three persistent order logs")
    wait_for("replication", lambda: all(len(cluster.rows(r)) == 1 for r in range(1, 4)))
    assert cluster.rows(1) == cluster.rows(2) == cluster.rows(3)
    print("  The serial demo order appears in all three CSV logs.")

    print("\n4. Stop the leader, trade through its replacement, and recover")
    cluster.stop("order3")
    request(port, "POST", "/orders", {"name": "GameStart", "quantity": 1, "type": "sell"})
    assert request(port, "GET", "/order_leader")["id"] == 2
    wait_for("remaining replicas", lambda: len(cluster.rows(1)) == len(cluster.rows(2)) == 2)
    cluster.start_order(3)
    wait_for("recovered order3", lambda: listening(cluster.orders[2]))
    wait_for("missed-order recovery", lambda: len(cluster.rows(3)) == 2)
    assert cluster.rows(1) == cluster.rows(2) == cluster.rows(3)
    assert request(port, "GET", "/stocks/GameStart")["quantity"] == 999
    print("  Leader changed to order2; order3 fetched its missed order on restart.")
    print("\nWalkthrough passed. This serial scenario is not a partition-safety or zero-loss proof.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paxos", action="store_true", help="run the original experimental Paxos-style variant")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="stock-trading-") as directory:
        with Cluster(directory, args.paxos) as cluster:
            demonstrate(cluster)


if __name__ == "__main__":
    main()
