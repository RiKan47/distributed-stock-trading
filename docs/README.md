## Howto

### Requirement
- python3 (also install the packages from requirements.txt)
- install docker, docker compose
- aws cli to check for aws deployment. 

### Run Command
- Complete application is containerized, dockerfiles for respective service are included in root directory.
- A `build.sh` script file is also included in the same root directory. Use command to bring up the application:
    ```bash
    ./build.sh
    ```
- Or, docker-compose.yml can also be used for this
    ```bash
    docker-compose up -d --build
    ```
#### Cache control
- Environment variables are used to control cache.
    - `FRONTEND_SERVICE_USE_CACHE` set this 1 to enable cache, or set it to 0 to disable cache. Note: Environment variable to be set in two places in `docker-compose.yml` file, once under frontend service, then under catalog service.
    - `FRONTEND_SERVICE_CACHE_SIZE`, this is used to set cache size to be used by frontend.
### Paxos control
- `build_paxos.sh` script can be used to start application with paxos. Cache control can be done in similar way as previous. `docker-compose.paxos.yml` file can also be used.
```bash
docker-compose -f docker-compose.paxos.yml
```
- `ORDER_SERVICE_USE_PAXOS` set this environment variable to `True` to enable Paxos, set this to `False` to disable Paxos in docker-compose.