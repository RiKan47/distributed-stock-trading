# Roadmap

The project is being improved in stages, with the imported coursework kept as a baseline.

| Phase | Status | Aim |
|---|---|---|
| Baseline import v0.1.1 | Complete | Preserve the original source, commit metadata, and joint collaboration credit. |
| Reproducible local demo | Complete subject to merge | Run leader-follower and Paxos-style serial scenarios locally; capture output; provide an optional Compose setup for the original services. |
| Protocol framing and bounded failover | Planned | Define message boundaries and bound retries and failover behavior under tested failures. |
| Order correctness and durability | Planned | Make retries safe and recover inventory and order state consistently after crashes. |
| Load measurements | Planned | Add repeatable k6 measurements with workload, environment, and results stated. |

The demo covers serial leader failure, replacement, and recovery in both service trees; it does not test network partitions or prove zero data loss. During setup, a hostname-based replica-ID assumption broke on localhost; both trees now query replica IDs from ping responses. The experimental Paxos-style variant remains a learning artifact while its safety properties are unproven. No Raft implementation is planned or present in the current source. Mark phase 02 complete after merge; keep later phases open until their behavior is implemented and reviewed.
