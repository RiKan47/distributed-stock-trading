import argparse
import socket
import random
import time
import json
import matplotlib.pyplot as plt
from concurrent.futures import ThreadPoolExecutor
import threading
import os
from datetime import datetime

HOST = "localhost"  # Frontend service IP
PORT = 5001          # Frontend service port
NUM_CLIENTS = 5      # Concurrent clients
REQ_PER_CLIENT = 150  # Requests per client
# STOCK_NAMES = ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo"]
STOCK_NAMES = ["GameStart","RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
               "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo","HomeDepotInc",
               "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc", "hi", "hello", "john"]

# Thread-safe storage
lookup_results = {}
order_results = {}
retrieve_results = {}
lock = threading.Lock()

class Client:
    def __init__(self, probability):
        self.probability = probability
        self.socket = None
        self.orders = [] # Store transaction numbers
    
    def connect(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.connect((HOST, PORT))

    
    def close(self):
        self.socket.close()

    def stock_lookup(self):
        stock = random.choice(STOCK_NAMES)
        request = f"GET /stocks/{stock} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
        
        start = time.time()
        self.socket.sendall(request.encode())
        response = self.socket.recv(1024).decode()
        latency = (time.time() - start) * 1000  # ms
        
        with lock:
            if self.probability not in lookup_results:
                lookup_results[self.probability] = []
            lookup_results[self.probability].append(latency)
        return json.loads(response.split("\r\n\r\n")[1]) if "\r\n\r\n" in response else None

    def place_order(self, stock_info):
        if not stock_info or stock_info["quantity"] < 1:
            return
        
        order = {
            "name": stock_info["name"],
            "quantity": random.randint(1, min(10, stock_info["quantity"])),
            "type": random.choice(["buy", "sell"])
        }
        request = f"POST /orders HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\nContent-Type: application/json\r\n\r\n{json.dumps(order)}"
        
        start = time.time()
        self.socket.sendall(request.encode())
        response = self.socket.recv(1024).decode()
        latency = (time.time() - start) * 1000  # ms
        
        with lock:
            if self.probability not in order_results:
                order_results[self.probability] = []
            order_results[self.probability].append(latency)
        
        # saving successfull transactions
        try:
            if "\r\n\r\n" in response:
                body = response.split("\r\n\r\n")[1]
                result = json.loads(body)
                if "data" in result and "transaction_number" in result["data"]:
                    self.orders.append(result["data"]["transaction_number"])
        except Exception as e:
            print(f"exception at perf_test.place_order(), {e}")

    def retrieve_order(self, order_number):
        request = (
            f"GET /orders/{order_number} HTTP/1.1\r\n"
            f"Host: {HOST}:{PORT}\r\n"
            f"Connection: keep-alive\r\n\r\n"
        )
        
        start = time.time()
        self.socket.sendall(request.encode())
        resp = self.socket.recv(1024).decode()
        latency = (time.time() - start) * 1000 # ms

        with lock:
            if self.probability not in retrieve_results:
                retrieve_results[self.probability] = []
            retrieve_results[self.probability].append(latency)

    def run_session(self):
        self.connect()
        for _ in range(REQ_PER_CLIENT):
            stock_data = self.stock_lookup()
            if random.random() < self.probability:
                self.place_order(stock_data.get("data") if stock_data else None)

            # time.sleep(0.05)  # Add slight delay between requests

        for order_number in self.orders:
            self.retrieve_order(order_number)
        self.close()

def run_test(probability):
    # cold start
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    request = f"GET /stocks/hi HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode())
    sock.recv(1024).decode()

    order = {
            "name": "GameStart",
            "quantity": random.randint(1, 10),
            "type": random.choice(["buy", "sell"])
        }
    request = f"POST /orders HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\nContent-Type: application/json\r\n\r\n{json.dumps(order)}"
    sock.sendall(request.encode())
    sock.recv(1024).decode()

    request = (
            f"GET /orders/99999 HTTP/1.1\r\n"
            f"Host: {HOST}:{PORT}\r\n"
            f"Connection: keep-alive\r\n\r\n"
        )
    sock.sendall(request.encode())
    sock.recv(1024).decode()
    
    sock.close()
    

    with ThreadPoolExecutor(max_workers=NUM_CLIENTS) as executor:
        clients = [Client(probability) for _ in range(NUM_CLIENTS)]
        for client in clients:
            executor.submit(client.run_session)


def main():
    global HOST, PORT
    # parser = argparse.ArgumentParser()
    # parser.add_argument("--host", default=HOST)
    # parser.add_argument("--port", type=int, default=PORT)
    # args = parser.parse_args()

    # global HOST, PORT
    # HOST, PORT = args.host, args.port

    host = os.getenv("FRONTEND_SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    probabilities = [0, 0.2, 0.4, 0.6, 0.8]
    avg_lookups = []
    avg_orders = []
    avg_retrieves = []

    for p in probabilities:
        run_test(p)
        
        # Calculate averages
        avg_lookup = sum(lookup_results[p])/len(lookup_results[p]) if lookup_results.get(p) else 0
        avg_order = sum(order_results[p])/len(order_results[p]) if order_results.get(p) else 0
        avg_retrieve = sum(retrieve_results[p])/len(retrieve_results[p]) if retrieve_results.get(p) else 0

        avg_lookups.append(avg_lookup)
        avg_orders.append(avg_order)
        avg_retrieves.append(avg_retrieve)
        print(f"Probability {p*100}%:")
        print(f"\tLookup latency: {avg_lookup:.2f}ms")
        print(f"\tOrder latency: {avg_order:.2f}ms")
        print(f"\tOrder retrieval latency: {avg_retrieve:.2f}ms")

    # Lab 2 plot code reused
    # Plot results
    plt.figure(figsize=(10, 6))
    plt.plot([p*100 for p in probabilities], avg_lookups, marker='o', label='Stock Lookups')
    plt.plot([p*100 for p in probabilities], avg_orders, marker='o', label='Order Requests')
    plt.plot([p*100 for p in probabilities], avg_retrieves, marker='o', label='Order Retrievals')
    plt.xlabel('Trade Probability (%)')
    plt.ylabel('Average Latency (ms)')
    plt.title(f'Service Latency vs Trade Probability - Num of clients:{NUM_CLIENTS}, REQ_PER_CLIENT:{REQ_PER_CLIENT}')
    plt.legend()
    plt.grid(True)
    currtime = datetime.now()
    ts = currtime.strftime("%d-%m-%yT%H_%M_%S")
    plt.savefig(f"src/test/plots/latency_{ts}.png")
    plt.show()

if __name__ == "__main__":
    main()
