# Design Document
All the code related to lab3 (without paxos) is in `/src` folder, all the paxos code (all other components too) is in `/src_paxos` folder.

## Initialization
### Introduction/Objective
Basic requirements for lab3 are implemented, lab2 code is reused for this. Dockerfiles and docker-compose.yml are used to bring up (or down) all the services. Each service has its own container. Data persists after the container/s restart or shutdown and brought up, data directory on the host machine is mounted as volume to catalog and order services to achieve data persistence. A custom bridge network is being used for containers to communicate with each other.

### Overview
- The catalog contains the following 15 valid stocks: "GameStart", "RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo", "HomeDepotInc", "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc". Each stock has an initial volume of 1000.
- Front-end service is hosted on `frontend`(container localhost) and port `5000`(taken as input from environment variable) of the container and this is forwarded to `localhost` and port `5001` of host machine. Front-end service takes Catalog-service, Order-service IP address and PORT details as environment variables. Front-end service exposes three REST APIs here:
    - `GET /stocks/<stock_name>`: Socket message following HTTP GET convention is implemented. For a successfull stock lookup, a json object containing `data` as key and and a inner json object with `name`, `price`, `quantity` key-values as values is returned as response. For a failed stock lookup, a json object containing `error` as key and an inner json object with `code`, `message` key-values as values is returned as response.
    - `POST /orders`: Socket message following HTTP POST convention is implemented. A json object containing `stock_name`, `quantity`, `order_type` is sent in POST request. For a succesful order, a json object containing a higher-level object `data` as key and a inner json object with `transaction_number` as key is returned as reponse. For a failed order request, a json object containing `error` as key and an inner json object with `code`, `message` key-values as values is returned as response.
    - `GET /orders/<order_number>`: Socket message following HTTP GET convention is implemented. `order_number` is present in the GET request. For a succesfull GET orders request a json object with higher-level `data` key and an inner json object with `number`, `name`, `type`, `quantity` key-values as values is returned as reponse. These are the details of trasaction `order_number`.
    - Thread-per-client based on `Connection-Timeout` header is implemented.
- Catalog service is hosted on `catalog`(container localhost) and port `6170`(taken as input from environment variable) of the container and this is forwarded to `localhost` and port `6170` of host machine. Catalog-service takes Front-end service host IP and PORT as environment variables. Catalog service has three endpoints, `lookup`, `increase` or `decrease`. Catalog processes requests that are in the form of `action:{payload}`, where action is lookup or increase or decrease and payload is required data for a action. `lookup` is called from frontend and `increase` or `decrease` are called from order-service.
    - Thread-per-request model is implemented for catalog service.
- Order service is hosted on `order`(container localhost) and port `6175`(taken as input from environment variable set in docker-compose.yml) of container and this is forwarded to `localhost` and port `6175` of host machine. Order service takes front-end service and catalog-service IP and port info as environment variables. Order service has mainly three endpoints `buy`, `sell` and `get_order`. Requests are received as socket messages in the form of `action:{payload}`.
    - Thread-per-request model is implemented for order service.
- Client takes front-end service IP, PORT as environment variables; number of clients (num-clients), maximum number of requests (max-reqs) and probability of followup order request (prob) can be given as input parameters. Client first queries the front-end service with a random stock and then makes a followup trade request with probability p (prob). Also, for all the successful order requests, order query request is performend to verify local order info and server order info. A thread-per-session model is implemented in the client. All the requests from each client are processed using the same connection.
 
## Part 1 Caching Design

### Introduction/Objective
Objective of Part1 of this lab is to implement an in-memory cache in frontend service to reduce the latency of stock lookup query/requests. Consistency between cache and the catalog service is maintained by implementing a server-push mechanism. A cache replacement policy - Least Recently Used (LRU) is implemented to manage the cache size effectively. Cache size and enable/disable Cache is configurable in docker-compose.yml file with environment variables. 

### Overview/Architecture
#### Front-end Service
- Handles client HTTP requests for stock lookup (GET /stocks), orders (POST /orders), order retrieval ( GET /orders).
- Maintains an in-memory LRU cache for stock lookups.
- Forwards cache misses to the catalog service.
- Exposes an endpoint for cache invalidation ( `DELETE /invalidate/<stock-name>`), catalog-service uses this endpoint to send cache invalidate requests when a catalog update happens (order request is placed for a stock).
- LRU cache size is configurable at the start of the system by modifying `FRONTEND_SERVICE_CACHE_SIZE` environment variable under frontend service in `docker-compose.yml` file. Similarly Caching i.e, LRU here can be enabled or disabled by modifying `FRONTEND_SERVICE_USE_CACHE` under both frontend service and catalog service in `docker-compose.yml` file.
- initiates leader election at the server startup and it maintains the current leader details and propogates the leader information in all order replicas when needed.
#### Catalog Service
- Processes `lookup` requests from front-end service and `increase` or `decrease` requests from order-service.
- When an order-service request is processed, an invalidation request is sent to front-end service to evict the ordered stock from the in-memory cache.

#### Cache Replacement Policy
- Least Recently Used (LRU), policy is implemented for cache eviction.
    - Cache size is configurable from environment variable FRONTEND_SERVICE_USE_CACHE (can be set in docker-compose.yml)
    - As per LRU when cache is full and cache miss happens, least recently used stock entry is evicted and the current stock lookup info is added to cache.
    - Cache size is configurable, cache size less than number of stocks is used.

#### Cache Invalidation Flow

Stock lookup and Order placement are happening in the following steps:

1. Client requests **stock info** from the frontend with `GET /stocks/<stock_name>` request.
2. Frontend checks LRU cache and if stock info is present in cache(cache hit), returns the cached data and if stock info is not present in cache(cache miss), a request is sent to catalog service and for a successful lookup, data from catalog service is stored in the cache.
3. Client places a order request to the frontend with `POST /orders`.
4. Frontend forwards order to order_service, order_service processes and forwards a `increase` or `deacrease` request to catalog service. 
5. Catalog service processes the `increase` or `decrease` request and then sends a invalidate request (`DELETE /invalidate/<stock_name>`) to frontend service (server-push technique). A response is sent back to order-service which then logs the order info to orders.csv
6. Frontend upon receiving the invalidate request from catalog-service removes the stock from its cache. Cache consistency is maintained as per this invalidation flow.
### Configuration
- FRONTEND_SERVICE_USE_CACHE, FRONTEND_SERVICE_CACHE_SIZE are set in the docker-compose.yml so that these are passed as environment variables to front-end service. FRONTEND_SERVICE_USE_CACHE is passed to catalog-service as well.

### Limitations
- It is possible that there could be a lookup request that gets dirty data from cache, when there is a concurrent lookup happening along with a order request on the same stock. But the chance of this happening is very rare.




## Part 2 Replication Design

### Introduction/Objective
Objective of part 2 of this lab is to ensure **fault tolerance** and **durability** for order data in the Stock Bazaar system. This is achieved by replicating the order service across multiple nodes (replicas). If any replica crashes or becomes unavailable, no order information is lost and the system can continue to operate by promoting another replica as leader. The design uses a single-leader (leader-follower) replication model.

### Overview/Architecture
#### Order Service Replicas
- Each replica runs independently with its own order log file.
- Each replica has a unique ID and is reachable at a unique address/port.
- One replica (highest unique ID) is the leader, others are followers.
- Replicas can recover missed transaction after a crash by syncing with the leader once the replica is up again.
- Reader-writer locks are used for thread safety.
- LRU cache is being used to store recent transactions, to prevent logging duplicate transactions and maintaining idempotency. Cache size can be configured based on the load to avoid duplicates.
#### Leader Replica
- Handles all client trade and order query requests.
- Successfull trades are logged and are also propogated to the followers that then log these orders such that consistency is maintained.

#### Follower Replicas
- New order entries are received from leader and are logged.
- When the leader crashes, this replica can be selected as leader if its unique ID is the highest (this is handled by frontend service)
#### Frontend Service / Leader Election
- Sends ping (to check if order service is up) to all replicas and determines the leader (highest unique ID among active order-service)
- Forwards all trade and order query requests to the leader only.
- Sends a message to all replicas of the current leader's ID.
- when the frontend detects a crash of order service it initiates the leader election algo again and picks the one with highest ID. 
- Frontend exposes an API so that order replicase can get the current leader informaton. `GET:order_leader`
- Additional periodic check is added, on top of dynamic leader election. frontend periodically(time can be adjusted based on load and requirements) pings the current leader and this initiates leader election in case of leader crash.

### Configuration
- ORDER_SERVICE_ID, ORDER_REPLICA_URLS, REPLICA_IDs, frontend service, catalog service IP addresses and port are set via environment variables.
- Each replica uses its own persistent order log file (order1.csv for replica 1 and similarly for replica2 and replica3)

### Replication flow

#### Application Startup
- Application bootup is followed by catalog service startup.
- Each replica (three replicas) initializes with a unique ID and with its own order log file.
- Frontend service pings all replicas, checks if order-service is available and selects the highest unique ID order service as leader.
- Frontend sends a message to order service replicas about selected leader.

#### Normal Operation
- Frontend forwards all trade or order query requests to the leader
- Leader processes the requests, then updates its log and then propagates changes to the other replicas.
- Follower replicas receive updates from leader and update their own log files.
- Data consistency is maintained in this way.

### Limitations and Assumptions:
- The order of transaction_number in order log is not guaranteed to be same in all replicas.
- All the order files are expected to be in proper csv format at the time of application startup. Additionally, If the files are not found each service will create a new order file. This applies to catalog file as well. Catalog intitates with all default values of stock quantity as 1000 for all 15 stocks.
---

## Part 3 - Fault Tolerance
### Introduction/Objective
Objective of part 3 is to keep the system operational and consistent even when any order service crashes (including the leader). The system must continue to process trade and query requests correctly after failures, and any replica that recovers from crash must synchronize and recover all missed order data. This is achieved by replication, recovery meachanism and leader selection. 

### Overview/Architecture
- System tolerates crash failures by using replication, recovery mechanism and leader selection.
- Recovery is done automatically when a order service bootsup.
- The recovered node fetches all the missed trasactions from the current leader.

#### System components
- Order Service Replicas:
    - Three order service nodes, each with a unique ID and its own order log file (for data persistence) are implemented. Replica with highest unique ID is selected as the leader node.
    - LRU cache is being used to prevent duplicate transactions.
- Frontend Service:
    - Handles client requests, maintains a list of all order replicas, and is responsible for leader selection.
- Catalog Service:
    - Maintains stock data and handles updates.
#### Fault Tolerance Mechanisms:
1. Replication:
    - Each order is logged on all replicas. Leader handles all log writes and propagates new orders to followers, this maintains consistency across replicas so that when a failure happens, a system can recover - as part of recovery the node can fetch all transactions from current leader and then continue to listen order logs from the leader as usual and be consistent.
2. Leader Crash:
    - Frontend pings replicas to find the responsive order service with the highest ID.
    - When leader crashes, frontend selects a new leader (next highest order service ID that is responding) and the selected leader info is sent to all replicas. Leader selection is done only when current leader crashes.
    - Now, all trade and query requests are forwarded to the new leader which then propagates to the followers(in the case of trade requests only for logging consistency).
3. Failure Detection - New leader election - routing requests to new leader:
    - when the frontend detects a crash of order service it initiates the leader election algo again and picks the one with highest ID. 
    - Using locks, frontend manages to allow only one thread to initiate election and the other failed order service requests at the time of leader election waits until the lock is released.
    - The waiting requests and new requests will be routed to the newly elected leader.
    - In this way the requests/client will not see any error as the requests as retries internally. (might see a slight delay until the election happens but that's is negligible)
    - The frontend keeps the update leader information and propogated the leader information to the order replicas when needed.
    - Frontend exposes an API so that order replicase can get the current leader informaton. `GET:order_leader`
4. Crash recovery and syncronization:
    - When a replica restarts (or bootsup), it checks its order log for highest transaction number logged in the server.
    - It then requests all orders it missed (since its highest transaction number logged) from the current leader and appends them to its log, ensuring consistency.
    - second recovery step (just a safe step) is done at the time of first API call for the recovered node so that we don't miss any transaction. LRU cache is used to avoid duplicates and maintain idempotency. 

Example: 
- If replica 3 (current leader) crashes, replica 2 is selected as new leader. Replica 2 stays as the leader even when replica 3 recovers and syncronizes ( recovery is done when replica 3 restarts and missed transactions are fetched from replica 2 - new leader).

### Configuration
- ORDER_REPLICS_URLS, ORDER_SERVICE_ID are set via environment variables.
- Each replica maintains a orders.csv file (orders<unq_id>.csv) for persistent storage.
- Frontend handles the leader election (selects the highest ORDER_ID replica) when the current leader crashes.
- When a order service replica bootsup, it attempts to recover missed transactions from the leader.
### Limitations and Assumptions
- Byzantine faults are not handled.
- There may be some lag behind the leader until updates are propagated and recovery completes. (it's almost negligible)
- All the order files are expected to be in proper csv format at the time of application startup. Additionally, If the files are not found each service will create a new order file.
- All the 3 order files should be same at the time of application startup. The recovery is possible when there is an active leader already up and running to fetch the missed transactions.
- So to simulate crash / recovery , first application needs to be started and then any order replica can be turned down (including leader). When ever the frontend detects crash of leader from order requests, the front end will take care of dynamic leader election as mentioned above.
- And when the crashed server restarts, the recovery is automatic and it fetches missed transactions from the highest number logged in it's file as mentioned above.

## Part 4 - Testing and Evaluation with Deployment on AWS
### Introduction/Objective
Objective of part 4 is to test and evaluate the microservices by deploying the application in AWS. Latency seen by each client (running 5 clients) for different types of requests is to be plotted against increasing followup trade order probability. Testcases

### [Evaluation Doc](evaluation.md)

### Performance Test
- 5 clients are run on local machine.
- aws ec2 instance ip is captured after running an instance from the image created previously, probability p of followup trade orders is varied from 0 to 100% with an increment of 20%.
- Plot of latency of different types of request vs probability p is captured twice, once with caching turned on and another with caching turned off.
- Cache replacement in action is captured in [part4_test_output.md](../src/test/part4_test_output.md) file along with other outputs.
- peformance test implemented in `/src/test/perf_test.py` file.

## Part 5 - Optional part for extra credit - Consensu using paxos
### [Paxos](paxos.md)

## APIs:
    - This is high level overview of APIs since the labs focus is on caching, replication, fault tolerance, paxos.
    - The core APIs are similar to lab2. additional APIs are added as per lab3 requirements.
    - Frontend uses REST API format like lab2, while other services uses raw sockets.
### Frontend:
    - `GET` `/stocks/<stock_name>` stock lookup. returns stock details based on the input stock name.
    - `GET` `/orders/<txn_no>` get order details based on the id.
    - `GET` `/order_leader` internal service call: used by order replicas to get current leader info.
    - `POST` `/orders` ("name", "quantity", "type") as in put to put a trade request.
    - `DELETE` `/invalidate/<stock_name>` internal service call: used to invalidate cache when there is a successful trade request.
### Order Service:
    - "buy":  to handle buy order.
    - "sell": to handle sell order.
    - "get_order":  get order data based on the input txn id.
    - "set_leader":  set/update current leader info as leader might get updated (call from frontend)
    - "ping":  get replica id: call form frontend: order service returns it's id. (frontend uses for leader election)
    - "add_order": add order to it's log file. this is the api call from current leader to write the order data in followers to maintain replication and cosistency.
    - "get_transactions": input is the a txn number, this is a call from a recovering node to the current leader to get all txns next to the input txn id, so that the recovering node can write all these missed txns in their logs and be consistent. 

### Catalog Service:
    - "lookup": this is for stock data lookup. return stock data from catalog based on the input stock name.
    - "increase": this is from "sell" order call form order service, to the increment of stock quantity. 
    - "decrease": this is from "buy" order call form order service. to reduce the stock quantity. 



## References
- lablet5: https://github.com/umass-cs677-current/spring25-lablet5-rmanimeli,
- lab2: https://github.com/umass-cs677-current/spring25-lab2-spring25-lab2-chaitanya1812-rmanimeli, 
- lab0: https://github.com/umass-cs677-current/spring25-lab0-rmanimeli
- https://alexanderell.is/posts/websockets-from-scratch/
- https://www.internalpointers.com/post/making-http-requests-sockets-python
- socket timeouts: https://www.reddit.com/r/learnprogramming/comments/v3gl2k/python_socket_connection_settimeout/
- election lock: https://docs.python.org/3/library/threading.html#threading.Lock.acquire
- https://pypi.org/project/readerwriterlock/
- paxos: https://lass.cs.umass.edu/~shenoy/courses/677content/slides/spring25/Lec19.pdf
