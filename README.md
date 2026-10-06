# Distributed stock trading system

A Python stock-trading application with atomic inventory and order commits, durable idempotency keys, recoverable replica logs, and runnable crash demonstrations. It extends a collaborative course project while preserving the original source and documenting the limits of its experimental consensus path.

## Run the local walkthrough

The native walkthroughs launch the original Python services on temporary localhost ports and use only the standard library for the client and runner. The services themselves install the pinned packages in `requirements-dev.txt` (`requests` and `readerwriterlock`). No Docker or cloud account is needed:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python scripts/walkthrough.py
.venv/bin/python scripts/walkthrough.py --paxos
.venv/bin/python scripts/protocol_demo.py
.venv/bin/python scripts/durability_demo.py
```

The first command runs the current leader-follower application in `src/`; `--paxos` runs the experimental variant in `src_paxos/`. Each walkthrough checks lookup, buy, cache invalidation, order retrieval, replication to three CSV projections, leader loss, a trade through the replacement, and recovery of the restarted replica. `protocol_demo.py` exercises fragmented and pipelined HTTP requests, size limits, and bounded failover; output is in [protocol-demo-output.txt](docs/protocol-demo-output.txt). `durability_demo.py` demonstrates idempotent retry after a post-commit crash and CSV projection recovery; output is in [durability-demo-output.txt](docs/durability-demo-output.txt). Phases 02–04 are merged as `v0.2.0`, `v0.3.0`, and `v0.4.0`.

The benchmark harness starts a fresh native cluster for each repeat, runs k6 on the same host, and saves raw results. Install the k6 executable on `PATH` using the [official installation guide](https://grafana.com/docs/k6/latest/set-up/install-k6/), then run:

```bash
.venv/bin/python scripts/benchmark.py --vus 1 8 16 --iterations 300 --repeats 3 --output docs/k6-results.json
```

The workload mixes stock lookups, buys and sells, order retrieval, and same-key replay every fifth per-user iteration. [Benchmark notes](docs/benchmarks.md) describe the method; the harness is ready, but no benchmark results are recorded yet.

For a containerized run of the current leader-follower application, use the local Compose file:

```bash
docker compose -f compose.yaml up --build -d --wait
curl http://127.0.0.1:5001/stocks/GameStart
docker compose -f compose.yaml down
```

The frontend is published on loopback port 5001. The catalog SQLite ledger and order CSV projections live in a new named volume; `docker compose -f compose.yaml down -v` removes that volume and its data. Compose health checks only verify that service ports accept TCP connections. The ledger is a single catalog authority, not a consensus cluster. Existing phase 02 CSV data is not migrated automatically; see [durability notes](docs/durability.md) before reusing old data. The older `docker-compose.yml` files are retained as historical setup material.

To smoke-check the running Compose stack through its HTTP API, run `.venv/bin/python scripts/smoke.py`. To use the experimental Paxos-style Compose variant, stop the current stack, then start the separate project:

```bash
docker compose -f compose.yaml down
docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml up --build -d --wait
```

Stop it with the same `-p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml` options and `down`, adding `-v` only when you want to remove its data.

## Original application

The course design has a frontend, a catalog, and three order replicas. The frontend exposes HTTP endpoints, caches stock lookups in an in-memory LRU, and forwards order requests. Services communicate with raw TCP sockets. In the imported version, catalog quantities were kept in memory and CSV while order replicas appended CSV logs, replicated rows to followers, and attempted to recover missed rows after failures. The current default `src/` path now uses the SQLite ledger described below; `src_paxos/` retains the experimental course path.

The services share bounded HTTP/1.x and action-plus-JSON TCP readers. In the default `src/` tree, SQLite WAL with full synchronous commits is now authoritative for inventory and trade results. Each `POST /orders` requires an `Idempotency-Key`: repeating the same key and trade returns the saved result, while using that key with a different trade returns 409. Order-node CSV logs are recoverable projections. Details and limits are in [durability notes](docs/durability.md).

The frontend limits leader retry to two attempts and retries an order only when connection setup fails before sending. If a write may have reached a replica but no reply arrives, it returns HTTP 503 without an automatic replay. In `src/`, the client can resolve the uncertain result by retrying with the same `Idempotency-Key`.

`src_paxos/` is an experimental variant, not a verified Multi-Paxos implementation. The client response can be returned before a quorum has accepted the transaction, and catalog state is changed before the consensus path. Treat the historical consensus and performance reports as records of coursework experiments, not guarantees of this version.

## Project status

- Baseline import v0.1.1 and phase 02 are complete; phase 02 is tagged `v0.2.0`.
- Phase 03, protocol framing and bounded failover, is merged as `v0.3.0`.
- Phase 04, durable trade handling and idempotent requests, is merged as `v0.4.0`.
- Phase 05, repeatable k6 measurements, is complete as `v0.5.0`: nine runs verified 2,700 distinct trades with zero HTTP failures.

There is no Raft implementation in this repository. The durability changes apply to `src/`; `src_paxos/` remains the experimental Paxos-style version with phase 03 framing but without the ledger guarantees described here. See [architecture](docs/architecture.md), [durability notes](docs/durability.md), [benchmark notes](docs/benchmarks.md), [resume bullet guide](docs/resume-bullets.md), [learning notes](docs/learning.md), [roadmap](docs/roadmap.md), and [interview guide](docs/interview.md). The original collaboration is credited in [ORIGIN.md](ORIGIN.md); the preserved import does not support assigning individual components to individual contributors.
