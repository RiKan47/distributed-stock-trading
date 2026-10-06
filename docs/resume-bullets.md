# Resume bullet guide

These are candidates to tailor to the role and to your actual contribution. The original course implementation was a collaboration credited jointly in [ORIGIN.md](../ORIGIN.md); the imported repository's single source commit does not identify individual component ownership. Keep that work described as co-developed, and describe follow-up changes separately.

## Original collaboration

- Co-developed a Python stock-trading system with an HTTP frontend, catalog service, three order replicas, LRU lookup caching, leader-follower replication, and replica recovery.

## Follow-up engineering

- Extended the default service path with a SQLite WAL ledger that commits inventory changes, trade identity, and the saved response atomically; added `Idempotency-Key` replay semantics and HTTP 409 for conflicting reuse.
- Made per-replica CSV order logs recoverable projections with fsynced writes and gap-filling recovery; fault-injected a crash after catalog commit and verified same-key retry without a second inventory change.
- Hardened the HTTP and internal TCP readers for fragmented and pipelined requests with size limits, then bounded failover retries and avoided automatically replaying writes with unknown outcomes.

## Measured workload candidate

- Built a reproducible k6 workload with idempotency and persisted-inventory checks; verified 2,700 distinct trades across nine runs with zero HTTP failures on a two-CPU ARM64 host.

For a throughput figure, use the scoped result: median 97.25 journeys/sec at eight virtual users, with trade p95 111.77 ms and p99 179.42 ms across three 300-iteration runs. A journey includes multiple requests. See [benchmarks.md](benchmarks.md); do not describe this as distributed scaling or substitute historical AWS figures.

## How it complements Keystone KV

Keystone KV demonstrates a general key-value server: request protocol handling, concurrent in-memory operations, expiration, snapshots, and replication. This project demonstrates a service workflow where inventory changes and trade outcomes need to stay aligned across retries and process crashes. Together they show two related but distinct kinds of systems work: storage-service behavior and durable application transactions. Do not characterize either project as rare or unusually popular; describe the concrete problems each one addresses.
