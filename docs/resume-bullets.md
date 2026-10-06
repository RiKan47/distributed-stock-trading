# Resume bullet guide

These are candidates to tailor to the role and to your actual contribution. The original course implementation was a collaboration credited jointly in [ORIGIN.md](../ORIGIN.md); the imported repository's single source commit does not identify individual component ownership. Keep that work described as co-developed, and describe follow-up changes separately.

## Original collaboration

- Co-developed a Python stock-trading system with an HTTP frontend, catalog service, three order replicas, LRU lookup caching, leader-follower replication, and replica recovery.

## Follow-up engineering

- Extended the default service path with a SQLite WAL ledger that commits inventory changes, trade identity, and the saved response atomically; added `Idempotency-Key` replay semantics and HTTP 409 for conflicting reuse.
- Made per-replica CSV order logs recoverable projections with fsynced writes and gap-filling recovery; fault-injected a crash after catalog commit and verified same-key retry without a second inventory change.
- Hardened the HTTP and internal TCP readers for fragmented and pipelined requests with size limits, then bounded failover retries and avoided automatically replaying writes with unknown outcomes.

## Benchmark bullet after results exist

Do not use a performance claim yet. After a successful k6 run, replace this template with the measured values and environment from [benchmarks.md](benchmarks.md) and its raw results:

- Measured a same-host Python trading-service workload at 1, 8, and 16 virtual users (three repeats per level), reporting `[verified journeys/s]` and `[verified trade p50/p95/p99]` with all checks passing and zero HTTP failures.

## How it complements Keystone KV

Keystone KV demonstrates a general key-value server: request protocol handling, concurrent in-memory operations, expiration, snapshots, and replication. This project demonstrates a service workflow where inventory changes and trade outcomes need to stay aligned across retries and process crashes. Together they show two related but distinct kinds of systems work: storage-service behavior and durable application transactions. Do not characterize either project as rare or unusually popular; describe the concrete problems each one addresses.
