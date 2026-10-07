# Project origin

I co-developed this project with Chaitanya during our distributed systems course. Our original source was published in [chaitanya1812/trading-system](https://github.com/chaitanya1812/trading-system).

This repository preserves our original implementation and adds improvements to durability, recovery, testing, and documentation. The import retains original commit `1b766841c85b5490b148bda10c4e629be154cfcf` and its author metadata; tag `v0.1.1` marks that baseline. Credit for the original course project is shared.

The current `src/` application extends the original leader–follower design. `src_paxos/` preserves our experimental Paxos-style variant. The original design and AWS reports describe coursework experiments; current measurements are documented separately in [benchmarks.md](docs/benchmarks.md).

Follow-up work uses phase branches, pull requests, and milestone tags. See [architecture.md](docs/architecture.md) for the current design and guarantees, and [learning.md](docs/learning.md) for a walkthrough of the project.
