#!/bin/bash

# Stop and remove existing containers using the Paxos Compose file
docker compose -f docker-compose.paxos.yml down

# Remove stopped service containers
docker compose -f docker-compose.paxos.yml rm -f

# Clean up unused Docker data
docker system prune -f

# Build the images and start the containers using the Paxos Compose file
docker compose -f docker-compose.paxos.yml up --build -d

echo "Build and deployment complete."

# Show running containers
docker ps

echo "Check above info for Docker containers' details."

echo " "


echo "-----------  lab3 with paxos   ------------"
