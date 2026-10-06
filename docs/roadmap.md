# Roadmap

The project is being improved in stages, with the imported coursework kept as a baseline.

| Phase | Status | Aim |
|---|---|---|
| Baseline import v0.1.1 | Complete | Preserve the original source, commit metadata, and joint collaboration credit. |
| Reproducible local demo | Complete (`v0.2.0`) | Run leader-follower and Paxos-style serial scenarios locally; capture output; provide an optional Compose setup for the original services. |
| Protocol framing and bounded failover | Complete (`v0.3.0`) | Incrementally frame bounded HTTP and internal RPC messages, bound connection handling and failover retries, and avoid replaying writes with ambiguous outcomes. |
| Durable trades and idempotency | Implemented; pending CI and merge | Commit inventory and request identity/result atomically in SQLite; make same-key retries return the saved result; rebuild CSV projections. |
| Load measurements | Planned | Add repeatable k6 measurements with workload, environment, and results stated. |

The durability walkthrough injects a post-commit order-process crash, retries through another replica, checks conflicting-key rejection, restarts the catalog, and rebuilds a CSV projection. The SQLite catalog is a single authority, not quorum replication or high availability; cached reads are not claimed linearizable. These durability changes apply to `src/`, not the experimental Paxos-style variant. No Raft implementation is present.
