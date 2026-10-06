# Interview guide

Use these questions to explain the project accurately and to show what you learned from reviewing the original implementation.

### What does the system do?

It exposes stock lookup and trade operations through a frontend. The frontend caches stock lookups and routes order requests to one of three order replicas. The catalog tracks inventory; order replicas store transaction rows in CSV logs.

### What was your contribution?

The repository preserves a course project that began as a collaboration between RiKan47 and chaitanya1812. The original repository has one source commit, so it cannot establish individual ownership of particular components. Describe any new work in this branch separately and specifically; do not assign original components to one person based on guesswork.

### What does the project teach about replication?

The leader appends a trade to its log and sends the row to followers. The frontend elects a reachable replica using the greatest replica ID and retries requests after detecting a connection failure. This makes the main ideas visible, while also exposing why a reachable node with a large ID is not necessarily a safe leader and why retrying an operation can duplicate effects.

### Is the Paxos implementation linearizable Multi-Paxos?

No. It is an experimental Paxos-style path. A client can receive the response before a quorum completes, and the catalog changes before the consensus path. Its persistence and recovery do not demonstrate the safety conditions needed for linearizable Multi-Paxos.

### What happens if the process crashes between the inventory update and order logging?

The catalog may reflect the trade while the order log does not. The original services do not wrap these separate writes in a transaction. Durable order processing needs an explicit commit point, recovery rules, and idempotency for retries.

### How would you improve it?

First define response and commit semantics. Then make order state durable and retries idempotent, with recovery tests that interrupt each step. For any consensus claim, state the invariants and failure cases that support it before making availability or consistency claims.

### What does the current local demo show?

Run `scripts/walkthrough.py` for the leader-follower version or add `--paxos` for the experimental version. Both serial scenarios exercise lookup, buy, cache invalidation, order retrieval, replication to three CSV logs, leader loss, a replacement leader, and recovery of the restarted replica. The output is preserved in `docs/demo-output.txt` and `docs/paxos-demo-output.txt`. It demonstrates those cases without proving behavior under a network partition or concurrent failures.

### What issue did the local scenario uncover?

Replica discovery inferred a node's ID from its hostname, which failed with localhost URLs such as `127.0.0.1`. Both service trees now ping configured replicas and use the returned IDs. The demo exercises this fix during leader selection and recovery.

### What changed in protocol handling?

Both service trees now incrementally parse bounded HTTP requests and internal JSON RPC messages. The protocol demo covers fragmented requests, pipelined lookups, oversized-body rejection, and a 503 after bounded failover when replicas are unavailable. The frontend retries an order only if the connection failed before sending; if a write may have arrived but its reply is lost, it returns an unknown-outcome 503 without replaying the write. That behavior limits automatic duplicates but does not resolve the order durably.

### What does the Compose health check guarantee?

Only that a TCP connection can be made to the service port. Compose makes the original leader-follower application convenient to run locally, but health status is not a consistency or quorum-commit guarantee. Its frontend is bound to `127.0.0.1:5001`, and `docker compose -f compose.yaml down -v` deletes the named volume containing CSV data.

### How do you install and run the demo?

Create a Python virtual environment, install `requirements-dev.txt`, and run one of the three commands in the README. The runner and its HTTP client use the standard library; the services need the pinned `requests` and `readerwriterlock` dependencies.
