#!/usr/bin/env python3
"""Exercise fragmented HTTP, pipelining, compact JSON, and a complete outage."""
import http.client
import json
import socket
import tempfile
import time

from walkthrough import Cluster


def reply(reader):
    status = int(reader.readline().split()[1])
    length = None
    while line := reader.readline():
        if line == b"\r\n":
            break
        name, value = line.split(b":", 1)
        if name.lower() == b"content-length":
            length = int(value)
    assert length is not None
    return status, json.loads(reader.read(length))


def demonstrate(cluster):
    print("TRADING PROTOCOL - real TCP request boundaries")
    body = json.dumps({"name": "GameStart", "quantity": 1, "type": "buy", "note": "x" * 2048}, separators=(",", ":")).encode()
    with socket.create_connection(("127.0.0.1", cluster.frontend), timeout=10) as sock:
        headers = f"POST /orders HTTP/1.1\r\nHost: localhost\r\nIdempotency-Key: protocol-demo\r\nContent-Length: {len(body)}\r\n\r\n".encode()
        sock.sendall(headers[:15])
        time.sleep(0.02)
        sock.sendall(headers[15:])
        time.sleep(0.02)
        sock.sendall(body[:1024])
        time.sleep(0.02)
        sock.sendall(body[1024:])
        reader = sock.makefile("rb")
        status, data = reply(reader)
        assert status == 200 and data["data"]["transaction_number"] == 0
        print("  Fragmented headers and a >2KiB compact JSON body: accepted.")
        sock.sendall(b"GET /stocks/GameStart HTTP/1.1\r\nHost: localhost\r\n\r\nGET /stocks/AppleCo HTTP/1.1\r\nHost: localhost\r\n\r\n")
        first, second = reply(reader), reply(reader)
        assert first[0] == second[0] == 200
        assert first[1]["data"]["quantity"] == 999
        assert second[1]["data"]["name"] == "AppleCo"
        print("  Two pipelined lookups: two correctly framed responses.")
    with socket.create_connection(("127.0.0.1", cluster.frontend), timeout=5) as sock:
        sock.sendall(b"POST /orders HTTP/1.1\r\nHost: localhost\r\nContent-Length: 1048577\r\n\r\n")
        assert reply(sock.makefile("rb"))[0] == 413
        print("  Oversized declared body: rejected before receiving its payload.")
    for replica in range(1, 4):
        cluster.stop(f"order{replica}")
    started = time.monotonic()
    conn = http.client.HTTPConnection("127.0.0.1", cluster.frontend, timeout=10)
    try:
        conn.request("GET", "/orders/0")
        response = conn.getresponse()
        assert response.status == 503
        response.read()
        elapsed = time.monotonic() - started
        assert elapsed < 5
        print("  All order replicas stopped: bounded HTTP 503 response.")
    finally:
        conn.close()
    print("Protocol demo passed. Ambiguous writes are not automatically replayed.")


def main():
    with tempfile.TemporaryDirectory(prefix="stock-protocol-") as directory:
        with Cluster(directory) as cluster:
            demonstrate(cluster)


if __name__ == "__main__":
    main()
