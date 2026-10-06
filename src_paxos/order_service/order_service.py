import socket
import threading
import json
import csv
import os
from concurrent.futures import ThreadPoolExecutor
from readerwriterlock import rwlock
import requests
from urllib.parse import urlparse
import time
from lru_cache import LRU
from queue import Queue
import uuid
# Refernce: https://pypi.org/project/readerwriterlock/
# ref: paxos: https://lass.cs.umass.edu/~shenoy/courses/677content/slides/spring25/Lec19.pdf

rw_lock = rwlock.RWLockFair()

# current_leader_id = -1


# Transaction counter
transaction_counter = -1
counter_lock = threading.Lock()



# Configuration for Order Service
config = {
    "HOST": "172.17.0.4",  # same host as frontend
    "PORT": 6175,          # different port for order service
    "CATALOG_SERVICE_HOST" : "172.17.0.3",
    "CATALOG_SERVICE_PORT" : 6170,
    "FRONTEND_SERVICE_HOST" : "172.17.0.2",
    "FRONTEND_SERVICE_PORT" : 6169,
    "ORDER_LOG_FILE": "data/orders.csv",
    "REPLICA_ID": -1,
    "LEADER_REPLICA_ID": -1,
    "ORDER_REPLICA_URLS" : "",
    "CURR_RECOVERED_TXNS" : set(),
    "FIRST_API_CALL": True, 
    "USE_PAXOS": True,
    "PAXOS_QUEUE_INITIATED": False,
    "order_ids_cache_size" : 200
}

order_ids_cache = LRU(config["order_ids_cache_size"])

# paxos data start
paxos_data = {  "curr_proposal_id": -1,
                "accepted_id": -1,
                "accepted_value": None}
MAX_RETRIES_PAXOS = 50
RETRY_DELAY_SECS_PAXOS = 0.25  # backoff delay between retries


# Queue to store incoming transactions at the leader
txn_queue = None

# Lock to ensure only one Paxos runs at a time
paxos_lock = threading.Lock()

# paxos data end

ORDER_SERVICE_ID_KEY = "ORDER_SERVICE_ID"

# transaction_number,name,type,quantity
Transaction_number_key = "transaction_number"
Transaction_name_key = "name"
Transaction_type_key = "type"
Transaction_quantity_key = "quantity"

# Catalog Service connection details
# CATALOG_SERVICE_HOST = "172.17.0.3"
# CATALOG_SERVICE_PORT = 6170  

def is_current_replica_the_leader():
    return config['REPLICA_ID'] == config['LEADER_REPLICA_ID']

def set_current_leader(data):
    config["LEADER_REPLICA_ID"] = int(data.get('id'))
    print(f"set leader in replica = {config['REPLICA_ID']}...leader = {config['LEADER_REPLICA_ID']}")

    # start paxos queue in the leader, if it's not done yet
    if is_current_replica_the_leader() and config['USE_PAXOS'] and not config['PAXOS_QUEUE_INITIATED']:
        print(f"starting paxos worker from the leader replica {config['LEADER_REPLICA_ID']}...")
        config['PAXOS_QUEUE_INITIATED'] = True
        global txn_queue
        txn_queue = Queue()
        threading.Thread(target=paxos_worker, daemon=True).start()

    return {"data" : {"message":"leader successful"}}

def get_replica_id():
    return {"data" : {"id":config["REPLICA_ID"]}}


def call_catalog_service(action, stock_name, quantity):
    # Call the catalog service to update stock.
    # action is either "decrease" for a buy or "increase" for a sell.
    payload = json.dumps({"name": stock_name, "quantity": quantity})
    message = f"{action}:{payload}"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.connect((config["CATALOG_SERVICE_HOST"], config["CATALOG_SERVICE_PORT"]))
        sock.sendall(message.encode("utf-8"))
        response = sock.recv(1024).decode("utf-8")
        return json.loads(response)


def get_next_transaction_number():
    # Generate and return a unique, incremental transaction number
    global transaction_counter
    with counter_lock:
        transaction_counter += 1
        return transaction_counter

def keep_latest_transaction_number(txn_no):
    txn_no = int(txn_no)
    global transaction_counter
    with counter_lock:
        transaction_counter = max(txn_no, transaction_counter)

    


def log_order_to_file(transaction_number, stock_name, order_type, quantity):
    # Append a new order record to the order log file.
    row = [transaction_number, stock_name, order_type, quantity]
    # use write lock
    with rw_lock.gen_wlock():
        with open(config["ORDER_LOG_FILE"], "a", newline='') as file:
            writer = csv.writer(file)
            writer.writerow(row)
            print("write row done in replica : ", config['REPLICA_ID'], row)
    # keep_latest_transaction_number(int(transaction_number))

    # invalidate only if the current node is replica node
    if int(config["LEADER_REPLICA_ID"]) == int(config["REPLICA_ID"]):
        if config['USE_PAXOS'] == False:
            print("call replicas from leader...for stock", stock_name)
            propagate_to_other_replicas(row)
    
def log_buy_sell_order(stock_name, order_type, quantity):

    global transaction_counter
    with counter_lock:
        try:
            transaction_counter += 1
            transaction_number = transaction_counter
            if config['USE_PAXOS'] == False:
                log_order_to_file(transaction_number, stock_name, order_type, quantity)
                transaction_counter = max(transaction_number, transaction_counter) # keep_latest_transaction_number(int(transaction_number)) 
                return transaction_number
            ## paxos flow...
            row = [transaction_number, stock_name, order_type, quantity]
            print(f"adding txn to paxos queue {transaction_number}")
            txn_queue.put(row)
            return transaction_number
        except Exception as e:
            print("exception occurred at counter ", transaction_counter)
            return None

    
    
def add_order(data):
    try:
        if int(config["LEADER_REPLICA_ID"]) == int(config["REPLICA_ID"]): return {"data" : "success"}
        row = data.get('row')
        print("got request from leader...for stock", row, "replica", config["REPLICA_ID"])

        txn_id = int(row[0])
        if order_ids_cache.look_up(txn_id) != None:
            print(f"log order: txn id {txn_id} already added not adding again in the log_order flow")
            return {"data" : "success"}
        order_ids_cache.add_to_cache(txn_id, "")

        # if int(row[0]) in config["CURR_RECOVERED_TXNS"]:
        #     print(f"not replicating txn {row[0]} because it was part of recovered txns..not adding again")
        #     return {"data" : "success"}
        log_order_to_file(row[0], row[1],row[2],row[3])
        keep_latest_transaction_number(int(row[0]))
        # log_order(row[0], row[1], row[2], row[3], False)
        return {"data" : "success"}
    except Exception as e:
        print("this is the error"+str(e))
        return  {"data" : "failure"}

        
# def send_add_row_req(url, row_data):
#     # Call the order service
#     # action is "add_order" to add order entry
#     parsed = urlparse(url)
#     hostname = parsed.hostname
#     port = parsed.port 
#     payload = json.dumps({"row":row_data})
#     message = f"add_order:{payload}"
#     # f"{action}:{payload}"
#     # print("opening socket ...., ", hostname, port," from replica", config["REPLICA_ID"])
#     with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
#         sock.connect((hostname, port))
#         sock.sendall(message.encode("utf-8"))
#         response = sock.recv(1024).decode("utf-8")
#         return response

def handle_buy_order(order_data):
    # Process a buy order - decrease stock value
    stock_name = order_data.get("name")
    quantity = order_data.get("quantity")

    # Invalid quantity
    if quantity <= 0:
        return {"error":{"code": 422, "message":"Invalid quantity"}}

    # Call catalog service to decrease stock
    response = call_catalog_service("decrease", stock_name, quantity)
    if response.get("error"):
        return response
    # Only on success, generate transaction number and log the order
    # transaction_number = get_next_transaction_number()
    txn_no = log_buy_sell_order(stock_name, "buy", quantity)
    return {"data": {Transaction_number_key: txn_no}}


def handle_sell_order(order_data):
    # Process a sell order - increase stock value
    stock_name = order_data.get("name")
    quantity = order_data.get("quantity")

    # Invalid quantity
    if quantity <= 0:
        return {"error":{"code": 422, "message":"Invalid quantity"}}

    # Call catalog service to increase stock
    response = call_catalog_service("increase", stock_name, quantity)
    if response.get("error"):
        return response
    # Only on success, generate transaction number and log the order
    # transaction_number = get_next_transaction_number()
    txn_no = log_buy_sell_order(stock_name, "sell", quantity)
    return {"data": {Transaction_number_key: txn_no}}


def fetch_txn_by_transaction_number(transaction_number):
    with rw_lock.gen_rlock():
        with open(config["ORDER_LOG_FILE"], newline='') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row[Transaction_number_key] == str(transaction_number):
                    return row
    return None

def get_order(order_data):
    transaction_number = order_data.get(Transaction_number_key)
    if transaction_number == None: 
        return {"error":{"code": 422, "message":"Invalid order number"}}
    try: 
        if int(transaction_number) < 0: 
            return {"error":{"code": 422, "message":"Invalid order number"}}
    except Exception as e:
            return {"error": {"code": 422, "message":"invalid order number: "+str(e)}}
            
    # fetch transaction:
    txn = fetch_txn_by_transaction_number(transaction_number)
    if txn == None:
        return {"error": {"code": 404, "message":"Transaction not found"}}
    return_txn = {"number": txn[Transaction_number_key], "name": txn["name"], "type": txn["type"], "quantity": txn["quantity"]}
    return {"data": return_txn} 

def get_all_txns_next_to_id(data):
    transaction_number = data.get(Transaction_number_key)
    with rw_lock.gen_rlock():
        with open(config["ORDER_LOG_FILE"], newline='') as csvfile:
            reader = csv.DictReader(csvfile)
            rows = []
            for row in reader:
                if int(row[Transaction_number_key]) > int(transaction_number):
                        rows.append(row)
            print(f"returning {len(rows)} rows from get_all_txns_next_to_id from leader starting from txn id {transaction_number}", rows)
            return {"data": {"rows":rows}} 



def log_all_rows(rows):
    # Append a new order record to the order log file.
    # row = [transaction_number, stock_name, order_type, quantity]
    last_txn_id = -1
    
    with rw_lock.gen_rlock(), open(config["ORDER_LOG_FILE"], "a", newline='') as file:
        for r in rows:
            txn_id =  int(r[Transaction_number_key])
            if order_ids_cache.look_up(txn_id) != None:
                print(f"recovery flow: txn id {txn_id} already added not adding again in the recory flow")
                continue
            last_txn_id = max(last_txn_id, txn_id)
            print(f"recovery flow: adding txn id {txn_id} to cache to avoid duplication")
            # config["CURR_RECOVERED_TXNS"].add(txn_id) # add to cache to avoid duplication
            order_ids_cache.add_to_cache(txn_id, "")
            ## TODO: check to use/parse row dict to write the row
            writer = csv.writer(file)
            row = [r[Transaction_number_key], r[Transaction_name_key], r[Transaction_type_key], r[Transaction_quantity_key]]
            writer.writerow(row)
    if last_txn_id != -1: keep_latest_transaction_number(last_txn_id)




def propagate_to_other_replicas(row_data):
    # json_data = json.dumps(row_data)
    urls = config["ORDER_REPLICA_URLS"].split(",")
    for u in urls:
        if len(u) == 0: continue
        try: 
            print("calling ...., ", u," from replica", config["REPLICA_ID"])
            
            # resp = send_add_row_req(u, row_data)
            payload = json.dumps({"row":row_data})
            message = f"add_order:{payload}" # action is "add_order" to add order entry
            resp = send_msg_to_socket(u, message)     # Call the order service 

            print("call done ...., ", u," from replica", config["REPLICA_ID"], resp)
        except Exception as e:
            print("error while calling, ", u," from replica", config["REPLICA_ID"], e)


def send_msg_to_socket(url, message):
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        port = parsed.port 
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.connect((hostname, port))
            sock.sendall(message.encode("utf-8"))
            resp = sock.recv(1024).decode("utf-8")
            response = json.loads(resp)
            return response
    except Exception as e:
        print("error while connecting to the socket : ", e)
        return {"error": f"error while connecting client : {url} : {e}"}
    


def call_order_and_get_txns(url, txn_no):
    parsed = urlparse(url)
    hostname = parsed.hostname
    port = parsed.port 
    payload = json.dumps({Transaction_number_key:txn_no})
    message = f"get_transactions:{payload}"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.connect((hostname, port))
        sock.sendall(message.encode("utf-8"))
        chunks = b""
        try:
            while True:
                # print("recv chunk ... ", )
                chunk = sock.recv(1024)
                # print("chunk received ... ", )
                if not chunk:
                    print("break when done chunk none....")
                    break
                chunks += (chunk)
                if b"<END>" in chunk:
                    print("break when done delimiter found....")
                    break
        except Exception as e:
            print("assuming message scan is complete timing out socket : ", e)
            pass
        print("read chunks done from leader order service...")
        # response = (b''.join(chunks).decode("utf-8"))
        response = chunks.decode("utf-8").replace("<END>", "")
        return response

def get_leader_url_from_id():
    # Replica IDs are protocol data, not a suffix of the DNS hostname.
    for url in config["ORDER_REPLICA_URLS"].split(","):
        if not url:
            continue
        response = send_msg_to_socket(url, 'ping:{}')
        replica_id = response.get("data", {}).get("id")
        if replica_id is not None and int(replica_id) == int(config["LEADER_REPLICA_ID"]):
            return url
    return ""

def get_leader_from_FE():
    host = config["FRONTEND_SERVICE_HOST"]
    port = config["FRONTEND_SERVICE_PORT"]
    url = f"http://{host}:{port}/order_leader"
    response = requests.get(url, headers={"Connection-Timeout": "30"})
    # Check if the request was successful
    if response.status_code == 200:
        print("Response data:", response.text)
        resp_obj = response.json()
        id = resp_obj.get("data").get("id")
        if id == None or id == -1: return ""
        # config["LEADER_REPLICA_ID"] = id # update the leader
        print(f"got leader id as {id} from from front end..setting the leader in recovery flow...")
        set_current_leader({"id":id})
        return get_leader_url_from_id()
    else:
        print(f"Failed to fetch data. Status code: {response.status_code}")
        return ""

def build_error_obj(code, message):
     return {"error":{"code":code, "message" :message}}


def recover_from_crash(txn_num):
    # call the order servivce leader replica to get all the transactions
    try:
        lurl = get_leader_from_FE()
    except Exception as e:
        print("an error occured or no need of recovery as front end is not up yet.....", e)
        return 

    if lurl == "": return build_error_obj(500, "cannot find leader id to get all transactions")
    # global transaction_counter
    response, resp_obj = None, None
    try:
        response = call_order_and_get_txns(lurl, txn_num)
        resp_obj = json.loads(response)
    except Exception as e:
        print("exception response decode failed ", e, response, resp_obj)
        return 

    if "data" in resp_obj:
        rows =  resp_obj.get('data').get('rows')
        print(f"Replica: {config['REPLICA_ID']}..recovering...got {rows} from the leader {lurl}..adding rows to file")
        log_all_rows(rows)
        return {"data":"recovered from crash"}
    return response


def get_latest_txn_id():
    global transaction_counter
    tid = -1
    with counter_lock:
        tid = transaction_counter
    return {"data":{"id": tid}}

# AI assisted code start

def prepare(data):
    print(f"replica {config['REPLICA_ID']} : prepare API : {data}")
    proposal_id = data["proposal_id"]

    if proposal_id > paxos_data["curr_proposal_id"]:
        paxos_data["curr_proposal_id"] = proposal_id
        return {"prepared": True, "accepted_id": paxos_data["accepted_id"], "accepted_value": paxos_data["accepted_value"]}
    else:
        return {"prepared": False}
    
def accept(data):
    print(f"replica {config['REPLICA_ID']} : accept API : {data}")

    proposal_id = data["proposal_id"]
    value = data["value"]

    if proposal_id >= paxos_data["curr_proposal_id"]:
        paxos_data["curr_proposal_id"] = proposal_id
        paxos_data["accepted_id"] = proposal_id
        paxos_data["accepted_value"] = value
        return {"accepted": True}
    else:
        return {"accepted": False}

def learn(data):
    print(f"replica {config['REPLICA_ID']} : learn API : {data}")
    value = data.get("value")
    if order_ids_cache.look_up(int(value[0])) != None or int(value[0]) in config["CURR_RECOVERED_TXNS"]:
        print(f"learn flow: txn id {int(value[0])} already added via recovery not adding again learning flow")
    else:
        order_ids_cache.add_to_cache(int(value[0]), "")
        log_order_to_file(value[0], value[1],value[2],value[3])
        keep_latest_transaction_number(int(value[0]))
    return {"status": "applied"}

def get_next_proposal_id(): return int(time.time() * 100000) + config["REPLICA_ID"]

def run_paxos(txn):
    print(f"running paxos for txn : {txn[0]}...")
    replicas = config["ORDER_REPLICA_URLS"].split(",")
    
    for attempt in range(MAX_RETRIES_PAXOS):
        proposal_id = get_next_proposal_id()
        value = txn
        print(f"Attempt #{attempt + 1} with proposal_id {proposal_id}")
        
        # Prepare phase
        promises = []
        for replica in replicas:
            jsondata = json.dumps({"proposal_id": proposal_id})
            message = f"paxos_prepare:{jsondata}"
            resp = send_msg_to_socket(replica, message)
            print(f"prepare phase : reply from replica : {replica} : {resp}")
            if resp.get("prepared"):
                promises.append(replica)

        if len(promises) < 2:
            print(f"Not enough promises. {attempt+1} failed... Retrying...")
            time.sleep(RETRY_DELAY_SECS_PAXOS)
            continue  # Retry with new proposal ID

        # Accept phase
        accepts = []
        for replica in replicas:
            jsondata = json.dumps({"proposal_id": proposal_id, "value": value})
            message = f"paxos_accept:{jsondata}"
            resp = send_msg_to_socket(replica, message)
            print(f"accept phase : reply from replica : {replica} : {resp}")
            if resp.get("accepted"):
                accepts.append(replica)

        if len(accepts) < 2:
            print(f"Not enough accepts. {attempt+1} failed....Retrying again...")
            time.sleep(RETRY_DELAY_SECS_PAXOS)
            continue  # Retry with new proposal ID

        # Learn phase - we got majority accept
        for replica in replicas:
            jsondata = json.dumps({"value": value})
            message = f"paxos_learn:{jsondata}"
            resp = send_msg_to_socket(replica, message)
            print(f"learn phase : reply from replica : {replica} : {resp}")
        
        print(f"Paxos succeeded on attempt {attempt+1}...", txn)
        return  # Exit on success

    print(f"Paxos failed after {MAX_RETRIES_PAXOS} retries. Giving up... :( ")


# Background worker thread to process queue serially
def paxos_worker():
    worker_id = str(uuid.uuid4())[:6]
    print(f"Paxos worker {worker_id} started...")
    global txn_queue
    while True:
        txn = txn_queue.get()
        if txn is None:
            break
        print(f"Worker {worker_id} dequeued txn {txn[0]}")
        with paxos_lock:
            print(f"calling paxos from worker {worker_id} : txn {txn[0]} ")
            run_paxos(txn)
        txn_queue.task_done()

# AI assisted code end



def handle_client(conn, addr):

    print(f"New client connected: {addr} on thread {threading.current_thread().name}")
    while True:
        try:
            request = conn.recv(1024)
            if not request:
                print(f"closing connection with client: {addr} on thread {threading.current_thread().name}")
                break

            request = request.decode("utf-8").strip()
            print(f"Serving clinet: {addr} on thread {threading.current_thread().name}: req_data : ",request)

            # Parse the action and payload.
            # Example: "buy:{"name": "GameStart", "quantity": 1}"
            action, payload = request.split(":", 1)
            order_data = json.loads(payload)

            action_lower = action.lower()
            
            def ignore_recovery_for_action():
                return action_lower in ["ping", "get_latest_txn_id", "set_leader"]
            # safe recovery check at the time of first API call....not to miss any transactions
            if config["FIRST_API_CALL"] == True and ignore_recovery_for_action() == False:
                config["FIRST_API_CALL"] = False
                print(f"this is the first API call '{action_lower}', check for missed transactions...")
                # with rw_lock.gen_wlock():
                print("received first API call...checking recovery.....")
                recover_from_crash(transaction_counter)
                print("first API call recovery check done...")


            if action_lower == "buy":
                response = handle_buy_order(order_data)
            elif action_lower == "sell":
                response = handle_sell_order(order_data)
            elif action_lower == "get_order":
                response = get_order(order_data)
            elif action_lower == "set_leader":
                response = set_current_leader(order_data)
            elif action_lower == "ping":
                response = get_replica_id()
            elif action_lower == "add_order":
                response = add_order(order_data)
            elif action_lower == "get_transactions":
                response = get_all_txns_next_to_id(order_data)
            # elif action_lower == "recover":
            #     response = recover_from_crash()
            elif action_lower == "get_latest_txn_id":
                response = get_latest_txn_id()
            elif action_lower == "paxos_prepare":
                response = prepare(order_data)
            elif action_lower == "paxos_accept":
                response = accept(order_data)
            elif action_lower == "paxos_learn":
                response = learn(order_data)
            else:
                response = {"error": {"code": 404, "message":"Invalid action"}}
            print("response from order service..", response)
            json_dump = json.dumps(response)
            if action_lower == "get_transactions":
                json_dump+="<END>"
            conn.sendall(json_dump.encode("utf-8"))
        except Exception as e:
            error_response = {"error": {"code": 500, "message":str(e)}}
            conn.sendall(json.dumps(error_response).encode("utf-8"))
            break
    
    conn.close()


def init_order_log():
    global transaction_counter
    # use write lock
    with rw_lock.gen_wlock():
        # check for the directory
        os.makedirs(os.path.dirname(config["ORDER_LOG_FILE"]), exist_ok=True)

        # Check if the file exists
        if not os.path.exists(config["ORDER_LOG_FILE"]):
            # File doesn't exist, create it and write the header row
            with open(config["ORDER_LOG_FILE"], "w", newline='') as file:
                writer = csv.writer(file)
                writer.writerow([Transaction_number_key, "name", "type", "quantity"])
            print("Order log initialized with header.")
            transaction_counter = -1  # Start fresh since there's no data
        else:
            # File exists, check the content
            with open(config["ORDER_LOG_FILE"], "r", newline='') as file:
                reader = csv.reader(file)
                rows = list(reader)

                if len(rows) == 0 or rows[0] != [Transaction_number_key, "name", "type", "quantity"]:
                    # Header is missing or incorrect, rewrite header
                    with open(config["ORDER_LOG_FILE"], "w", newline='') as file:
                        writer = csv.writer(file)
                        writer.writerow([Transaction_number_key, "name", "type", "quantity"])
                    print("Header was missing or incorrect. Rewritten.")
                    transaction_counter = -1  # Start fresh since no valid data exists
                else:
                    # Header exists, determine last transaction number
                    if len(rows) > 1:
                        maxi = -1
                        for r in rows[1:]: maxi = max(maxi, int(r[0]))
                        transaction_counter = maxi
                        print("Transactions found. Starting at: ", transaction_counter)
                    else:
                        # Only header row present, start fresh
                        transaction_counter = -1
                        print("No transactions found. Starting fresh.")

def str_to_bool(s):
    return s.lower() in ('true', '1', 'yes', 'on', 't', 'y')

def main():
    config["ORDER_LOG_FILE"] = os.getenv("ORDER_LOG_FILE", config["ORDER_LOG_FILE"])
    init_order_log()  # Ensure the order log file exists
    host = os.getenv("HOST")
    if host != "" and host!=None: config["HOST"] = host
    host = config["HOST"]
    orport = os.getenv("ORDER_SERVICE_PORT")
    if orport != "" and orport != None: config["PORT"] = int(orport)
    port = config["PORT"]

    cthost = os.getenv("CATALOG_SERVICE_HOST")
    if cthost != "" and cthost!=None: config["CATALOG_SERVICE_HOST"] = cthost
    
    ctport = os.getenv("CATALOG_SERVICE_PORT")
    if ctport != "" and ctport != None: config["CATALOG_SERVICE_PORT"] = int(ctport)
 

    fehost = os.getenv("FRONTEND_SERVICE_HOST")
    if fehost != "" and fehost!=None: config["FRONTEND_SERVICE_HOST"] = fehost

    feport = os.getenv("FRONTEND_SERVICE_PORT")
    if feport != "" and feport != None: config["FRONTEND_SERVICE_PORT"] = int(feport)

    rid = os.getenv(ORDER_SERVICE_ID_KEY)
    if rid != "" and rid != None: config["REPLICA_ID"] = int(rid)
    print(f"set replica id {config['REPLICA_ID']}")

    config["ORDER_REPLICA_URLS"] = os.getenv("ORDER_REPLICA_URLS")
    print("current order replica urls : ", config["ORDER_REPLICA_URLS"].split(","))


    use_paxos = os.getenv("ORDER_SERVICE_USE_PAXOS")
    if use_paxos != "" and use_paxos != None: config["USE_PAXOS"] = str_to_bool(use_paxos)
    print("order service : paxos_enabled=", config["USE_PAXOS"])

    # store in cache to avoid duplications..
    # global order_ids_cache
    order_ids_cache = LRU(config["order_ids_cache_size"])


    config['CURR_RECOVERED_TXNS'] = set()
    # with rw_lock.gen_wlock():
    print("checking recovery...")
    recover_from_crash(transaction_counter)
    print("recovery done...")


    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(5)
    print(f"Order Service running on {host}:{port}")

    executor = ThreadPoolExecutor(max_workers=100)
    while True:
        conn, addr = s.accept()
        executor.submit(handle_client, conn, addr)

if __name__ == "__main__":
    main()
