# Roadmap

The project is being improved in stages, with the imported coursework kept as a baseline.

| Phase | Status | Aim |
|---|---|---|
| Baseline import v0.1.1 | Complete | Preserve the original source, commit metadata, and joint collaboration credit. |
| Reproducible local demo | Complete (`v0.2.0`) | Run leader-follower and Paxos-style serial scenarios locally; capture output; provide an optional Compose setup for the original services. |
| Protocol framing and bounded failover | Complete (`v0.3.0`) | Incrementally frame bounded HTTP and internal RPC messages, bound connection handling and failover retries, and avoid replaying writes with ambiguous outcomes. |
| Durable trades and idempotency | Complete (`v0.4.0`) | Commit inventory and request identity/result atomically in SQLite; make same-key retries return the saved result; rebuild CSV projections. |
| Load measurements | Complete (`v0.5.0`) | Run repeatable same-host k6 workloads at 1, 8, and 16 virtual users; retain raw output and summarize latency and request checks. |

The durability walkthrough injects a post-commit order-process crash, retries through another replica, checks conflicting-key rejection, restarts the catalog, and rebuilds a CSV projection. Phase 05 records nine successful runs with ledger checks; see [benchmarks.md](benchmarks.md). The SQLite catalog is a single authority, not quorum replication or high availability; cached reads are not claimed linearizable. These durability changes apply to `src/`, not the experimental Paxos-style variant. No Raft implementation is present.
