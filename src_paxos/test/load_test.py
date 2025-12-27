import argparse
import socket
import random
import time
import json
from concurrent.futures import ThreadPoolExecutor
import threading
import matplotlib.pyplot as plt
from datetime import datetime
import os

HOST = "172.17.0.2" # front-end service IP 
PORT = 6169 # front-end service port

REQ_PER_CLIENT = 10

STOCK_NAMES = ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo","hi","hello"]
ORDER_TYPES = ["buy", "sell"]

# Shared list to store latencies
lookup_latencies = []
order_latencies = []
latency_lock = threading.Lock() # To prevent race conditions

class Client:
    def __init__(self):
        self.socket = None
    
    def connect(self):
        # Establish connection with the front-end service
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.connect((HOST, PORT))
        # print("Connected to FE-service")
    
    def disconnect(self):
        # Close the connection
        if self.socket:
            self.socket.close()
            self.socket = None

    def send_request(self, request):
        # Send the request
        self.socket.sendall(request.encode('utf-8'))

        # Process the response
        response = self.socket.recv(1024).decode('utf-8')
        return response


    def stock_lookup(self,stock_name):
        request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

        start_time = time.time()
        # send request and capture response
        response = self.send_request(request)

        latency = (time.time() - start_time) * 1000 # latency in ms

        with latency_lock:
            lookup_latencies.append(latency)

        # if not response:
        #     return None
            
        # # parse header and body
        # header, body = response.split("\n\n",1)
        # result = json.loads(body)
              
        # if "data" in result:
        #     print(f"Lookup successful: {result.get('data')}")
        #     return result.get("data")
        # else:
        #     print(f"Lookup failed: {result.get('error','Unknown error')}")
        #     return None

    def place_order(self, stock_name, quantity, order_type):

        order_data = {
            "name": stock_name,
            "quantity": quantity,
            "type": order_type
        }

        json_data = json.dumps(order_data)

        request = (
            f"POST /orders HTTP/1.1\r\n"
            f"HOST: {HOST}:{PORT}\r\n"
            f"Connection: keep-alive\r\n"
            f"Connection-Type: application/json\r\n"
            f"\r\n"
            f"{json_data}"
        )

        start_time = time.time()
        # Send request to FE-service
        response = self.send_request(request)
        latency = (time.time() - start_time) * 1000 # latency in ms

        with latency_lock:
            order_latencies.append(latency)

        # if not response:
        #     print("Error: no response")
        #     return
        
        # headers, body = response.split("\n\n", 1)

        # result = json.loads(body)

        # if "data" in result:
        #     print(f"Order successful: Transaction #{result.get('data').get('transaction_number')}")
        #     return
        # else:
        #     print(f"Order failed: {result.get('error','Unknown error')}")
        #     return

    def session_lookup(self):
        self.connect()

        for _ in range(REQ_PER_CLIENT):
            # select a stock randomly to run lookup
            stock_name = random.choice(STOCK_NAMES)

            # Look up the stock
            # stock_info = 
            self.stock_lookup(stock_name)

            # time.sleep(random.uniform(0.1, 0.5))
            time.sleep(0.1)

        self.disconnect()
    
    def session_order(self):
        # Connect to FE-service
        self.connect()

        for _ in range(REQ_PER_CLIENT):
            # Order a random quantity between 1 and the available quantity
            stock_name = random.choice(STOCK_NAMES)
            quantity = random.randint(1, 20)
            # quantity = random.randint(1,stock_info["quantity"])
            order_type = random.choice(["buy","sell"])

            self.place_order(stock_name, quantity, order_type)

            # time.sleep(random.uniform(0.1, 0.5))
            time.sleep(0.1)
        
        self.disconnect()

lookup_results = {} # Store avg latencies per client count
order_results = {}

def run_test(req_type, num_clients):
    global lookup_latencies, order_latencies
    lookup_latencies = []
    order_latencies = []

    with ThreadPoolExecutor(max_workers=num_clients) as executor:
        if req_type == "lookup":
            for _ in range(num_clients):
                executor.submit(Client().session_lookup)
        else: # order
            for _ in range(num_clients):
                executor.submit(Client().session_order)


    latencies = lookup_latencies if req_type == "lookup" else order_latencies
    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    return avg_latency

def eval():
    # Test with increasing clients
    clients = [1,2,3,4,5] # Number of concurrent clients
    print(f"Evaluation for {REQ_PER_CLIENT} requests per client")

    # dummy run to avoid bias for 1st client
    temp_client = Client()
    temp_client.connect()
    temp_client.stock_lookup(random.choice(STOCK_NAMES))
    temp_client.place_order(random.choice(STOCK_NAMES), random.randint(1,20), random.choice(["buy", "sell"]))
    temp_client.disconnect()

    for client_count in clients:
        print("Client Count :", client_count)
        # Lookup latency
        lookup_latency = run_test("lookup", client_count) # returns avg lookup latency
        lookup_results[client_count] = lookup_latency
        print(f"    Lookup Latency: {lookup_latency:.4f} ms")

        # Order Latency
        order_latency = run_test("order", client_count) # returns avg lookup latency
        order_results[client_count] = order_latency
        print(f"    Order Latency: {order_latency:.4f} ms")
    
    # Lab3 plot code BEGIN
    plt.plot(lookup_results.keys(), lookup_results.values(), marker='o', linestyle='-',color='b',label="Lookup Latency")
    plt.plot(order_results.keys(), order_results.values(), marker='o', linestyle='-', color='r', label="Order Latency")

    plt.xlabel("Number of Clients")
    plt.ylabel("Avg Response Time (ms)")
    plt.title(f"Latency vs Number of Clients ({REQ_PER_CLIENT} reqs per client)")
    plt.legend()
    plt.grid(True)
    currtime = datetime.now()
    ts = currtime.strftime("%d-%m-%yT%H_%M_%S")
    plt.savefig(f"src_paxos/test/plots/latency_{ts}.png")
    # Lab3 plot code END


if __name__=="__main__":

    # take input at runtime
    parser=argparse.ArgumentParser()
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port",type=int,default=PORT)
    # parser.add_argument("--prob",type=float,default=0.5)
    parser.add_argument("--max-reqs",type=int,default=REQ_PER_CLIENT)
    # parser.add_argument("--num-clients",type=int,default=1)

    args = parser.parse_args()

    # if not 0 <= args.prob <= 1:
    #     print("Probability takes values between 0 and 1")
    
    stock_names = ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo","hi","hello","hey"]

    HOST = args.host
    PORT = args.port

    host = os.getenv("FRONTEND_SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    REQ_PER_CLIENT = args.max_reqs

    eval()

