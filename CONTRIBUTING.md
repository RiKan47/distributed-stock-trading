# Contributing

This repository keeps the original course project available as a baseline and develops improvements in small, reviewable phases. Read [ORIGIN.md](ORIGIN.md) before changing or describing the imported code; its single preserved source commit credits the original collaboration jointly.

Keep claims tied to behavior that can be shown in code or reproduced locally. In particular, describe `src_paxos/` as an experiment unless a correctness argument and failure tests support a stronger claim. Historical reports under `docs/` describe the experiments recorded at the time; they do not certify current guarantees.

For a change, include the problem it addresses, the resulting behavior, and a short reproduction command. Keep the native walkthrough runnable with Python and local files. Its runner and HTTP client use the standard library; the services install the pinned `requests` and `readerwriterlock` packages from `requirements-dev.txt`. Docker is optional for the demo.

The native runs in [demo-output.txt](docs/demo-output.txt) and [paxos-demo-output.txt](docs/paxos-demo-output.txt) record the serial lookup, trade, cache invalidation, replication, leader-loss, replacement, and recovery cases. The optional `compose.yaml` exposes the frontend on loopback port 5001 and persists CSVs in a named volume; its TCP health checks only check port availability. `scripts/smoke.py` exercises lookup, trade, order retrieval, and cache invalidation against a running Compose stack. Use `docker compose -f compose.yaml down -v` to discard that data. Update the README or roadmap when a phase's status changes. Phase 02 is complete subject to merge; framing and bounded failover, order correctness and durability, and k6 measurements remain planned.
