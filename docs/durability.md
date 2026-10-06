# Durable trades and retries

In the default `src/` application, the catalog's SQLite ledger is authoritative for both inventory and committed trade results. SQLite uses WAL mode and `synchronous=FULL`; one transaction reads and updates stock quantity and stores the trade's stable request ID, body fingerprint, transaction number, and response. Order-service CSV files are fsynced projections that can be rebuilt from the ledger. This gives atomic inventory-plus-order state within the catalog database. It does not replicate that database across hosts or make the catalog highly available.

## Submit or retry a trade

Start a fresh local stack with `docker compose -f compose.yaml up --build -d --wait`. The frontend listens on `127.0.0.1:5001`. Every `POST /orders` must carry a unique `Idempotency-Key` for the logical trade. It must be a nonempty ASCII HTTP token of at most 128 characters.

```bash
curl -i http://127.0.0.1:5001/stocks/GameStart
curl -i -X POST http://127.0.0.1:5001/orders \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: trade-2026-10-06-001' \
  -d '{"name":"GameStart","quantity":1,"type":"buy"}'
```

If the client does not receive the result, retry the exact trade with the exact same key. A duplicate receives the original saved result and does not change inventory again:

```bash
curl -i -X POST http://127.0.0.1:5001/orders \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: trade-2026-10-06-001' \
  -d '{"name":"GameStart","quantity":1,"type":"buy"}'
```

Reusing that key with a different trade body returns HTTP 409. A missing or malformed key returns HTTP 400.

## What each failure means

| Event | Client result | State and retry behavior |
|---|---|---|
| Request cannot connect before it is sent | Bounded failover may try another order node | No catalog trade was requested by that attempt. |
| Request may have reached the catalog but the reply is lost | HTTP 503 with an unknown-outcome message | The trade may or may not be committed; retry the same body with the same key. |
| Catalog commits, then order node crashes before writing its CSV row | HTTP 503 can be returned | Inventory and trade result remain committed together; same-key retry returns the saved result. The missing CSV projection is rebuilt from the ledger. |
| Same key arrives with a different body | HTTP 409 | No second trade is applied. Use a new key only for a new intended trade. |
| Catalog process restarts | Service returns after reopening the ledger | SQLite preserves inventory, request keys, and saved results. |

The [recorded durability walkthrough](durability-demo-output.txt) injects a crash after catalog commit but before the order CSV projection. It retries through another replica, tries a conflicting body, restarts the catalog, and rebuilds the crashed replica's log.

## Storage and limits

For the container setup, the catalog database lives in the new `ledger-data` named volume with the order projections. The phase 02 `trading-data` volume is left untouched, so old CSV files are not mixed with new ledger transaction IDs. `docker compose -f compose.yaml down` preserves `ledger-data`; `docker compose -f compose.yaml down -v` deletes it. The initial catalog CSV seeds a ledger only when that database is first created. Existing CSV order histories require a deliberate migration; they are not silently imported.

The ledger is one SQLite authority, so catalog loss or unavailability blocks new trades. It does not provide quorum commit, consensus failover, or high availability. The cache has best-effort invalidation, a one-second TTL, and an invalidation generation check; no linearizable cached-read guarantee is claimed. The phase 04 changes apply to `src/`, not the experimental `src_paxos/` path.
