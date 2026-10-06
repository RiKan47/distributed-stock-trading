# Interview guide

Use these questions to explain the project accurately and to show what you learned from reviewing the original implementation.

### What does the system do?

It exposes stock lookup and trade operations through a frontend. The frontend caches stock lookups and routes order requests to one of three order replicas. The catalog tracks inventory; order replicas store transaction rows in CSV logs.

### What was your contribution?

The repository preserves a course project that began as a collaboration between RiKan47 and chaitanya1812. The original repository has one source commit, so it cannot establish individual ownership of particular components. Describe any new work in this branch separately and specifically; do not assign original components to one person based on guesswork.

### How does this project complement Keystone KV?

Keystone KV focuses on a general RESP-style key-value server, expiration, snapshots, and replication. This project focuses on a stock-trading workflow: atomically changing inventory and recording a trade, resolving retries with an idempotency key, and rebuilding order-log projections after a crash. Together they show work on both a reusable storage service and a state-changing application built from services.

### What does the project teach about replication?

The leader appends a trade to its log and sends the row to followers. The frontend elects a reachable replica using the greatest replica ID and retries requests after detecting a connection failure. This makes the main ideas visible, while also exposing why a reachable node with a large ID is not necessarily a safe leader and why retrying an operation can duplicate effects.

### Is the Paxos implementation linearizable Multi-Paxos?

No. It is an experimental Paxos-style path. A client can receive the response before a quorum completes, and the catalog changes before the consensus path. Its persistence and recovery do not demonstrate the safety conditions needed for linearizable Multi-Paxos.

### How does the current version handle a crash after inventory changes?

In the default `src/` path, the catalog commits inventory and the trade result together in SQLite. If an order node crashes before appending its CSV projection, the client can retry with the same `Idempotency-Key` to get the saved result, and the node rebuilds the missing projection from the ledger. The original implementation did not have this shared commit boundary; `src_paxos/` remains experimental and does not use the new ledger.

### How would you improve it?

First define response and commit semantics. Then make order state durable and retries idempotent, with recovery tests that interrupt each step. For any consensus claim, state the invariants and failure cases that support it before making availability or consistency claims.

### What does the current local demo show?

Run `scripts/walkthrough.py` for the leader-follower version or add `--paxos` for the experimental version. Both serial scenarios exercise lookup, buy, cache invalidation, order retrieval, replication to three CSV logs, leader loss, a replacement leader, and recovery of the restarted replica. The output is preserved in `docs/demo-output.txt` and `docs/paxos-demo-output.txt`. It demonstrates those cases without proving behavior under a network partition or concurrent failures.

### What issue did the local scenario uncover?

Replica discovery inferred a node's ID from its hostname, which failed with localhost URLs such as `127.0.0.1`. Both service trees now ping configured replicas and use the returned IDs. The demo exercises this fix during leader selection and recovery.

### What changed in protocol handling?

Both service trees now incrementally parse bounded HTTP requests and internal JSON RPC messages. The protocol demo covers fragmented requests, pipelined lookups, oversized-body rejection, and a 503 after bounded failover when replicas are unavailable. If a write may have arrived but its reply is lost, it is not automatically replayed. In the default `src/` path, phase 04 lets the client resolve that ambiguity by retrying with the same `Idempotency-Key`; the experimental `src_paxos/` path does not have that ledger-backed behavior.

### How should a client choose an idempotency key?

Use a unique nonempty ASCII HTTP token of at most 128 characters for each intended trade, and keep it unchanged across retries of that trade. The same key and body return the original result; a different body with that key returns HTTP 409. The key is not a consensus mechanism and the ledger is hosted by one catalog service.

### What did the durability walkthrough verify?

It crashes an order node after the catalog has committed but before the CSV projection is written. The retry through another node returns the same order without a second inventory change; a conflicting body gets 409; catalog restart preserves the result; and the failed node rebuilds its projection. The captured output is in `docs/durability-demo-output.txt`.

### What did the load test show?

Nine same-host k6 runs mixed stock lookups, buy/sell orders, order retrieval, and same-key replay at 1, 8, and 16 virtual users. All 2,700 distinct trades and 8,613 HTTP requests/checks passed, with inventory verified against the ledger. Median throughput increased from 46.14 journeys/sec at one user to 97.25 at eight, then flattened at 99.78 at sixteen; median per-run trade p99 rose from 22.10 ms to 652.10 ms. I would describe the host and workload, distinguish journeys from requests, and explain the saturation rather than claim linear scaling. See `docs/benchmarks.md` for all runs and limits.

### What does the Compose health check guarantee?

Only that a TCP connection can be made to the service port. Compose makes the default ledger-backed application convenient to run locally, but health status is not a consistency or quorum-commit guarantee. Its frontend is bound to `127.0.0.1:5001`, and `docker compose -f compose.yaml down -v` deletes the named volume containing the SQLite ledger and CSV projections.

### How do you install and run the demo?

Create a Python virtual environment, install `requirements-dev.txt`, and run one of the five local commands in the README; the benchmark command also needs k6 installed. The demos and Python runner use the standard library, while services need the pinned `requests` and `readerwriterlock` dependencies.
