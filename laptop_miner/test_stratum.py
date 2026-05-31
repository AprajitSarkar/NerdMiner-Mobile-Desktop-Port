import socket, json
s = socket.create_connection(('sha256.unmineable.com', 3333))
s.sendall(b'{"id": 1, "method": "mining.subscribe", "params": []}\n')
print("Resp 1:", s.recv(4096).decode('utf-8'))
s.sendall(b'{"id": 2, "method": "mining.authorize", "params": ["XNO:nano_1z3crcqt34kzgjr6cpo9wqnpoec7bpebjduw847tmbir6tirjcnrs5hjyswz.test", "x"]}\n')
print("Resp 2:", s.recv(4096).decode('utf-8'))
