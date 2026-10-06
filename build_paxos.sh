#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker compose -p stock-trading-paxos -f compose.yaml -f compose.paxos.yaml up --build -d --wait
