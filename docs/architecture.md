# Current architecture

The default `src/` path accepts HTTP at the frontend. It caches stock lookups, routes trades to an order node, and asks the catalog for authoritative inventory and order results. Order-node CSV files are secondary projections; after commit, the node projects a row locally and propagates it to peers. On restart, each order node fills missing log rows from the catalog ledger in ascending pages of at most 100.

```mermaid
flowchart LR
    C[Client + Idempotency-Key] -->|HTTP POST /orders| F[Frontend]
    F -->|TCP buy / sell + request ID| O[Selected order node]
    O -->|TCP trade request| L[Catalog ledger]
    subgraph commit[Single SQLite transaction]
        S[(Stock quantity)] <-->|read and update| T[(Trade ID, fingerprint, saved result)]
    end
    L --> commit
    O -->|after commit: append + fsync| P[Local CSV projection]
    O -->|project order row| R[Peer CSV projections]
    O -. restart catch-up pages .-> L
    F -->|GET lookup; TTL cache| L
    L -. best-effort invalidation .-> F
    Seed[Initial catalog CSV] -. seed only if ledger is new .-> L
```

The frontend requires a nonempty ASCII HTTP token in `Idempotency-Key`, up to 128 characters. The catalog ledger stores the request ID, fingerprint, result, and inventory change in one SQLite transaction using WAL and full synchronous commits. Repeating the same request ID and trade returns the stored result; a different trade with that ID returns HTTP 409. If the client loses the response after commit, it can safely retry using the same key.

Order CSV files are projections rather than the source of truth. Projection append is fsynced and order IDs are deduplicated; recovery asks the catalog for ascending batches, which can fill holes below a replica's latest logged ID. Order queries also read from the ledger. An existing catalog CSV seeds a new ledger once. Old order CSV histories are not silently imported: migration must be deliberate, and startup rejects a new ledger alongside nonempty legacy order logs.

This is a single catalog authority backed by local SQLite, not a quorum or highly available database. If the catalog is unavailable, trades cannot commit. The frontend cache uses invalidation, a one-second TTL, and a generation check to prevent an in-flight stale lookup from being reinserted after invalidation; cached reads are not claimed to be linearizable.

`src_paxos/` retains the experimental Paxos-style transaction path, with protocol framing from phase 03. It does not use this ledger or inherit these durability and idempotency guarantees. There is no Raft implementation in the repository.

## Original consensus experiment

The imported `src_paxos/` code contains prepare, accept, and learn exchanges. It does not preserve accepted-value selection correctly or persist acceptor state, and a client response can precede quorum completion. These are protocol safety gaps; a passing serial walkthrough does not establish correct Multi-Paxos behavior. The historical design and AWS reports under `docs/` describe the original coursework experiments rather than current measurements.

Run its native serial walkthrough separately:

```bash
.venv/bin/python scripts/walkthrough.py --paxos
```

For its Compose setup, stop the default application before starting the experimental project on the same published port:

```bash
docker compose -f compose.yaml down
docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml up --build -d --wait
docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml down
```

The separate Compose project has its own data volume. Its CSV transaction path does not use the current SQLite ledger. The older `docker-compose.yml` files remain historical setup material. Compose health checks verify TCP port availability, not commit correctness.
