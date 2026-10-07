# Distributed stock trading system

A Python application for looking up stocks, placing buy and sell orders, and recovering order logs after a node failure. Trades update inventory and record their result in one SQLite transaction. Clients can retry with the same idempotency key and receive the original result without applying the trade twice.

## Quick start

Run an isolated walkthrough with Python 3. It starts the frontend, catalog, and three order nodes on temporary localhost ports, then cleans up the processes and files:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python scripts/walkthrough.py
```

The walkthrough places a trade, checks cache invalidation and replica logs, stops the selected order node, and recovers its missed orders after restart. See the [recorded output](docs/demo-output.txt).

## Run with Docker

```bash
docker compose -f compose.yaml up --build -d --wait
curl http://127.0.0.1:5001/stocks/GameStart
curl -X POST http://127.0.0.1:5001/orders \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: my-first-trade' \
  -d '{"name":"GameStart","quantity":1,"type":"buy"}'
docker compose -f compose.yaml down
```

The API listens on `127.0.0.1:5001`. Repeat the POST with the same key and body to retrieve its original result; use a new key for a new trade. A different body with an existing key returns HTTP 409.

The SQLite ledger and CSV projections persist in a named volume. `down` preserves the data; `down -v` deletes it. Run `.venv/bin/python scripts/smoke.py` to check a running stack. Storage and migration details are in [durability.md](docs/durability.md).

## How it works

The frontend serves HTTP requests, caches stock lookups, and routes trades to an order node. The catalog owns the SQLite ledger, where inventory and trade results commit together. Order nodes maintain CSV projections, propagate rows to peers, and rebuild missing rows from the catalog after restart.

| Endpoint | Purpose |
|---|---|
| `GET /stocks/<name>` | Stock price and available quantity |
| `POST /orders` | Buy or sell with an `Idempotency-Key` header |
| `GET /orders/<number>` | Retrieve a committed order |

See [architecture.md](docs/architecture.md) for the design diagram, commit boundaries, and failure behavior.

## Try the failure demos

```bash
.venv/bin/python scripts/durability_demo.py
.venv/bin/python scripts/protocol_demo.py
```

The durability demo crashes an order process after its trade commits, retries through another node, and verifies that inventory changes once. It also checks conflicting keys, catalog restart, and projection recovery. The protocol demo exercises fragmented requests, pipelined responses, size limits, and an outage response.

Recorded output: [durability demo](docs/durability-demo-output.txt) · [protocol demo](docs/protocol-demo-output.txt).

## Tests and measurements

```bash
.venv/bin/python -m unittest discover -s tests
```

With [k6 installed](https://grafana.com/docs/k6/latest/set-up/install-k6/), run the mixed lookup, trade, order-read, and duplicate-retry workload:

```bash
.venv/bin/python scripts/benchmark.py --vus 1 8 16 --iterations 300 --repeats 3 --output /tmp/trading-results.json
```

Nine recorded runs verified 2,700 distinct trades and 513 duplicate retries with zero HTTP failures. On the two-CPU ARM64 test host, median throughput was 97.25 journeys/sec at eight virtual users. [Benchmark results](docs/benchmarks.md) include latency distributions, raw measurements, environment details, and the observed saturation at higher concurrency.

## Explore the project

- [Learning guide](docs/learning.md): follow a request through the services and run the demonstrations.
- [Architecture](docs/architecture.md): storage, replication, consistency, and the experimental Paxos variant.
- [Durability](docs/durability.md): retry semantics, recovery, and persistent storage.
- [Interview guide](docs/interview.md): explain the implementation and its tradeoffs.
- [Project origin](ORIGIN.md) and [milestones](docs/roadmap.md): collaboration credit and development history.
