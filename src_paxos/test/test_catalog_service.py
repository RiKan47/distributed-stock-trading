import os
import socket
import json
import random

HOST = "localhost"
PORT = 6170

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

def test_valid_lookup():
    print("\n\tValid Lookup")
    stock_name = random.choice(valid_stock_names)

    payload = {"name": stock_name}
    result = send_request("lookup", payload)

    if "data" in result:
        print(f"TC Passed: Lookup successful: {result.get('data')}")
    else:
        print(f"TC Failed: Lookup failed: {result.get('error', 'Unknown error')}")

def test_invalid_lookup():
    print("\n\tInvalid Lookup")
    stock_name = random.choice(invalid_stock_names)

    payload = {"name": stock_name}
    result = send_request("lookup", payload)

    if "error" in result:
        print(f"TC Passed: Lookup failed: {result.get('error', 'Unknown error')}")
    else:
        print(f"TC Failed: Lookup successful: {result.get('data')}")

def test_increase_stock():
    print("\n\tIncrease Stock")
    stock_name = random.choice(valid_stock_names)
    quantity = random.randint(1, 10)

    # current data
    current_result = send_request("lookup", {"name": stock_name})
    if "error" in current_result:
        print(f"TC Failed: Could not get current stock quantity: {current_result.get('error')}")
        return

    current_quantity = current_result["data"]["quantity"]

    # increase the stock
    payload = {"name": stock_name, "quantity": quantity}
    updated_result = send_request("increase", payload)

    if "new_quantity" in updated_result and updated_result.get("new_quantity") == current_quantity + quantity:
        print(f"TC Passed: Stock quantity increased from {current_quantity} to {updated_result.get('new_quantity')} ")
    else:
        print(f"TC Failed: Stock increase failed: {updated_result}")

def test_decrease_stock():
    print("\n\tDecrease Stock")
    stock_name = random.choice(valid_stock_names)

    # current data
    current_result = send_request("lookup", {"name": stock_name})
    if "error" in current_result:
        print(f"TC Failed: Could not get initial stock quantity: {current_result.get('error')}")
        return
    
    current_quantity = current_result["data"]["quantity"]

    # decrease the stock
    quantity = random.randint(1, min(current_quantity, 5))
    payload = {"name": stock_name, "quantity": quantity}
    update_result = send_request("decrease", payload)

    if "status" in update_result and update_result.get("new_quantity") == current_quantity - quantity:
        print(f"TC Passed: Stock quantity decreased from {current_quantity} to {update_result.get('new_quantity')}")
    else:
        print(f"TC Failed: Stock decrease failed: {update_result}")

def test_invalid_decrease():
    print("\n\tInvalid Decrease")
    stock_name = random.choice(valid_stock_names)

    # First lookup to get current quantity
    current_result = send_request("lookup", {"name": stock_name})
    if "error" in current_result:
        print(f"TC Failed: Could not get initial stock quantity: {current_result.get('error')}")
        return
    
    current_quantity = current_result["data"]["quantity"]

    # decrease the stock
    quantity = current_quantity + 10
    payload = {"name": stock_name, "quantity": quantity}
    update_result = send_request("decrease", payload)

    if "error" in update_result:
        print(f"TC Passed: Stock quantity decrease failed: {update_result.get('error')}")
    else:
        print(f"TC Failed: Stock decrease didnot fail: {update_result}")
    

def main():
    global HOST, PORT
    host = os.getenv("SERVICE_HOST")
    if host != "" and host!=None: HOST = host

    port = os.getenv("SERVICE_PORT")
    if port != "" and port!=None: PORT = int(port)

    print(f"\t Testing catalog service at {HOST}:{PORT}")

    test_valid_lookup()
    test_invalid_lookup()
    test_increase_stock()
    test_decrease_stock()
    test_invalid_decrease()

if __name__ == "__main__":
    main()