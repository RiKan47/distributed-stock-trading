import os
import socket
import json
import random

HOST = "localhost"
PORT = 6177

valid_stock_names = ["GameStart","RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
                   "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo","HomeDepotInc",
                   "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc"]
invalid_stock_names = ["hi", "hello", "hii"]

def send_request(action, payload):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))

    request = f"{action}:{json.dumps(payload)}"

    sock.sendall(request.encode('utf-8'))

    response = sock.recv(1024).decode('utf-8')
    result = json.loads(response)

    sock.close()
    return result


def test_valid_buy():
    print("\n\tValid Buy Order")
    stock = random.choice(valid_stock_names)
    quantity = random.randint(1, 5)
    payload = {"name": stock, "quantity": quantity}
    result = send_request("buy", payload)
    if "data" in result and "transaction_number" in result["data"]:
        print(f"TC Passed: Buy order successful: {result.get('data')}")
        return result["data"]["transaction_number"], stock, quantity
    else:
        print(f"TC Failed: Buy order failed: {result.get('error', 'Unknown error')}")
        return None, stock, quantity

def test_invalid_buy():
    print("\n\tInvalid Buy Order")
    stock = random.choice(valid_stock_names)
    payload = {"name": stock, "quantity": 0}
    result = send_request("buy", payload)
    if "error" in result:
        print(f"TC Passed: OK - Invalid buy order failed")
    else:
        print(f"TC Failed: Buy order was successful: {result.get('data')}")

def test_invalid_buy_2():
    print("\n\tInvalid Buy Order - Invalid Stock")
    stock = random.choice(invalid_stock_names)
    payload = {"name": stock, "quantity": 1}
    result = send_request("buy", payload)
    if "error" in result:
        print(f"TC Passed: OK - Invalid buy order failed")
    else:
        print(f"TC Failed: Buy order was successful: {result.get('data')}")

def test_valid_sell():
    print("\n\tValid Sell Order")
    stock = random.choice(valid_stock_names)
    quantity = random.randint(1, 5)
    payload = {"name": stock, "quantity": quantity}
    
    result = send_request("sell", payload)
    if "data" in result and "transaction_number" in result["data"]:
        print(f"TC Passed: Sell order successful: {result.get('data')}")
        return result["data"]["transaction_number"], stock, quantity
    else:
        print(f"TC Failed: Sell order failed")
        return None, stock, quantity
    
def test_invalid_sell():
    print("\n\tInvalid Sell Order")
    stock = random.choice(valid_stock_names)
    payload = {"name": stock, "quantity": 0}
    result = send_request("sell", payload)
    if "error" in result:
        print(f"TC Passed: OK - Invalid sell order failed")
    else:
        print(f"TC Failed: Sell order was successful: {result.get('data')}")

def test_invalid_sell_2():
    print("\n\tInvalid Sell Order - Invalid Stock")
    stock = random.choice(invalid_stock_names)
    payload = {"name": stock, "quantity": 1}
    result = send_request("sell", payload)
    if "error" in result:
        print(f"TC Passed: OK - Invalid stock sell order failed: {result.get('error', 'Unknown error')}")
    else:
        print(f"TC Failed: Sell invalid stock was not rejected: {result}")

def test_valid_get_order(transaction_number):
    print("\n\tValid Get Order")
    payload = {"transaction_number": transaction_number}
    result = send_request("get_order", payload)
    if "data" in result and int(result["data"].get("number")) == int(transaction_number):
        print(f"TC Passed: Get order successful: {result.get('data')}")
    else:
        print(f"TC Failed: Get order failed: {result.get('error', 'Unknown error')}")

def test_valid_get_order_2():
    print("\n\tValid Get order - Transaction number not logged yet")
    payload = {"transaction_number": 99999}
    result = send_request("get_order", payload)
    if "error" in result:
        print(f"TC Passed: OK - get order failed as transaction number is not logged yet")
    else:
        print(f"TC Failed: maybe '99999' transaction number is logged: {result}")

def main():
    global HOST, PORT
    host = os.getenv("SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    print(f"\nTesting Order Service at {HOST}:{PORT}")

    order_num, stock, quantity = test_valid_buy()
    test_invalid_buy()
    test_invalid_buy_2()
    order_num2, stock, quantity = test_valid_sell()
    test_invalid_sell()
    test_invalid_sell_2()

    if order_num is not None:
        test_valid_get_order(order_num)
    test_valid_get_order_2()

if __name__ == "__main__":
    main()