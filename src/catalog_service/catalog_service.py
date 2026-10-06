import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.rpc import JSONReader, RPCError, call as rpc_call
from shared.ledger import TradeLedger
ledger = None
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import json
import os
import csv
from readerwriterlock import rwlock
import requests

# Configuration
config = {
    "HOST": "172.17.0.3", # catalog host
    "PORT": 6170,  # catalog port
    "CATALOG_FILE": "data/catalog.csv",
    "FRONTEND_SERVICE_HOST":"localhost",
    "FRONTEND_SERVICE_PORT": 6169,
    "USE_CACHE": True,
}

stock_names = ["GameStart","RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
               "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo","HomeDepotInc",
               "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc"]

# Refernce: https://pypi.org/project/readerwriterlock/

rw_lock = rwlock.RWLockFair()  # Fair Read-Write Lock


# In-memory stock catalog
catalog = {}


def init_catalog():
    global catalog
    
    fieldnames = ["name", "price", "quantity"]
    
    # check for the directory
    os.makedirs(os.path.dirname(config["CATALOG_FILE"]), exist_ok=True)
    
    if not os.path.exists(config["CATALOG_FILE"]):
        # file doesn't exist, write header and default values
        print("Catalog file does not exist. Writing default values.")
        save_default_catalog()
    else:
        # file exists, check the header and content in the file
        with open(config["CATALOG_FILE"], mode='r', newline='') as file:
            reader = csv.reader(file)
            rows = list(reader)  
            
            # file is empty
            if len(rows) == 0:  
                print("Catalog file is empty. Writing default values.")
                save_default_catalog()
            elif len(rows) == 1 and rows[0] == fieldnames:  # only header row present
                print("Catalog file only has a header. Writing default values.")
                save_default_catalog()
            else:
                print("Catalog file already contains data. No changes made.")


def save_default_catalog():
    global catalog
    stock_names.sort()
    for s in stock_names:
        catalog[s] = {"price":150.5, "quantity": 1000}
    fieldnames = ["name", "price", "quantity"]
    os.makedirs(os.path.dirname(config["CATALOG_FILE"]), exist_ok=True) # safe check to create the directory/file
    with rw_lock.gen_wlock():
        with open(config["CATALOG_FILE"], mode='w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            for name, details in catalog.items():
                writer.writerow({
                    "name": name,
                    "price": details["price"],
                    "quantity": details["quantity"]
                })

    print(f"Catalog saved to {config['CATALOG_FILE']}")

# Load catalog data from CSV file
def load_default_catalog():
    global catalog
    if not os.path.exists(config["CATALOG_FILE"]):
        print("Catalog file not found, initializing with empty catalog.")
        return

    with rw_lock.gen_rlock():
        with open(config["CATALOG_FILE"], mode='r') as file:
            reader = csv.DictReader(file)
            catalog = {row["name"]: {"price": float(row["price"]), "quantity": int(row["quantity"])}
                       for row in reader}

# Fetch stock details
def get_stock_details(stock_name):
    return ledger.lookup(stock_name)

def trade(order_data):
    response = ledger.trade(order_data.get("request_id"), order_data.get("name"), order_data.get("type"), order_data.get("quantity"))
    if "data" in response and config["USE_CACHE"]:
        try:
            invalidate_cache_fe_req(order_data["name"])
        except requests.RequestException as error:
            # The ledger has committed. Cache invalidation is best effort;
            # the frontend also expires cached lookups after one second.
            print(f"Cache invalidation failed after commit: {error}")
    return response

def invalidate_cache_fe_req(stock_name):
    host = config["FRONTEND_SERVICE_HOST"]
    port = config["FRONTEND_SERVICE_PORT"]
    url = f"http://{host}:{port}/invalidate/{stock_name}"
    requests.delete(url, headers={"Connection-Timeout": "10"}, timeout=3)

# Handle stock update (increment or decrement based on order type)
def update_stock(order_data, action):
    return {"error": {"code": 400, "message": "Use the trade operation with an idempotency key"}}

def handle_lookup(req_data):
    stock_name = req_data.get("name")
    stock_data = get_stock_details(stock_name)
    if stock_data:
        return {"data": stock_data}
    else:
        return {"error":{"code":404, "message":"Stock not found"}}

# Handles client requests
def handle_client(c, addr):
    print(f"New client connected: {addr} on thread {threading.current_thread().name}")
    c.settimeout(5)
    reader = JSONReader(c)
    while True:
        try:
            parsed_command = reader.read(command=True)
            if parsed_command is None:
                break
            action, req_data = parsed_command

            if action.lower() == "lookup":
                response = handle_lookup(req_data)
            elif action.lower() == "trade":
                response = trade(req_data)
            elif action.lower() == "get_order":
                order = ledger.get_order(int(req_data["transaction_number"]))
                response = {"data": order} if order is not None else {"error": {"code": 404, "message": "Order not found"}}
            elif action.lower() == "orders_since":
                response = {"data": {"rows": ledger.orders_since(int(req_data.get("after", -1)), 100)}}
            elif action.lower() == "increase" or action.lower() == "decrease":
                response = update_stock(req_data, action.lower())
            else:
                response = {"error":{"code": 404, "message":"Invalid action"}}

            c.sendall(json.dumps(response).encode("utf-8"))

        except Exception as e:
            error_response = {"error": {"code": 500, "message":str(e)}}
            c.sendall(json.dumps(error_response).encode("utf-8"))
            break

    c.close()


def str_to_bool(s):
    return s.lower() in ('true', '1', 'yes', 'on', 't', 'y')

# Main function to start the catalog server
connection_slots = threading.BoundedSemaphore(100)


def serve_admitted_client(conn, addr):
    try:
        handle_client(conn, addr)
    finally:
        conn.close()
        connection_slots.release()


def main():
    global ledger
    config["CATALOG_FILE"] = os.getenv("CATALOG_FILE", config["CATALOG_FILE"])

    init_catalog() # save the default catalog values in catalog is not present.

    load_default_catalog()  # Load catalog from CSV file on startup
    ledger_path = os.getenv("CATALOG_LEDGER_FILE", config["CATALOG_FILE"] + ".sqlite3")
    if not os.path.exists(ledger_path):
        # Avoid silently mixing an old CSV order history with new ledger IDs.
        for legacy_log in Path(config["CATALOG_FILE"]).parent.glob("orders*.csv"):
            with legacy_log.open() as stream:
                if sum(1 for _ in csv.reader(stream)) > 1:
                    raise RuntimeError("Existing CSV orders require deliberate migration; use a fresh data directory")
    seed = {name: {"name": name, **stock} for name, stock in catalog.items()}
    ledger = TradeLedger(ledger_path, seed)


    host = os.getenv("HOST")
    if host != "" and host!=None: config["HOST"] = host
    host = config["HOST"]
    port = os.getenv("CATALOG_SERVICE_PORT")
    if port != "" and port != None: config["PORT"] = int(port)
    port = config["PORT"]

    fehost = os.getenv("FRONTEND_SERVICE_HOST")
    if fehost != "" and fehost!=None: config["FRONTEND_SERVICE_HOST"] = fehost

    feport = os.getenv("FRONTEND_SERVICE_PORT")
    if feport != "" and feport != None: config["FRONTEND_SERVICE_PORT"] = int(feport)

    use_cache = os.getenv("FRONTEND_SERVICE_USE_CACHE")
    if use_cache != "" and use_cache != None: config["USE_CACHE"] = str_to_bool(use_cache)

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(5)
    print(f"Catalog Service listening on {host}:{port}")

    executor = ThreadPoolExecutor(max_workers=100)

    while True:
        c, addr = s.accept()
        if not connection_slots.acquire(blocking=False):
            c.close()
            continue
        executor.submit(serve_admitted_client, c, addr)

if __name__ == "__main__":
    main()
