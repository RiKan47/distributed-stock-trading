import socket, time


HOST = "172.17.0.2"  # Server IP
PORT = 6169          # Server port

# Create a persistent connection
client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client_socket.connect((HOST, PORT))

def send_request(request):
    client_socket.sendall(request.encode('utf-8'))
    response = client_socket.recv(4096).decode('utf-8')
    print("Response:\n", response)

#Alt: requests.session, requests.get("http://172.17.0.2:6169/ping")

# Send multiple requests over the same connection
send_request("GET /ping HTTP/1.1\r\nHost: 172.17.0.2\r\n\r\n")
time.sleep(2)
send_request("GET /ping2 HTTP/1.1\r\nHost: 172.17.0.2\r\n\r\n") 
time.sleep(2)
send_request("GET /echo?message=hello HTTP/1.1\r\nHost: 172.17.0.2\r\n\r\n")

client_socket.close()  # Close when done