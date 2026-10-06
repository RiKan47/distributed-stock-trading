# Local workload measurements

Phase 05 measures the default `src/` application with k6 on the same host as the services. Install the k6 executable using the [official installation guide](https://grafana.com/docs/k6/latest/set-up/install-k6/). The harness finds it on `PATH` or at `~/.local/bin/k6`; use `--k6 /path/to/k6` to select another executable. It records the k6 version with host and Python details. The Python harness starts a fresh native cluster for each repeat, runs the workload at 1, 8, and 16 virtual users, and writes raw data to `docs/k6-results.json`.

```bash
.venv/bin/python scripts/benchmark.py \
  --vus 1 8 16 \
  --iterations 300 \
  --repeats 3 \
  --output docs/k6-results.json
```

The workload mixes `GET /stocks`, `POST /orders` buys and sells, and `GET /orders/<id>`. Every fifth per-user iteration replays a trade with its stable idempotency key. Thresholds require all checks to pass and zero HTTP failures. The report will include trade-request latency percentiles and successful end-to-end journeys per second, so it can show how trade latency and completed work change as concurrency increases. The harness also verifies unique request IDs, expected ledger row count, and inventory totals after each run.

## Results

Recorded on 2026-10-06 at clean source commit `43b679a0545903a9c6816c3298811a652801a556`, using Python 3.12.3 and k6 2.3.0 on Linux ARM64 with two logical CPUs. The full per-run metrics, thresholds, and ledger verification are in [k6-results.json](k6-results.json).

Each cell below is the median of three independent runs' reported values. Percentiles are not pooled across runs. Trade latency covers the initial POST request, excluding the separate duplicate replay; k6 request duration includes sending, waiting, and receiving, but excludes connection setup and blocked time. Journeys include a lookup, trade, order read, and a replay every fifth per-user iteration.

| Virtual users | Iterations per repeat | Repeats | Checks passed | HTTP failures | Trade p50 (ms) | Trade p95 (ms) | Trade p99 (ms) | Journeys/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 300 | 3 | 100% | 0 | 16.42 | 19.36 | 22.10 | 46.14 |
| 8 | 300 | 3 | 100% | 0 | 49.94 | 111.77 | 179.42 | 97.25 |
| 16 | 300 | 3 | 100% | 0 | 67.72 | 236.10 | 652.10 | 99.78 |

All nine runs completed: 2,700 unique committed intents, 513 duplicate replays, and 8,613 successful HTTP requests/checks. Every run's persisted inventory matched its trade rows. The actual replay count depends on how shared iterations are distributed among virtual users.

The three trade p99 values ranged from 21.91–23.55 ms at one user, 167.09–223.13 ms at eight, and 618.09–755.89 ms at sixteen. Throughput flattened between eight and sixteen users while tail latency grew. This is evidence of a limit under this workload, not near-linear scaling. SQLite commit serialization, fsynced CSV projections, and shared host resources are candidates to investigate; no profiling experiment has isolated a dominant cause yet.

These are local comparative measurements on one host, not capacity, cloud, or production service-level claims. The ledger serializes trade commits in one SQLite catalog; changing concurrency can affect queueing and tail latency, while this workload does not test distributed scaling or catalog failover.
