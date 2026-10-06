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

No measurement run has been recorded yet. Do not cite performance figures until the harness has completed and the raw JSON, machine/runtime details, and summary table below have been reviewed.

| Virtual users | Iterations per repeat | Repeats | Checks passed | HTTP failures | Trade p50 | Trade p95 | Trade p99 | Journeys/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 300 | 3 | Pending | Pending | Pending | Pending | Pending | Pending |
| 8 | 300 | 3 | Pending | Pending | Pending | Pending | Pending | Pending |
| 16 | 300 | 3 | Pending | Pending | Pending | Pending | Pending | Pending |

These are local comparative measurements on one host, not capacity, cloud, or production service-level claims. The ledger serializes trade commits in one SQLite catalog; changing concurrency can affect queueing and tail latency, while this workload does not test distributed scaling or catalog failover.
