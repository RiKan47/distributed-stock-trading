# Roadmap

The project is being improved in stages, with the imported coursework kept as a baseline.

| Phase | Status | Aim |
|---|---|---|
| Baseline import v0.1.1 | Complete | Preserve the original source, commit metadata, and joint collaboration credit. |
| Reproducible local demo | Complete (`v0.2.0`) | Run leader-follower and Paxos-style serial scenarios locally; capture output; provide an optional Compose setup for the original services. |
| Protocol framing and bounded failover | Implemented; pending CI and merge | Incrementally frame bounded HTTP and internal RPC messages, bound connection handling and failover retries, and avoid replaying writes with ambiguous outcomes. |
| Order correctness and durability | Planned | Define commit semantics and recover inventory and order state consistently after crashes; add client idempotency. |
| Load measurements | Planned | Add repeatable k6 measurements with workload, environment, and results stated. |

The protocol walkthrough covers fragmented and pipelined requests, request-size rejection, and bounded service-unavailable behavior. It does not establish durable order outcomes or partition safety. The experimental Paxos-style variant remains a learning artifact while its safety properties are unproven. No Raft implementation is planned or present in the current source.
