import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs
import json, os
import threading
from lru_cache import LRU
import time
# References: (serving http request using raw sockets)
# https://alexanderell.is/posts/websockets-from-scratch/
# https://www.internalpointers.com/post/making-http-requests-sockets-python
# socket timeouts :https://www.reddit.com/r/learnprogramming/comments/v3gl2k/python_socket_connection_settimeout/
# election lock: https://docs.python.org/3/library/threading.html#threading.Lock.acquire

stock_cache = None

config = {
    "HOST" : "172.17.0.2",
    "PORT" : 6169,
    "CATALOG_SERVICE_HOST" : "172.17.0.3",
    "CATALOG_SERVICE_PORT" : 6170,
    "ORDER_SERVICE_HOST" : "172.17.0.4",
    "ORDER_SERVICE_PORT" : 6175,
    "CONNECTION_TIMEOUT_HEADER" : "Connection-Timeout",
    "CONNECTION_TIMEOUT_IN_SECS":300, # 300 secs = 5 mins
    "CACHE_SIZE":2,
    "ORDER_REPLICA_URLS" : None,
    "USE_CACHE": True,
    "leader_election_in_process" : False,
}

order_replicas_metadata = {
    "CURRENT_LEADER" : -1,
    "REPLICA_URLS" : {},
}

election_lock = threading.Lock()

# # Catalog Service connection details
# CATALOG_SERVICE_HOST = "172.17.0.3"
# CATALOG_SERVICE_PORT = 6170  

# # Order Service connection details
# ORDER_SERVICE_HOST = "172.17.0.4"
# ORDER_SERVICE_PORT = 6175

def call_catalog_service(stock_name):
    # Call the catalog service
    # action "lookup" 
    payload = json.dumps({"name": stock_name})
    message = f"lookup:{payload}"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.connect((config["CATALOG_SERVICE_HOST"], config["CATALOG_SERVICE_PORT"]))
        sock.sendall(message.encode("utf-8"))
        response = sock.recv(1024).decode("utf-8")
        return response
    

# handle order service request and service failures.
def handle_order_service(message):
    try:
        with socket.create_connection((config["ORDER_SERVICE_HOST"], config["ORDER_SERVICE_PORT"]), timeout=5) as sock:
            sock.sendall(message.encode("utf-8"))
            return sock.recv(1024).decode("utf-8")
    except Exception as e:
        # exception when connecting to the order service
        print(f"exception: {e}. Failed to connect to current leader {order_replicas_metadata['CURRENT_LEADER']}")

        # allow only one leader election, keep others waiting until election is done
        if election_lock.acquire(blocking=False):
            try:
                print("running leader election...")
                if elect_new_leader() == -1: return # just a safe check
                print("new leader election complete : ", order_replicas_metadata["CURRENT_LEADER"])
            finally:
                # release lock when election is done
                election_lock.release()
        else:
            print("leader election in process, waiting...")
            while election_lock.locked():
                time.sleep(0.2)

        return handle_order_service(message)  # retry all waiting requests
    


# set_leader
# call order replicas to update the current leader.
def set_leader(url, leader_id):
    # Call the order service
    # action is "set_leader" to set current leader
    parsed = urlparse(url)
    hostname = parsed.hostname
    port = parsed.port 
    payload = json.dumps({"id":leader_id})
    message = f"set_leader:{payload}"
    try: 
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.connect((hostname, port))
            sock.sendall(message.encode("utf-8"))
            response = sock.recv(1024).decode("utf-8")
            # resp_obj = json.loads(response) 
    except Exception as e:
        return
    
# ping order replica
def ping_order_replica(url):
    # Call the order service
    # action is "ping" to get replica id.
    parsed = urlparse(url)
    hostname = parsed.hostname
    port = parsed.port 
    payload = json.dumps({})
    message = f"ping:{payload}"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.connect((hostname, port))
            sock.sendall(message.encode("utf-8"))
            response = sock.recv(1024).decode("utf-8")
            resp_obj = json.loads(response) 
            if 'data' not in resp_obj: return -1
            return int(resp_obj["data"]["id"])
    except Exception as e:
        print(f"exception while connecting to order replica {url} : ", e)
        return -1



# Handles a single client session on the same thread
def handle_client(c, addr):
    currTimeOut = config["CONNECTION_TIMEOUT_IN_SECS"]
    print(f"\tNew client connected: {addr} on thread {threading.current_thread().name}")
    c.settimeout(currTimeOut)
    while True:
        try:
            # sample request: "GET /stocks/<stock-name> HTTP/1.1\r\nHost: 172.17.0.2\r\n\r\n"
            request = c.recv(1024)
            if not request:
                print(f"\tclosing connection with client: {addr} on thread {threading.current_thread().name}")
                break
            request = request.decode('utf-8').strip()
            # parse request:
            request_lines = request.split("\r\n")
            if not request_lines[0]:
                continue

            request_line = request_lines[0].split()
            if len(request_line) < 2:
                continue

            method = request_line[0]
            path = request_line[1]

            url = urlparse(path)
            path = url.path
            query_params = parse_qs(url.query)

            # Parse headers
            headers = {}
            for line in request_lines[1:]:
                if line:
                    key, value = line.split(': ', 1)
                    headers[key.lower()] = value

            if config["CONNECTION_TIMEOUT_HEADER"].lower() in headers:
                # Get Connection-Timeout header
                currTimeOut = headers.get(config["CONNECTION_TIMEOUT_HEADER"].lower())
                c.settimeout(int(currTimeOut))
                print("Connection-Timeout header detected: Client Timeout : ", currTimeOut)

            print(f"\tHandling request {path} from {addr} on thread {threading.current_thread().name}")

            # API route handling
            if method == "GET":
                if path.split('/')[1] == "stocks":
                    stock_name = path.split("/")[2]
                    print(f"lookup stock_name : {stock_name} cache len : {stock_cache.get_curr_size()}, {config['USE_CACHE']}", )
                    cacheMiss = False
                    response = None
                    # check if stock is present in cache
                    if config["USE_CACHE"]: response = stock_cache.look_up(stock_name)
                    if  response == None:
                        cacheMiss = True
                        # call catalog service in case if cache miss
                        response = call_catalog_service(stock_name)
                    resp_obj = json.loads(response)
                    if resp_obj.get("data"):
                        # add to cache in case of cache miss
                        if cacheMiss and config["USE_CACHE"]: stock_cache.add_to_cache(stock_name, response)
                        response = build_response(200, {"data": resp_obj.get("data")})
                    elif resp_obj.get("error"):
                        response = build_response(resp_obj.get("error").get("code"), resp_obj)
                    else:
                        response = build_response(500, {"error": {"code":500,"message":"Internal Server Error"}})
                # GET /orders/<order_number>
                elif path.split('/')[1] == "orders":
                    order_number = path.split("/")[2]
                    print("get_order  order_number : ", order_number)
                    payload = json.dumps({"transaction_number": order_number})
                    message = f"get_order:{payload}"
                    response = handle_order_service(message)
                    resp_obj = json.loads(response)
                    if resp_obj.get("data"):
                        response = build_response(200, {"data": resp_obj.get("data")})
                    elif resp_obj.get("error"):
                        response = build_response(resp_obj.get("error").get("code"), resp_obj)
                    else:
                        response = build_response(500, {"error": {"code":500,"message":"Internal Server Error"}})
                # order_leader
                elif path.split('/')[1] == "order_leader":
                    response = build_response(200, {"data": {"id": order_replicas_metadata["CURRENT_LEADER"]}})
            
                else: # If GET /stocks is not received
                    response = build_response(404, {"error":{"code":404,"message":"Invalid GET request"}})
            elif method == "POST":
                if path == "/orders":
                    # print("order post: ", request_lines[-1])
                    body = json.loads(request_lines[-1])
                    stock_name = body["name"]
                    quantity = body["quantity"]
                    order_type = body["type"]
                    print("order req: ", stock_name, quantity, order_type)
                    payload = json.dumps({"name": stock_name, "quantity": quantity})
                    message = f"{order_type}:{payload}"
                    response = handle_order_service(message)  # {"data": {"transaction_number": transaction_number}}
                    resp_obj = json.loads(response)
                    print("resposne from order service..", resp_obj)
                    if resp_obj.get("data"):
                        response = build_response(200, {"data": resp_obj.get("data")})
                    elif resp_obj.get("error"):
                        response = build_response(resp_obj.get("error").get("code"), resp_obj)
                    else:
                        response = build_response(500, {"error": {"code":500,"message":"Internal Server Error"}})
                else: # if POST /orders is not received
                    response = build_response(404, {"error":{"code":404,"message":"Invalid POST request"}})
            elif method == "DELETE":
                if path.split('/')[1] == "invalidate":
                    stock_name = path.split("/")[2]
                    stock_cache.invalidate(stock_name)
                    response = build_response(200, {"data": "invalidate request complete"})
                else:
                    response = build_response(404, {"error":{"code":404,"message":"Invalid DELETE request"}})


            else:
                response = build_response(400, {"error":{"code":400,"message":"Bad Request"}})        
            
            # Send response
            c.sendall(response.encode("utf-8"))

        except Exception as e:
            print(f"\tError handling request from {addr}: {e}")
            break

    c.close() # close the connection


def build_response(status_code, data):
    
    # Helper function to create proper HTTP responses with keep-alive.
    status_messages = {200: "OK", 400: "Bad Request", 422:"Unprocessable Entity", 404: "Not Found", 500: "Internal Server Error"} # http error codes
    status_text = status_messages.get(status_code, "Unknown")
    body = json.dumps(data)

    # return response
    return f"""HTTP/1.1 {status_code} {status_text}\r
Content-Type: application/json\r
Content-Length: {len(body)}\r
Connection: keep-alive\r
\r
{body}"""

# leader election: call all replicas: pick the one that returns max id.
def elect_new_leader():
    order_urls = config["ORDER_REPLICA_URLS"]
    maxi_id = -1
    print("\torder urls", order_urls)
    try:
        # call all replicas
        for u in order_urls:
            if len(u) == 0: continue
            id = ping_order_replica(u)
            print("\tpong id from ", id, u)
            if id == -1: continue
            if id > maxi_id:
                maxi_id = id
            order_replicas_metadata["REPLICA_URLS"][id] = u
        # pick the one that returns max id.
        order_replicas_metadata["CURRENT_LEADER"] = maxi_id
        leader_url = order_replicas_metadata['REPLICA_URLS'][order_replicas_metadata['CURRENT_LEADER']]
        print(f"\tmax replica id is {order_replicas_metadata['CURRENT_LEADER']}, the leader @ {leader_url}")
        
        if order_replicas_metadata["CURRENT_LEADER"] == -1:
            print("order service leader selection failed in frontend")
            return -1

        for u in order_urls:
            set_leader(u, maxi_id)
        
        # set order host
        parsed = urlparse(leader_url)
        config["ORDER_SERVICE_HOST"] = parsed.hostname
        config["ORDER_SERVICE_PORT"] = parsed.port

    except Exception as e:
        print("exception e ", str(e))
        return


def poll_order_service(t=10):
    while(True):
        time.sleep(t)
        print("poll order service....")
        message = f"ping:{json.dumps({})}"
        handle_order_service(message)


def main():

    global stock_cache

    host = os.getenv("HOST")
    if host != "" and host!=None: config["HOST"] = host
    host = config["HOST"]

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port != None: config["PORT"] = int(port)
    port = config["PORT"]

    cthost = os.getenv("CATALOG_SERVICE_HOST")
    if cthost != "" and cthost!=None: config["CATALOG_SERVICE_HOST"] = cthost
    
    ctport = os.getenv("CATALOG_SERVICE_PORT")
    if ctport != "" and ctport != None: config["CATALOG_SERVICE_PORT"] = int(ctport)
 
    # orhost = os.getenv("ORDER_SERVICE_HOST")
    # if orhost != "" and orhost!=None: config["ORDER_SERVICE_HOST"] = orhost
    
    # orport = os.getenv("ORDER_SERVICE_PORT")
    # if orport != "" and orport != None: config["ORDER_SERVICE_PORT"] = int(orport)
 
    cache_size = os.getenv("FRONTEND_SERVICE_CACHE_SIZE")
    if cache_size != "" and cache_size != None: config["CACHE_SIZE"] = int(cache_size)
    cache_size = config["CACHE_SIZE"]

    use_cache = os.getenv("FRONTEND_SERVICE_USE_CACHE")
    if use_cache != "" and use_cache != None: config["USE_CACHE"] = bool(use_cache)

    ## init LRU cache
    stock_cache = LRU(cache_size)

    # select replica
    # ORDER_REPLICA_URLS
    order_replicas = os.getenv("ORDER_REPLICA_URLS")
    if order_replicas == "" or order_replicas == None:
        print("failed to load order replica urls. please add ORDER_REPLICA_URLS env")
        return
    order_urls = order_replicas.split(",")
    if len(order_urls) == 0:
        print("no order replica urls found. please add ORDER_REPLICA_URLS env")
        return
    config["ORDER_REPLICA_URLS"] = order_urls
    # print("just for safety...let order services be up and running before starting election...")
    time.sleep(3)
    if elect_new_leader() == -1: return
    
    # poll_order_service # just an additional polling logic on top of dynamic leader election to elect new leader in case of leader crash
    threading.Thread(target=poll_order_service, args=(10,), daemon=True).start()
    # Starts the server and manages client connections.
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # Prevent "address already in use" error
    s.bind((host, port))
    s.listen(5)
    print(f"\tServer listening on {host}:{port}")

    executor = ThreadPoolExecutor(max_workers=100)  # Enough threads to handle multiple clients

    while True:
        c, addr = s.accept()
        executor.submit(handle_client, c, addr)  # Assign client to a thread


if __name__ == "__main__":
    main()

# GET /stocks/<stock_name>
# {
#     "data": {
#         "name": "GameStart",
#         "price": 15.99,
#         "quantity": 100
#     }
# }
# {
#     "error": {
#         "code": 404,
#         "message": "stock not found"
#     }
# }

# POST /orders
# {
#     "name": "GameStart",
#     "quantity": 1,
#     "type": "sell"
# }
# {
#     "data": {
#         "transaction_number": 10
#     }
# }



