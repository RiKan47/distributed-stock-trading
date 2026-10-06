## Test Components and services
### Test frontend-service apis, funcionality
#### Test Lookup - GET /stocks/
Execute the following command from lab3 home directory to run test_lookup.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src_paxos/test/test_lookup.py
    ```
- ![Test lookup](images/test_lookup1.png)
#### Test Order - POST /orders
Execute the following command from lab3 home directory to run test_order.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src_paxos/test/test_order.py
    ```
- ![Test order](images/test_order.png)
#### Test GET /orders
Execute the following command from lab3 home directory to run test_order_verify.py:
(set FRONTEND_SERVICE_HOST and FRONTEND_SERVICE_PORT as per the frontend service hosted information.)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3.exe src_paxos/test/test_order_verify.py 
    ```
- ![Test order verify](images/test_order_verify.png)
### Test catalog-service
  - ```bash
    SERVICE_HOST=localhost SERVICE_PORT=6170 python3 src_paxos/test/test_catalog_service.py 
    ```  
- ![Test catalog service](images/test_catalog_service.png)

### Test order-service
  - ```bash
    SERVICE_HOST=localhost SERVICE_PORT=6175 python3 src_paxos/test/test_order_service.py
    ```
- ![Test order service](images/test_order_service.png)

## Test Cache
Caching implemented using LRU.

Execute the following command from lab3 home directory to run test_frontend_lru.py:
```bash
python3 src_paxos/test/test_frontend_lru.py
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

## Test Replication
Use the following command to run client:
(Set FRONTEND_SERVICE_HOST, FRONTEND_SERVICE_PORT to frontend service hosted IP and port, set num-clients to number of clients to simulate, set max-reqs to number of request to be sent by each client)
  - ```bash
    FRONTEND_SERVICE_HOST=localhost FRONTEND_SERVICE_PORT=5001 python3 src_paxos/client/client.py --num-clients=3 --max-reqs=4 --prob=0.8
    ```

Each order service replication has its own datafile, here orders1.csv is for order service replication 1 and orders2.csv, orders3.csv similarly are for order service replication 1 and order service replication 2.

- Present data files output:
    - ![datafiles_init](images/test_replication_init.png)

- Client output:
    - ![Client output](images/test_replication_client.png)

- Data files output after client requests:
    - ![Client output](images/test_replication_req.png)


## Test Fault Tolerance

## Part 4 Test cases:
###

### 
