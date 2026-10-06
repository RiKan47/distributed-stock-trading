# Learning notes

This project is useful because its behavior makes distributed-systems tradeoffs visible in a compact codebase. The original implementation is preserved in `src/`; `src_paxos/` is an experimental fork. The native demos run both trees without Docker or cloud resources and use temporary data.

## What the code does

The frontend caches stock lookups in an in-memory LRU. After a successful trade, the catalog asks the frontend to invalidate that stock entry. This is a practical cache invalidation example, although a failed invalidation or stale concurrent read can still leave a client with old data.

The original order path updates catalog quantity first. It then creates an order number, appends the order to the leader's CSV file, and attempts to send it to followers. Because these steps span separate services and files, they are not one atomic transaction. If the process or network fails between steps, inventory and order history can disagree.

The frontend chooses the reachable replica with the greatest reported replica ID as leader. That is a simple election rule, not a consensus-backed proof that the chosen replica has the latest committed state. Recovery copies later log rows from the current leader, but the design has gaps around concurrent failure, stale leaders, and durable recovery.

The Paxos-style fork contains prepare/accept/learn paths, but important safety conditions are missing. In particular, the client may receive success before a quorum decision, catalog state is changed before that decision, and persistence/recovery do not provide the durable accepted-value guarantees expected of Multi-Paxos. It should not be described as linearizable or as tolerating arbitrary replica failures safely.

## What the walkthrough demonstrates

Run `scripts/walkthrough.py` for the leader-follower path, or add `--paxos` for the experimental variant. Both exercise a stock lookup, buy, invalidation, order retrieval, three replica logs, stopping the leader, trading through its replacement, and restarting and recovering the stopped replica. The captured runs are linked from the [README](../README.md). These are serial demonstrations, not partition-safety or zero-loss proofs.

The recovery scenario exposed that leader lookup parsed replica identity from the hostname. That broke with localhost URLs such as `127.0.0.1`; both trees now query configured replicas and use the ID returned by each ping.

## Protocol and failover changes

Both service trees now parse HTTP requests and internal `action:JSON` messages incrementally, with explicit size limits and socket timeouts. This addresses TCP's stream behavior: a request may arrive in fragments, and multiple requests may arrive together. The protocol walkthrough checks fragmented headers and a large JSON body, two pipelined lookups, early rejection of an oversized declared body, and a bounded 503 when all order replicas are stopped. See [protocol-demo-output.txt](protocol-demo-output.txt).

The frontend makes at most two attempts. It retries a write only when connecting fails before sending; if the request may have reached a replica and the reply is lost, it returns an unknown-outcome 503 and does not replay the write. This avoids automatic duplicate submissions, but does not give clients a durable or idempotent order result. Catalog mutation still precedes order recording, so order correctness and durability remain open work.

The container setup in `compose.yaml` makes the original leader-follower services easy to start locally. Its TCP-only health checks establish port availability, not service correctness or distributed guarantees. Catalog and order CSV data persists in a named volume until it is removed with `docker compose -f compose.yaml down -v`.

## Questions worth investigating

- What should a client response mean: accepted by one process, committed by a quorum, or durably applied?
- How could a crash between inventory update and order logging be repaired without duplicating a trade?
- What idempotency and recovery protocol should let clients resolve an unknown order outcome?
- What state must be persisted before a replica can safely acknowledge an accepted value?
- Which invariants and fault-injection cases would distinguish a working demo from a correctness claim?

The historical material in [design.md](design.md), [evaluation.md](evaluation.md), and [paxos.md](paxos.md) is retained as coursework documentation. Phase 02 is merged as `v0.2.0`; phase 03 is pending CI and merge. Order durability and idempotency, plus k6 measurements, remain future work.
