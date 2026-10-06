
import socket
import json

HOST = "localhost"
PORT = 5001


valid_stocks = ["GameStart", "RottenFishCo", "BoarCo", "MenhirCo", "NvidiaCo", 
                "AppleCo", "BoeingCo", "NikeInc", "StarbucksCo", "HomeDepotInc",
                "GoogleInc", "MetaInc", "NetflixInc", "TeslaInc", "CostcoInc"]
invalid_stocks = ["hi", "hello", "John"]

def process_request(request):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))

    sock.sendall(request.encode('utf-8'))

    resp = sock.recv(1024).decode('utf-8')
    sock.close()
    return resp

def test_cache():
    # cache size set to 3 before starting frontend service
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((HOST, PORT))

    # Case - cache hit
    stock1 = valid_stocks[0]
    print(f"Stock 1: {stock1}")
    request = f"GET /stocks/{stock1} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock1
    # cache list -> [stock1, , ]

    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache hit stock1

    # Case - cache full
    stock2 = valid_stocks[1]
    print(f"Stock 2: {stock2}")
    request = f"GET /stocks/{stock2} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8')  # cache miss stock2

    stock3 = valid_stocks[2]
    print(f"Stock 3: {stock3}")
    request = f"GET /stocks/{stock3} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock3
    # cache list -> [stock3, stock2, stock1]


    stock4 = valid_stocks[3]
    print(f"Stock 4: {stock4}")
    request = f"GET /stocks/{stock4} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock4, cache full, evict stock1
    # cache list -> [stock4, stock3, stock2]


    request = f"GET /stocks/{stock1} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock1, cache full, evict stock2
    # cache list -> [stock1, stock4, stock3]

    # Case - cache ordering
    request = f"GET /stocks/{stock3} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache hit stock3
    # current list -> [stock3, stock1, stock4]

    request = f"GET /stocks/{stock2} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock2, cache full, evict stock4
    # current list -> [stock2, stock3, stock1]

    request = f"GET /stocks/{stock4} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock4, cache full, evict stock1
    # current list -> [stock4, stock2, stock3]

    # Case - cache entry invalidate
    order_data = {
        "name": stock2,
        "quantity": 1,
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
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache invalidate stock2
    # current list -> [stock4, stock3, ]

    request = f"GET /stocks/{stock2} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nConnection: keep-alive\r\n\r\n"
    sock.sendall(request.encode('utf-8'))
    resp = sock.recv(1024).decode('utf-8') # cache miss stock2

    sock.close()

def main():
    test_cache()

if __name__=="__main__":
    main()