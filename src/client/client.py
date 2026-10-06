import argparse
import socket
import random
import time
import json
import os
from concurrent.futures import ThreadPoolExecutor


config = {
    "HOST": "172.17.0.4",  # front-end service IP 
    "PORT": 6175,          # front-end service port
}

class Client:
    def __init__(self,probability):
        self.probability = probability
        self.socket = None
        self.orders = []    # Track successful orders

    
    def connect(self):
        # Establish connection with the front-end service
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(60)
            print(f"Attempting to connect to {config['HOST']}:{config['PORT']}...")
            self.socket.connect(( config["HOST"],  config["PORT"]))
            print("Connected to FE-service")
        except socket.timeout:
            print(f"Connection Timout: Could not connect to {config['HOST']}")
    
    def disconnect(self):
        # Close the connection
        if self.socket:
            self.socket.close()
            self.socket = None

    def send_request(self, request):
        # Send the request
        self.socket.sendall(request.encode('utf-8'))
        # print(f"Sent req {request} to FE")
        # Process the response
        response = self.socket.recv(1024).decode('utf-8')
        # print(f"resp received from FE")
        return response


    def stock_lookup(self,stock_name, c):
        request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: { config['HOST']}:{ config['PORT']}\r\nConnection: keep-alive\r\n\r\n"

        # Send request to front-end and capture the response
        response = self.send_request(request)
        print(f"response from FE for client : {c}")
        if not response:
            print(f"None response for client {c}")
            return None
            
        # parsing header and body
        header, body = response.split("\r\n\r\n",1)
        result = json.loads(body)
              
        if "data" in result:
            print(f"Lookup successful client {c}: {result.get('data')}")
            return result.get("data")
        else:
            print(f"Lookup failed client {c} for {stock_name}: {result.get('error','Unknown error')}")
            return None


    def place_order(self, stock_name, quantity, order_type):

        # Order data
        order_data = {
            "name": stock_name,
            "quantity": quantity,
            "type": order_type
        }

        json_data = json.dumps(order_data)

        # Build Request
        request = (
            f"POST /orders HTTP/1.1\r\n"
            f"HOST: { config['HOST']}:{ config['PORT']}\r\n"
            f"Connection: keep-alive\r\n"
            f"Connection-Type: application/json\r\n"
            f"\r\n"
            f"{json_data}"
        )

        # print(f"Sending order req to FE")
        # Send request to FE-service
        response = self.send_request(request)
        # print(f"Order Request Sent: {json_data}")

        if not response:
            print("Error: no response")
            return
        
        # Parsing header and body
        headers, body = response.split("\r\n\r\n", 1)

        result = json.loads(body)

        if "data" in result: # Successful order placed
            txn_data = result.get('data')
            self.orders.append({"transaction_number": txn_data["transaction_number"], "stock_name": stock_name, "quantity": quantity, "type": order_type})
            print(f"Order successful: Transaction #{result.get('data').get('transaction_number')}")
            return
        else:
            print(f"Order failed: {result.get('error','Unknown error')}")
            return
    

    def retrieve_order(self, order_number):
        request = (
            f"GET /orders/{order_number} HTTP/1.1\r\n"
            f"Host: {config['HOST']}:{config['PORT']}\r\n"
            f"Connection: keep-alive\r\n\r\n"
        )

        response = self.send_request(request)

        if not response:
            return None
        
        headers, body = response.split("\r\n\r\n", 1)
        result = json.loads(body)
        return result.get("data")


    def verify_orders(self):
        for order in self.orders:
            server_data = self.retrieve_order(order['transaction_number'])

            if not server_data:
                print(f"Verification failed: Transaction {order['transaction_number']} not found")
                continue

            # if server_data.get("name") != order["stock_name"]:
            #     print("failed stock_name")
            #     print(f"Verification failed - Transaction {order['transaction_number']}: {order['stock_name']}, {order['type']}, {order['quantity']}")

            # if server_data.get("quantity") != order["quantity"]:
            #     print("failed quantity")
            #     print(type(server_data.get("quantity")))
            #     print(type(order["quantity"]))
            #     print(f"Verification failed - Transaction {order['transaction_number']}: {order['stock_name']}, {order['type']}, {order['quantity']}")

            # if server_data.get("type") != order["type"]:
            #     print("failed type")
            #     print(f"Verification failed - Transaction {order['transaction_number']}: {order['stock_name']}, {order['type']}, {order['quantity']}")


            # print(f"\tserver_dat: {server_data}")

            if int(server_data.get("number")) == int(order["transaction_number"]) and server_data.get("name") == order["stock_name"] and int(server_data.get("quantity")) == order["quantity"] and server_data.get("type") == order["type"]:
                print(f"Verified - Transaction {order['transaction_number']}: {order['stock_name']}, {order['type']}, {order['quantity']}")
            else:
                print(f"Verification failed - Transaction {order['transaction_number']}: {order['stock_name']}, {order['type']}, {order['quantity']}")



    def session(self,stock_names, max_reqs, c):
        self.connect()

        for _ in range(max_reqs):
            # select a stock randomly to run lookup
            stock_name = random.choice(stock_names)

            print(f"lookup stock {stock_name} for client {c} ")
            # Look up the stock
            stock_info = self.stock_lookup(stock_name, c)
            print(f"lookup stock {stock_name}  done for client {c} ")

            if stock_info and stock_info["quantity"] > 0:
                # with probability p, place an order
                if random.random() < self.probability:
                    # Order a random quantity between 1 and minimum of available quantity or 20
                    quantity = random.randint(1,min(stock_info["quantity"], 20))
                    
                    # randomly pick a order-type, "buy" or "sell"
                    order_type = random.choice(["buy","sell"])

                    # print(f"Placing order: {stock_name}, {quantity}, {order_type}")
                    self.place_order(stock_name, quantity, order_type)
                    # print(f"Placed order: {stock_name}, {quantity}, {order_type}")

            # time.sleep(random.uniform(5, 10)) # adjusting delay to confirm replication working during crash
        
        # time.sleep(10) # let orders process and then verify order:
        
        self.verify_orders()
        self.disconnect()


if __name__=="__main__":

    # take input at runtime
    parser=argparse.ArgumentParser()
    parser.add_argument("--host", default= config["HOST"])
    parser.add_argument("--port",type=int,default= config["PORT"])
    parser.add_argument("--prob",type=float,default=0.5)
    parser.add_argument("--max-reqs",type=int,default=10)
    parser.add_argument("--num-clients",type=int,default=3)

    args = parser.parse_args()
    prob = args.prob

    if not 0 <= prob <= 1:
        print(f"Probability takes values between 0 and 1 only. {prob} is invalid, taking default value 0.5")
        prob = 0.5
    
    
    # stock_names = ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo","hi","hello"]
    stock_names = ["GameStart","RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
               "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo","HomeDepotInc",
               "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc", "hi", "hello", "John"]

    host = os.getenv("FRONTEND_SERVICE_HOST")
    if host != "" and host!=None: config["HOST"] = host

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port != None: config["PORT"] = int(port)

    # Thread pool
    executor = ThreadPoolExecutor(max_workers=args.num_clients)

    for c in range(args.num_clients):
        client = Client(prob)
        executor.submit(client.session, stock_names, args.max_reqs, c)
