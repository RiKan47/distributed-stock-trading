import os
import socket
import random
import json

HOST = "localhost"
PORT = 5001

stock_names = ["GameStart","RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
               "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo","HomeDepotInc",
               "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc"]

separator = "\r\n\r\n"

def create_order():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE service - POST /orders request")

    stock_name = random.choice(stock_names)
    quantity = random.randint(1, 5)
    order_type = random.choice(["buy", "sell"])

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

    sock.sendall(request.encode('utf-8'))
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)

    result = json.loads(body) # {"data": {"transaction_number": transaction_number}}

    sock.close()

    if "data" in result and "transaction_number" in result["data"]:
        return {
            "order_number": result["data"]["transaction_number"],
            "name": stock_name,
            "quantity": quantity,
            "type": order_type
        }
    return None


def test_valid_order_retrieval():
    print("\n\tValid Order Retrieval")

    # Order
    order_details = create_order()
    if not order_details:
        print("TC Failed: Could not create an order for testing")
        return
    
    print(f"\t{order_details}")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE service - GET /orders/ request")

    request = f"GET /orders/{order_details['order_number']} HTTP/1.1\r\nHOST: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    
    sock.sendall(request.encode('utf-8'))

    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator, 1)
    result = json.loads(body)

    if "data" not in result:
        print(f"\tTC Failed: Order retrieval failed: {result.get('error', 'Unknown error')}")
        sock.close()
        return

    retrieved_order = result["data"]
    # print(f"Retrieved order: {retrieved_order}")
    if retrieved_order.get("name") == order_details['name'] and int(retrieved_order.get("quantity")) == order_details['quantity'] and retrieved_order.get("type") == order_details["type"]:
        print(f"\tVerified - Transaction {order_details['order_number']}: {order_details['name']}, {order_details['type']}, {order_details['quantity']}")
        print("TC Passed: Order retrieval successful and verified")
    else:
        print(f"Verification failed - Transaction {order_details['order_number']}: {order_details['name']}, {order_details['type']}, {order_details['quantity']}")
        print("TC Failed: Order content verification failed")

    sock.close()
    
def test_invalid_order_retrieval():
    print("\n\tInvalid Order Retrieval")

    invalid_transaction = 9999

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service - GET /orders request")

    request = f"GET /orders/{invalid_transaction} HTTP/1.1\r\nHOST: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    sock.sendall(request.encode('utf-8'))

    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator, 1)
    result = json.loads(body)

    if "error" in result:
        print(f"TC Passed: Order retrieval failed: {result.get('error')}")
    else:
        print(f"TC Failed: Order retreival returned some data: {result.get('data')}")

    sock.close()

def test_multiple_orders():
    print("\n\tMultiple Orders test")

    orders = []
    for _ in range(3):
        order_details = create_order()
        if order_details:
            orders.append(order_details)
    
    if not orders:
        print("TC Failed: Could not create any orders for testing")
        return
    
    print(f"\tCreated {len(orders)} orders for testing")

    success_count = 0

    for order_details in orders:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((HOST, PORT))

        request = f"GET /orders/{order_details['order_number']} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

        sock.sendall(request.encode('utf-8'))

        response = sock.recv(1024).decode('utf-8')

        header, body = response.split(separator, 1)
        result = json.loads(body)

        if "data" in result:
            retrieved_order = result["data"]

            if retrieved_order.get("name") == order_details["name"] and int(retrieved_order.get("quantity")) == order_details["quantity"] and retrieved_order.get("type") == order_details["type"]:
                success_count += 1
                print(f"\tVerified - Transaction {order_details['order_number']}: {order_details['name']}, {order_details['type']}, {order_details['quantity']}")
                # print("TC Passed: Order retrieval successful and verified")
            else:
                print(f"\tVerification failed - Transaction {order_details['order_number']}: {order_details['name']}, {order_details['type']}, {order_details['quantity']}")
                # print("TC Failed: Order content verification failed")

        sock.close()

    if success_count == len(orders):
        print(f"TC Passed: All {len(orders)} orders retrieved and verified successfully")
    else:
        print(f"TC Failed: Only {success_count} orders retreived and verified out of {len(orders)} orders")    

def main():
    global HOST, PORT
    host = os.getenv("FRONTEND_SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("FRONTEND_SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    test_valid_order_retrieval()
    test_invalid_order_retrieval()
    test_multiple_orders()

if __name__ == "__main__":
    main()