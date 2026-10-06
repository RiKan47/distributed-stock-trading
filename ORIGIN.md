# Project origin

This project began as a collaboration between the owners of `RiKan47` and `chaitanya1812` during a distributed systems course. The original source was published in [chaitanya1812/trading-system](https://github.com/chaitanya1812/trading-system).

The import preserves original commit `1b766841c85b5490b148bda10c4e629be154cfcf` and its author metadata. That repository uploaded the project in one commit, so its git history does not establish who wrote each component. We credit the original implementation jointly rather than infer individual ownership from that commit.

`src` contains the original leader–follower application. `src_paxos` contains its experimental Paxos-style variant. The original documentation and AWS reports describe historical coursework results; they are not measurements of subsequent improvements.

New work uses phase branches, reviewed pull requests, and milestone tags. The original import is retained as a baseline. Corrections to protocol claims, reproducible demos, and implementation changes will be documented separately.

No Raft implementation has been located in this source. The Paxos-style version does not currently establish linearizability, safe Multi-Paxos, or durable quorum commit acknowledgements. See the evolving README and learning notes for the current behavior.
