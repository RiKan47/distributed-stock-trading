# Current architecture

The original application is a three-service system. The frontend accepts HTTP requests, serves stock lookups from an in-memory LRU cache, and routes orders to the selected order replica. It calls the catalog and order services over raw TCP sockets. The catalog stores stock quantity and price in memory and CSV. Order replicas keep CSV logs; the leader sends new rows to followers. On startup, a replica can request later rows from the active leader.

```mermaid
flowchart LR
    C[Client] -->|HTTP| F[Frontend]
    F -->|TCP lookup / increase / decrease| S[Catalog]
    F -->|TCP buy / sell / get_order| L[Selected order replica]
    L -->|TCP add_order| R[Other order replicas]
    R -->|TCP recovery request| L
    S -. invalidate lookup cache .-> F
    S --> SF[(catalog CSV)]
    L --> LF[(order CSV)]
    R --> RF[(order CSV)]
```

The diagram describes the leader-follower source in `src/`. The optional `src_paxos/` tree adds prepare, accept, and learn-style handlers around order logging. Its current implementation must be treated as experimental: the frontend can return an order result before quorum completion, and inventory is changed at the catalog before the consensus path. It therefore does not establish linearizability or safe Multi-Paxos behavior.

Both service trees use simple TCP message handling with fixed-size reads in many paths. TCP is a byte stream, so one `recv` call is not a reliable message boundary. Leader choice, log recovery, and concurrent failures also have correctness limits. The CSV data is local process state, not a replicated durable database with transaction coordination.

The native walkthroughs launch the original services in temporary processes and use temporary CSV data. The default exercises the leader-follower tree; `scripts/walkthrough.py --paxos` exercises the experimental variant. Both cover lookup, buy, cache invalidation, order retrieval, replication across three logs, leader failure, replacement, and recovery of a restarted replica. Their captured output is in [demo-output.txt](demo-output.txt) and [paxos-demo-output.txt](paxos-demo-output.txt).

The containerized leader-follower setup is in `compose.yaml`. It publishes the frontend at `127.0.0.1:5001`, stores catalog and order files in a named volume, and checks service ports with TCP health checks. Those checks only show that a port accepts connections; the Compose setup does not prove distributed consistency or failure safety. Use `docker compose -f compose.yaml down -v` to remove the volume and its data. `compose.paxos.yaml` switches the service commands to the experimental tree; run it with a separate Compose project name to keep its volume distinct. The original `docker-compose.yml` variants remain historical.

While making localhost recovery reproducible, the demo exposed an assumption in both service trees: leader lookup inferred a replica ID from a hostname's text. That failed for `127.0.0.1`. The current code instead pings configured replica URLs and matches their reported IDs. The serial walkthrough exercises this corrected lookup, but does not cover concurrent requests or network partitions. There is no Raft source in the repository.
