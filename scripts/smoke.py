#!/usr/bin/env python3
"""Check a running local Compose application through its frontend."""
import argparse

from walkthrough import request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5001)
    args = parser.parse_args()
    initial = request(args.port, "GET", "/stocks/GameStart")
    order = request(args.port, "POST", "/orders", {"name": "GameStart", "type": "buy", "quantity": 1})
    number = order["transaction_number"]
    recorded = request(args.port, "GET", f"/orders/{number}")
    current = request(args.port, "GET", "/stocks/GameStart")
    assert int(recorded["quantity"]) == 1
    assert current["quantity"] == initial["quantity"] - 1
    print("Frontend lookup, trade, order retrieval, and cache invalidation passed.")


if __name__ == "__main__":
    main()
