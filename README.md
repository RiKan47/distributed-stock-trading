## Distributed Stock Trading System

- Microservices Architecture: Designed a modular system using Python for Frontend, Catalog, and Order services, fully containerized with Docker and communicating via HTTP/REST and raw sockets.

- LRU Caching: Implemented an in-memory Least Recently Used (LRU) cache on the Frontend to minimize latency, utilizing a server-push invalidation strategy to maintain data consistency.

- Data Replication: Established a Leader-Follower replication model across three Order service nodes to ensure data durability and persistence.

- Fault Tolerance: Engineered automatic crash detection and dynamic leader election to handle node failures, coupled with a log synchronization mechanism for recovering nodes.

- Cloud Deployment & Testing: Deployed the full application stack on AWS EC2, conducting extensive performance benchmarking to analyze latency and throughput under varied loads.

- Paxos Consensus: Implemented the Paxos protocol to guarantee strong consistency and atomic ordering of transactions across distributed replicas.