import requests, socket
CATALOG_SERVICE_HOST = "172.17.0.3"
CATALOG_SERVICE_PORT = 6170  
def test_order():
    url = "http://172.17.0.2:6170/orders"

    while True:
        ips = input("enter stocke_name quantity s/b : ").split()
        if len(ips) < 3:
            print("enter correct input")
            continue
        type = ""
        if ips[2] == "b" or ips[2] == "buy": type = "buy"
        elif ips[2] == "s" or ips[2] == "sell": type = "sell"
        else:
            print("enter correct input")
            continue

        data = {
            "name": ips[0],
            "quantity": int(ips[1]),
            "type": type
        }

        # print("sending req..")
        response = requests.post(url, json=data)
        # print("req complete..")

        # print(response.status_code)
        print(response.text)




def send_request():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((CATALOG_SERVICE_HOST, CATALOG_SERVICE_PORT))
    try:
        while True:
             # Ask if the client wants to send another message
            continue_sending = input("Send another message? (y/n): ").lower()
            if continue_sending != 'y':
                break
            # Get new message if continuing
            message = input("Enter new message: ")
            sock.sendall(message.encode("utf-8"))
            response = sock.recv(1024).decode("utf-8")
            print("Response:", response)
            
    finally:
        sock.close()
        # sock.shutdown(socket.SHUT_RDWR)

# Usage
send_request()