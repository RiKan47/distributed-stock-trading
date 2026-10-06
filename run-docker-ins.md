
# run separately:



docker build -t catalog-service -f catalog_service.Dockerfile .

docker build -t order-service -f order_service.Dockerfile .

docker build -t frontend-service -f frontend_service.Dockerfile .

docker build -t client -f client.Dockerfile .

create a network:
docker network create my-lab3-network


docker run -d --name catalog-container --network my-lab3-network -p 6170:6170 \
  -v $(pwd)/data:/data \
  -e HOST=0.0.0.0 \
  -e CATALOG_SERVICE_PORT=6170 \
  -e CATALOG_FILE=/data/catalog.csv \
  catalog-service

docker run -d --name order-container --network my-lab3-network -p 6175:6175 \
  -v $(pwd)/data:/data \
  -e HOST=0.0.0.0 \
  -e ORDER_SERVICE_PORT=6175 \
  -e CATALOG_SERVICE_HOST=catalog-container \
  -e CATALOG_SERVICE_PORT=6170 \
  -e ORDER_LOG_FILE=/data/orders.csv \
  order-service


docker run -d --name frontend-container --network my-lab3-network -p 5001:5000 \
  -e HOST=0.0.0.0 \
  -e FRONTEND_SERVICE_PORT=5000 \
  -e CATALOG_SERVICE_HOST=catalog-container \
  -e CATALOG_SERVICE_PORT=6170 \
  -e ORDER_SERVICE_HOST=order-container \
  -e ORDER_SERVICE_PORT=6175 \
  frontend-service



docker run -d --name client-container --network my-lab3-network -p 4001:4000 \
  -v $(pwd)/src/client:/lab3/src/client \
  -v $(pwd)/src/test:/lab3/src/test  \
  -e FRONTEND_SERVICE_HOST=frontend-container \
  -e FRONTEND_SERVICE_PORT=5000 \
  -w /lab3 \
  client


docker stop client-container frontend-container order-container catalog-container

docker rm client-container frontend-container order-container catalog-container



# run all together using docker compose:

- run all servives:

    - if some files are changed: docker-compose up --build -d  

    - in general: docker-compose up -d

- stop and remove all services:
- docker-compose down