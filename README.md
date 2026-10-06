# Distributed stock trading system

A small Python project for studying a stock catalog, order processing, caching, replication, and the limits of a hand-built consensus experiment. The repository preserves the original course implementation as a baseline and is being extended with a repeatable local learning path.

## Run the local walkthrough

The native walkthroughs launch the original Python services on temporary localhost ports and use only the standard library for the client and runner. The services themselves install the pinned packages in `requirements-dev.txt` (`requests` and `readerwriterlock`). No Docker or cloud account is needed:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python scripts/walkthrough.py
.venv/bin/python scripts/walkthrough.py --paxos
.venv/bin/python scripts/protocol_demo.py
```

The first command runs the leader-follower source in `src/`; `--paxos` runs the experimental variant in `src_paxos/`. Each walkthrough checks lookup, buy, cache invalidation, order retrieval, replication to three CSV logs, leader loss, a trade through the replacement, and recovery of the restarted replica. `protocol_demo.py` exercises fragmented and pipelined HTTP requests, size limits, and bounded failover; its output is in [protocol-demo-output.txt](docs/protocol-demo-output.txt). Use Python 3. Phase 02 is merged as tag `v0.2.0`.

For a containerized run of the original leader-follower services, use the local Compose file:

```bash
docker compose -f compose.yaml up --build -d --wait
curl http://127.0.0.1:5001/stocks/GameStart
docker compose -f compose.yaml down
```

The frontend is published on loopback port 5001. Order and catalog CSV files live in a named volume; `docker compose -f compose.yaml down -v` removes that volume and its data. Compose health checks only verify that service ports accept TCP connections. They do not establish consistency, quorum commit, or failure-safety guarantees. The older `docker-compose.yml` files are retained as historical setup material.

To smoke-check the running Compose stack through its HTTP API, run `.venv/bin/python scripts/smoke.py`. To start the experimental Paxos-style Compose variant alongside the same published port, stop the default stack first, then run `docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml up --build -d --wait`. It uses a separate Compose project and data volume; stop it with `docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml down`, adding `-v` only when you want to remove its data.

## Original application

The original system has a frontend, a catalog, and three order replicas. The frontend exposes HTTP endpoints, caches stock lookups in an in-memory LRU, and forwards order requests. Services communicate with raw TCP sockets. The catalog holds stock quantities in memory and in a CSV file; order replicas append order records to CSV logs. The leader-follower version replicates an order to followers and attempts to detect a failed leader and recover missed log entries.

The services now share bounded HTTP/1.x and action-plus-JSON TCP readers. HTTP reads handle fragmented and pipelined requests, cap request line, headers, and body sizes, and reject transfer encoding and duplicate content lengths. RPC readers incrementally assemble JSON messages up to 1 MiB with socket timeouts. Each service admits at most 100 client connections. These changes address framing and resource bounds; they do not add order durability or idempotency.

The frontend limits leader retry to two attempts and retries an order only when connection setup fails before sending. If a write may have reached a replica but no reply arrives, it returns HTTP 503 with `Order outcome unknown; write was not retried`. This avoids an automatic duplicate attempt while leaving the order's outcome unresolved for the client.

`src_paxos/` is an experimental variant, not a verified Multi-Paxos implementation. The client response can be returned before a quorum has accepted the transaction, and catalog state is changed before the consensus path. Treat the historical consensus and performance reports as records of coursework experiments, not guarantees of this version.

## Project status

- Baseline import v0.1.1 and phase 02 are complete; phase 02 is tagged `v0.2.0`.
- Phase 03, protocol framing and bounded failover, is implemented and pending CI and merge.
- Order correctness and durability, then repeatable k6 measurements, remain planned.

There is no Raft implementation in this repository. See [architecture](docs/architecture.md), [learning notes](docs/learning.md), [roadmap](docs/roadmap.md), and [interview guide](docs/interview.md) for the current understanding and next steps. The original collaboration is credited in [ORIGIN.md](ORIGIN.md); the preserved import does not support assigning individual components to individual contributors.
