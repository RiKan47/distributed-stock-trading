import argparse
import socket
import random
import json
import os

HOST = "172.17.0.2" # front-end service IP 
PORT = 6169 # front-end service port

valid_stock_names =  ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo"]
Invalid_stock_names = ["hi","hello","hey"]

separator = "\r\n\r\n"



def test_OrderSell():
    print("\n\tValid Lookup & Order-Sell")
    # Establish connection with the front-end service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service")

    # Valid Lookup
    stock_name = random.choice(valid_stock_names)

    # message request
    request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    # Lookup request
    sock.sendall(request.encode('utf-8'))

    # Process the response
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)
    result = json.loads(body)
            
    if "data" in result: # Order-Sell
        # current stock quantity in catalog
        prev_quantity = result.get("data").get("quantity")

        # random quantity to sell
        sell_quantity = random.randint(1, 20)
        
        # expected quantity after successful trade order
        expected_quantity = prev_quantity + sell_quantity

        order_data = {
            "name": stock_name,
            "quantity": sell_quantity,
            "type": "sell"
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

        # Trade order
        sock.sendall(request.encode('utf-8'))

        response = sock.recv(1024).decode('utf-8')
        header, body = response.split(separator,1)

        result = json.loads(body) # {"data": {"transaction_number": transaction_number}}

        # Verify new_quantity by Stock Lookup
        # Lookup begin
        # message request
        request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

        # Lookup request
        sock.sendall(request.encode('utf-8'))

        # Process the response
        response = sock.recv(1024).decode('utf-8')

        header, body = response.split(separator,1)
        result = json.loads(body)
        # Lookup End

        if expected_quantity == result.get("data").get("quantity"):
            print(f"TC Passed: Sell-Order successful")
        else:
            print(f"TC Failed: Sell-Order failed")    

    else:
        err = result.get('error','Unknown error')
        print(f"TC Failed: Lookup failed: {err}")

    sock.close()

def test_ValidOrderBuy():
    print("\n\tValid Lookup & Order-Buy")
    # Establish connection with the front-end service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service")

    # Valid Lookup
    stock_name = random.choice(valid_stock_names)

    # message request
    request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    # Lookup request
    sock.sendall(request.encode('utf-8'))

    # Process the response
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)
    result = json.loads(body)
            
    if "data" in result: # Order-Sell
        # current stock quantity in catalog
        prev_quantity = result.get("data").get("quantity")

        # random quantity to sell
        sell_quantity = random.randint(1, min(prev_quantity,20))
        
        # expected quantity after successful trade order
        expected_quantity = prev_quantity - sell_quantity

        order_data = {
            "name": stock_name,
            "quantity": sell_quantity,
            "type": "buy"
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

        # Trade order
        sock.sendall(request.encode('utf-8'))

        response = sock.recv(1024).decode('utf-8')
        header, body = response.split(separator,1)

        result = json.loads(body) # {"data": {"transaction_number": transaction_number}}

        # Verify new_quantity by Stock Lookup
        
        # Lookup begin
        # message request
        request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

        # Lookup request
        sock.sendall(request.encode('utf-8'))

        # Process the response
        response = sock.recv(1024).decode('utf-8')

        header, body = response.split(separator,1)
        result = json.loads(body)
        # Lookup End

        if expected_quantity == result.get("data").get("quantity"):
            print(f"TC Passed: Buy-Order successful")
        else:
            print(f"TC Failed: Buy-Order failed")    

    else:
        err = result.get('error','Unknown error')
        print(f"TC Failed: Lookup failed: {err}")

    sock.close()

def test_InvalidOrderBuy():
    print("\n\tInvalid Order Buy") # Invalid when buy-order quantity is more than catalog-stock quantity
    # Establish connection with the front-end service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service")

    # Valid Lookup
    stock_name = random.choice(valid_stock_names)

    # message request
    request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    # Lookup request
    sock.sendall(request.encode('utf-8'))

    # Process the response
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)
    result = json.loads(body)
            
    if "data" in result: # Order-Sell
        # current stock quantity in catalog
        prev_quantity = result.get("data").get("quantity")

        # random quantity to sell
        sell_quantity = prev_quantity + 1
        
        # expected quantity after successful trade order
        expected_quantity = prev_quantity

        order_data = {
            "name": stock_name,
            "quantity": sell_quantity,
            "type": "buy"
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

        # Trade order
        sock.sendall(request.encode('utf-8'))

        response = sock.recv(1024).decode('utf-8')
        header, body = response.split(separator,1)

        result = json.loads(body) # {"error": "Not enough stock to buy"}

        if "error" in result:
            err = result.get("error")
            print(f"\tOK: Order-buy failed, message received {err}")

        # Verify new_quantity by Stock Lookup
        # Lookup begin
        # message request
        request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

        # Lookup request
        sock.sendall(request.encode('utf-8'))

        # Process the response
        response = sock.recv(1024).decode('utf-8')

        header, body = response.split(separator,1)
        result = json.loads(body)
        # Lookup End

        if expected_quantity == result.get("data").get("quantity"):
            print(f"TC Passed: Buy-Order not successful")
        else:
            print(f"TC Failed: expected same quantity as previous")    

    else:
        err = result.get('error','Unknown error')
        print(f"TC Failed: Lookup failed: {err}")

    sock.close()

if __name__=="__main__":
    # take input at runtime
    parser=argparse.ArgumentParser()
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port",type=int,default=PORT)

    args = parser.parse_args()

    HOST = args.host
    PORT = args.port

    host = os.getenv("FRONTEND_SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    test_OrderSell() # Valid stock lookup with sell-order
    test_ValidOrderBuy() # Valid stock lookup with valid buy-order
    test_InvalidOrderBuy() # Valid stock lookup with invalid asin larger quantity than available buy-order