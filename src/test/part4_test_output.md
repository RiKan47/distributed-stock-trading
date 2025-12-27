## Test Components and services
### Test frontend-service apis, funcionality
#### Test Lookup - GET /stocks/
Execute the following command from lab3 home directory to run test_lookup.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src/test/test_lookup.py
    ```
- ![Test lookup](images/test_lookup1.png)
#### Test Order - POST /orders
Execute the following command from lab3 home directory to run test_order.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src/test/test_order.py
    ```
- ![Test order](images/test_order.png)
#### Test GET /orders
Execute the following command from lab3 home directory to run test_order_verify.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3.exe src/test/test_order_verify.py 
    ```
- ![Test order verify](images/test_order_verify.png)
### Test catalog-service
  - ```bash
    SERVICE_HOST=localhost SERVICE_PORT=6170 python3 src/test/test_catalog_service.py 
    ```  
- ![Test catalog service](images/test_catalog_service.png)

### Test order-service
  - ```bash
    SERVICE_HOST=localhost SERVICE_PORT=6175 python3 src/test/test_order_service.py
    ```
- ![Test order service](images/test_order_service.png)

## Part 1 - Test Cache
Caching implemented using LRU.

Execute the following command from lab3 home directory to run test_frontend_lru.py, (FRONTEND_SERVICE_CACHE_SIZE to be modified to 3 in docker-compose.yml file):
```bash
python3 src/test/test_frontend_lru.py
```

- Cache implementation tested and verified from code flow comments in test_frontend_lru.py (expected outputs) and frontend-service docker logs (actual outputs)
    - Cache miss, cache hit verified
    - Cache full verified
    - Cache ordering verified
    - Cache entry invalidate verified

Outputs :
- Stocks information :
    - ![test-lru-0](images/test_lru_0.png)

- frontend-service docker logs (actual outputs):
    - ![test-lru-1](images/test_lru_1.png)

    - ![test-lru-2](images/test_lru_2.png)

    - ![test-lru-3](images/test_lru_3.png)

- client running on deployed application, succesfull order requests and lookups and get order:
  - ![alt text](images/clinet_dep.png)
  
Application Deployed on AWS instance
- Stocks informantion and frontend-service docker logs, cache related logs, look up from cache, add to cache cache miss, cache full, cache eviction based on LRU policy:
  - ![test_lru1](images_dep/test_lru1.png)
  - ![test_lru2](images_dep/test_lru2.png)
## Part 2 - Test Replication
Use the following command to run client:
(Set FRONTEND_SERVICE_HOST, FRONTEND_SERVICE_PORT to frontend service hosted IP and port, set num-clients to number of clients to simulate, set max-reqs to number of request to be sent by each client)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src/client/client.py --num-clients=3 --max-reqs=4 --prob=0.8
    ```

Each order service replication has its own datafile, here orders1.csv is for order service replication 1 and orders2.csv, orders3.csv similarly are for order service replication 1 and order service replication 2.

- Present data files output:
    - ![datafiles_init](images/test_replication_init.png)

- Client output:
    - ![Client output](images/test_replication_client.png)

- Data files output after client requests:
    - ![Client output](images/test_replication_req.png)

- Order log sequence is not guaranteed and order logs being same across replicas is not guaranteed ( orders can be logged in different order)
  - ![output_nopaxos](images/output_nopaxos.png)

Application deployed on AWS instance:
```bash
FRONTEND_SERVICE_HOST=18.206.175.86 FRONTEND_SERVICE_PORT=5001 python3 src/client/client.py --max-reqs=5 --prob=0.9 --num-clients=4
```
  - present data files output:
    - ![test_repl](images_dep/test_repl.png)
  - client output:
    - ![test_repl_c](images_dep/test_repl_c.png)
  - data files output after client requests:
    - ![test_repl_e](images_dep/test_repl_e.png)

## Part 3 - Test Fault Tolerance
- Init State
  ![FT Init](images/ft_init.png)
- Order replicas all up
  ![FT all up](images/ft_all_up.png)
- Leader down (Order2 becomes the new leader)
  ![FT leader 3 down](images/ft_leader3_down.png)
- Leader 2 elected
  ![Leader 2 elected](images/test_leader_elected_2.png)
- Order service replica 3 recover
  ![ft_3_recover](images/ft_3_recover.png)
- Order service replica 2 down (order 3 becomes leader)
  ![ft_2_down](images/ft_leader2_down.png)
- Order service replica 2 recover (order 3 is the leader)
  ![ft_2_recover](images/ft_2_recover.png)


Application deployed on AWS instance:
- Init state
  - ![test_ft_init](images_dep/test_ft_init.png)
- Order replica 3 down while client requests ongoing.
  - ![ft_3_down](images_dep/ft_3_down.png)
- Order replica 2 being selected as leader (frontend logs)
  - ![ft_3_down_leader](images_dep/ft_3_down_leader_sel.png)
- Order replica 3 recover ( order 2 is still leader)
  - ![ft_3_reco](images_dep/ft_3_recover.png)
- Order replica 2 down
  - ![ft_2_down](images_dep/ft_2_down.png)
- Order replica 3 being selected as leader (docker frontend logs)
  - ![ft_2_down_leader](images_dep/ft_2_down_leader_sel.png)


## Part 5 - Test Paxos case
- Order log current. (VS code comparator outputs captured - order3.csv<->order2.csv and order3.csv<->order1.csv)
![Paxos-init](images/paxos_init.png)

- Order log after some requests (20 clients, 15 reqs per client, 0.9 probability of follow up order)
![Paxos-repl](images/paxos_repl.png)

- Order log working working properly even when a order service is down.
![Paxos-3down](images/paxos_3down.png)

- Order log for order3 recovered after order 3 recovers.
![Paxos-3up](images/paxos_3reco.png)

- Order servic3 working with Paxos, (paxos_prepare), (paxos_accept), (paxos_learn) prints
  - ![Paxos-proc](images/paxos_proc.png)
  - ![Paxos-procl](images/paxos_procl.png)
