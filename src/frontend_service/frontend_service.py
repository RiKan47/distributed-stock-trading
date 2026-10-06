import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.rpc import JSONReader, RPCError, call as rpc_call
from shared.http_protocol import HTTPError, read_request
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
cache_guard = threading.Lock()
cache_generations = {}
CACHE_TTL_SECONDS = 1.0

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
    try:
        response = rpc_call((config["CATALOG_SERVICE_HOST"], config["CATALOG_SERVICE_PORT"]), "lookup", {"name": stock_name})
        return json.dumps(response)
    except RPCError:
        return json.dumps({"error": {"code": 503, "message": "Catalog unavailable"}})

def handle_order_service(message):
    action, payload = message.split(":", 1)
    data = json.loads(payload)
    for attempt in range(2):
        endpoint = order_replicas_metadata.get("ENDPOINT")
        try:
            if endpoint is None:
                raise RPCError("No order leader available", False)
            return json.dumps(rpc_call(endpoint, action, data))
        except RPCError as error:
            # Once a write might have reached the server, retrying can apply
            # the trade twice. Report ambiguity instead of replaying it.
            if action.lower() in ("buy", "sell") and error.may_have_been_sent:
                return json.dumps({"error": {"code": 503, "message": "Order outcome unknown; write was not retried"}})
            if attempt == 0:
                with election_lock:
                    elect_new_leader()
    return json.dumps({"error": {"code": 503, "message": "Order service unavailable"}})

def set_leader(url, leader_id):
    parsed = urlparse(url)
    try:
        rpc_call((parsed.hostname, parsed.port), "set_leader", {"id": leader_id}, timeout=1)
        return True
    except RPCError:
        return False

def ping_order_replica(url):
    parsed = urlparse(url)
    try:
        response = rpc_call((parsed.hostname, parsed.port), "ping", {}, timeout=1)
        return int(response.get("data", {}).get("id", -1))
    except (RPCError, ValueError, TypeError):
        return -1

def handle_client(c, addr):
    currTimeOut = config["CONNECTION_TIMEOUT_IN_SECS"]
    print(f"\tNew client connected: {addr} on thread {threading.current_thread().name}")
    c.settimeout(currTimeOut)
    reader = c.makefile("rb")
    while True:
        try:
            # sample request: "GET /stocks/<stock-name> HTTP/1.1\r\nHost: 172.17.0.2\r\n\r\n"
            parsed_request = read_request(reader)
            if parsed_request is None:
                break
            method, path, headers, body = parsed_request
            path = urlparse(path).path
            requested_timeout = int(headers.get(config["CONNECTION_TIMEOUT_HEADER"].lower(), currTimeOut))
            if not 1 <= requested_timeout <= 300:
                raise HTTPError(400, "Connection timeout must be 1..300 seconds")
            c.settimeout(requested_timeout)

            print(f"\tHandling request {path} from {addr} on thread {threading.current_thread().name}")

            # API route handling
            if method == "GET":
                if path.split('/')[1] == "stocks":
                    stock_name = path.split("/")[2]
                    print(f"lookup stock_name : {stock_name} cache len : {stock_cache.get_curr_size()}, {config['USE_CACHE']}", )
                    cacheMiss = False
                    response = None
                    # check if stock is present in cache
                    with cache_guard:
                        generation = cache_generations.get(stock_name, 0)
                        cached = stock_cache.look_up(stock_name) if config["USE_CACHE"] else None
                        if cached is not None and time.monotonic() - cached[1] < CACHE_TTL_SECONDS:
                            response = cached[0]
                    if response is None:
                        cacheMiss = True
                        # call catalog service in case if cache miss
                        response = call_catalog_service(stock_name)
                    resp_obj = json.loads(response)
                    if resp_obj.get("data"):
                        # add to cache in case of cache miss
                        if cacheMiss and config["USE_CACHE"]:
                            with cache_guard:
                                if cache_generations.get(stock_name, 0) == generation:
                                    stock_cache.add_to_cache(stock_name, (response, time.monotonic()))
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
                    body = json.loads(body)
                    stock_name = body["name"]
                    quantity = body["quantity"]
                    order_type = body["type"]
                    print("order req: ", stock_name, quantity, order_type)
                    if order_type not in ("buy", "sell"):
                        raise HTTPError(400, "Order type must be buy or sell")
                    request_id = headers.get("idempotency-key")
                    if not request_id:
                        raise HTTPError(400, "Idempotency-Key is required for trades")
                    payload = json.dumps({"name": stock_name, "quantity": quantity, "request_id": request_id})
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
                    with cache_guard:
                        cache_generations[stock_name] = cache_generations.get(stock_name, 0) + 1
                        stock_cache.invalidate(stock_name)
                    response = build_response(200, {"data": "invalidate request complete"})
                else:
                    response = build_response(404, {"error":{"code":404,"message":"Invalid DELETE request"}})


            else:
                response = build_response(400, {"error":{"code":400,"message":"Bad Request"}})        
            
            # Send response
            c.sendall(response.encode("utf-8"))

        except (HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            status = error.status if isinstance(error, HTTPError) else 400
            try:
                c.sendall(build_response(status, {"error": {"code": status, "message": str(error)}}).encode("utf-8"))
            except OSError:
                pass
            break
        except OSError:
            break
        except Exception:
            try:
                c.sendall(build_response(500, {"error": {"code": 500, "message": "Internal server error"}}).encode("utf-8"))
            except OSError:
                pass
            break

    reader.close()
    c.close() # close the connection


def build_response(status_code, data):
    
    # Helper function to create proper HTTP responses with keep-alive.
    status_messages = {200: "OK", 400: "Bad Request", 422:"Unprocessable Entity", 404: "Not Found", 500: "Internal Server Error", 503: "Service Unavailable", 413: "Content Too Large", 414: "URI Too Long", 431: "Request Header Fields Too Large", 501: "Not Implemented", 409: "Conflict"} # http error codes
    status_text = status_messages.get(status_code, "Unknown")
    body = json.dumps(data)

    # return response
    return f"""HTTP/1.1 {status_code} {status_text}\r
Content-Type: application/json\r
Content-Length: {len(body.encode("utf-8"))}\r
Connection: keep-alive\r
\r
{body}"""

# leader election: call all replicas: pick the one that returns max id.
def elect_new_leader():
    candidates = []
    for url in config["ORDER_REPLICA_URLS"]:
        replica_id = ping_order_replica(url)
        if replica_id >= 0:
            candidates.append((replica_id, url))
    if not candidates:
        order_replicas_metadata.update(CURRENT_LEADER=-1, ENDPOINT=None)
        return -1
    replica_id, url = max(candidates)
    for other_url in config["ORDER_REPLICA_URLS"]:
        set_leader(other_url, replica_id)
    parsed = urlparse(url)
    # Publish the host/port together so concurrent requests use one endpoint.
    order_replicas_metadata.update(CURRENT_LEADER=replica_id, ENDPOINT=(parsed.hostname, parsed.port))
    config["ORDER_SERVICE_HOST"], config["ORDER_SERVICE_PORT"] = parsed.hostname, parsed.port
    return replica_id

def poll_order_service(t=10):
    while(True):
        time.sleep(t)
        print("poll order service....")
        message = f"ping:{json.dumps({})}"
        handle_order_service(message)


connection_slots = threading.BoundedSemaphore(100)


def serve_admitted_client(conn, addr):
    try:
        handle_client(conn, addr)
    finally:
        conn.close()
        connection_slots.release()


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
        if not connection_slots.acquire(blocking=False):
            c.close()
            continue
        executor.submit(serve_admitted_client, c, addr)  # Assign client to a thread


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



