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

# Setup connection with front-end service and perform Lookup for a valid stock
def test_ValidLookup():
    print("\n\tValid Lookup")
    # Establish connection with the front-end service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service")

    stock_name = random.choice(valid_stock_names)

    # message request
    request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    # Lookup request
    sock.sendall(request.encode('utf-8'))

    # Process the response
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)
    result = json.loads(body)
            
    if "data" in result:
        print(f"TC Passed: Lookup successful: {result.get('data')}")
    else:
        print(f"TC Failed: Lookup failed: {result.get('error','Unknown error')}")

    sock.close()

# Setup connection with front-end service and perform Lookup for a valid stock
def test_InvalidLookup():
    print("\n\tInvalid Lookup")
    # Establish connection with the front-end service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))
    print("\tConnected to FE-service")

    stock_name = random.choice(Invalid_stock_names)

    # message request
    request = f"GET /stocks/{stock_name} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"

    # Lookup request
    sock.sendall(request.encode('utf-8'))

    # Process the response
    response = sock.recv(1024).decode('utf-8')

    header, body = response.split(separator,1)
    result = json.loads(body)
            
    if "error" in result:
        print(f"TC Passed: Lookup failed: {result.get('error','Unknown error')}")
    else:
        print(f"TC Failed: Lookup successful: {result.get('data')}")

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

    test_ValidLookup()
    test_InvalidLookup()