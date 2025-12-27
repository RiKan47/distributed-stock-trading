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
    # use read lock
    with rw_lock.gen_rlock():
        stock = catalog.get(stock_name)
        if stock:
            return {"name": stock_name, "price": stock["price"], "quantity": stock["quantity"]}
        return None

def update_catalog(stock_name, quantity):
    fieldnames = ["name", "price", "quantity"]

    # Open the CSV file and read all rows
    with open(config["CATALOG_FILE"], mode='r', newline='') as file:
        rows = list(csv.DictReader(file))

    # Find and update the specific stock's quantity
    updated = False
    for row in rows:
        if row["name"] == stock_name:
            row["quantity"] = quantity  # Update the quantity
            updated = True
            break

    if updated:
        # Overwrite the CSV file with updated rows
        with open(config["CATALOG_FILE"], mode='w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Catalog updated for stock: {stock_name}")
    else:
        print(f"Stock {stock_name} not found in catalog.")

def invalidate_cache_fe_req(stock_name):
    host = config["FRONTEND_SERVICE_HOST"]
    port = config["FRONTEND_SERVICE_PORT"]
    url = f"http://{host}:{port}/invalidate/{stock_name}"
    requests.delete(url, headers={"Connection-Timeout": "10"})

# Handle stock update (increment or decrement based on order type)
def update_stock(order_data, action):
    stock_name = order_data.get("name")
    quantity = order_data.get("quantity")
    trade_type = action

    quantity = int(quantity)
    if quantity <= 0: 
         return {"error": {"code":400, "message":"Bad Request: Order quantity should be valid"}}

    print("update stock request : ", stock_name, quantity, trade_type)

    if stock_name not in catalog:
        return {"error": {"code":404, "message":"Stock not found"}}
    
    # use write lock
    with rw_lock.gen_wlock():  # Use write lock to update the catalog
        stock = catalog[stock_name]
        if trade_type == "decrease":
            if stock["quantity"] < quantity: return {"error":{"code":422,"message":"Not enough stock to buy"}}
            stock["quantity"] -= quantity
        elif trade_type == "increase":
            stock["quantity"] += quantity
        else:
            return {"error": {"code":404,"message":"Invalid trade type"}}
        
        # Update the specific row in the catalog file after modifying the stock
        update_catalog(stock_name, stock["quantity"])

        # invlidate cache in FE
        if config["USE_CACHE"]: invalidate_cache_fe_req(stock_name)
        
    return {"status": "Stock updated", "name": stock_name, "new_quantity": stock["quantity"]}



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
    while True:
        try:
            request = c.recv(1024)
            if not request:
                print(f"closing connection with client: {addr} on thread {threading.current_thread().name}")
                break

            # Parse the action and payload.
            # "lookup:{"name": "GameStart"} {"data": {"name": "GameStart", "price": 150.5, "quantity": 100}}
            # "increase:{"name": "GameStart", "quantity": 1}" {"status": "Stock updated", "name": "GameStart", "new_quantity": 101}
            # "decrease:{"name": "GameStart", "quantity": 1}" {"status": "Stock updated", "name": "GameStart", "new_quantity": 99}
            request = request.decode("utf-8").strip()
            print("curr-action", request)
            action, payload = request.split(":",1)
            req_data = json.loads(payload)
            # print("curr-action", action, req_data)

            if action.lower() == "lookup":
                response = handle_lookup(req_data)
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
def main():
    config["CATALOG_FILE"] = os.getenv("CATALOG_FILE", config["CATALOG_FILE"])

    init_catalog() # save the default catalog values in catalog is not present.

    load_default_catalog()  # Load catalog from CSV file on startup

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
        executor.submit(handle_client, c, addr)

if __name__ == "__main__":
    main()
