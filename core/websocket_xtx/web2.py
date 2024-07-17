import requests
from socketIO_client_nexus import SocketIO, LoggingNamespace

userID = "DLL8514"
password = "Anua702#a$"
publicKey = "9de916199527c9409f9704"
publishFormat = "JSON"
broadcastFormat = "Full"
url = "http://192.168.1.163:3000"

data = {
    "userID": userID,
    "password": password,
    "publicKey": publicKey,
    "source": "WEB"
}

response = requests.post(
    url + "/auth/login",
    json=data,
    headers={
        'Content-Type': 'application/json',
        'Content-Length': str(len(str(data)))
    }
)

body = response.json()

if body.get("type") == "success":
    if body.get("result", {}).get("token"):
        token = body["result"]["token"]
        socket = SocketIO(
            url,
            3000,
            params={
                'token': token,
                'userID': userID,
                'publishFormat': publishFormat,
                'broadcastMode': broadcastFormat
            },
            namespace=LoggingNamespace
        )

        def on_connect():
            print("Connected")

        socket.on('connect', on_connect)
        socket.wait()
    else:
        print(body.get("description"))
