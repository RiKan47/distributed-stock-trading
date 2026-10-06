# Paxos

## Overview:
- To ensure all order replicas agree on the same sequence of writes even in the presence of race conditions or partial failures, we implemented the Paxos consensus protocol. This protocol allows a majority of replicas (2 out of 3) to agree on the outcome of an operation before applying it, guaranteeing consistency and fault tolerance.

- All incoming transactions are **queued by the leader** and executed **sequentially via Paxos**, ensuring consistent ordering across replicas. This design avoids race conditions in transaction ordering.

- The implementation includes retry logic in all three phases (Prepare, Accept, Learn) to tolerate temporary communication failures and reduce the chance of missing consensus due to transient issues. Each phase uses up to 50 retry attempts with a 0.25-second delay between attempts. (Both of these are configurable based on the load on the system.)

## Key Components
### Proposer (Leader):

- The currently elected order service leader acts as the proposer.

- All incoming transactions are added to a queue and executed one-by-one. The leader initiates a new Paxos round for each transaction with a unique `proposal_id`.

- The proposer retries each message to all replicas up to 50 times with short delays if any response is missing or negative. This increases robustness without compromising correctness.

### Acceptors (All Replicas including Self):

- Each order service replica implements the `paxos_prepare` and `paxos_accept` endpoints.

- Acceptors decide whether to promise or accept proposals based on proposal numbers.

### Learners:

- Once a value is accepted by the majority, the proposer informs all replicas (including itself) via the `paxos_learn` endpoint to persist and apply the transaction.

- Learners write the order to the database (CSV) only through this phase, ensuring ordering consistency.

- The learn phase also uses retry logic to ensure each replica eventually receives and processes the decision, even if they were slow or temporarily unreachable.

## Proposal Number Management

- Proposal numbers are generated using timestamp-based logic to guarantee monotonicity and uniqueness across replicas.

## Paxos Flow Summary (Per Transaction)
### Prepare Phase:

- Leader sends prepare(`proposal_id`) to all replicas.

- Acceptors respond with promise only if `proposal_id > curr_proposal_id`.

- The proposer retries sending the prepare message up to 50 times with 0.25s delay for any replica that doesn’t respond or rejects.

### Accept Phase:

- If majority (≥2) promises received, leader sends accept(`proposal_id`, value).

- Acceptors agree if `proposal_id >= curr_proposal_id`.

- Retries are used here as well to increase the chance of quorum despite intermittent network issues.

### Learn Phase:

- If majority (≥2) accepts received, leader sends learn(value) to all replicas to apply the transaction.

- Retry logic helps ensure that even slower replicas eventually persist the transaction.

## Transaction Queueing

- The leader does not run Paxos immediately for each transaction.

- Instead, all incoming transactions are queued and **processed sequentially** by a background thread.

- This approach ensures **global consistency in the order of writes** across replicas.

## Recovery Support

- When a node recovers, it first fetches missing transactions from the current leader.

- After recovery, it resumes participation in new Paxos rounds immediately.



## APIs:
- These are the main APIs in order service related to paxos:
- "paxos_prepare": based on the proposal number the node reponds as prepared=True/False
- "paxos_accept": updates the curr_proposal_id based on the proposal number and the node reponds as accepted=True/False
- "paxos_learn": where the nodes actually writes the agreed txn data into their respective log files. and the order is maintained.
- These API calls are initiated by the leader that is dealing with paxos execution and calls all the replicas including self.


## Limitations:

- In the worst case, even with retries, a replica may still miss a transaction due to persistent unavailability or failure. Currently, such transactions are not persisted in a durable log at the leader, so full recovery relies on in-memory tracking and informal fetch during startup.

- No retry mechanism is implemented to re-initiate an entirely new Paxos round if the current one fails to reach quorum.

- Only one proposer is active at any time and that is the current order service leader.

- Performance overhead: each write requires 3 phases across the network (prepare, accept, learn), and the retry logic increases message load.

- Since transactions are queued at the leader, concurrent client requests are delayed to ensure strong consistency across replicas.

## Ref:
- paxos: https://lass.cs.umass.edu/~shenoy/courses/677content/slides/spring25/Lec19.pdf