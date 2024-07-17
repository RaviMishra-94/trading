import socketio

api_key = "423d4066b7841a0ce37218"
secret_key = "Tacp567$rK"
access_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySUQiOiJETEw4NTE0XzQyM0Q0MDY2Qjc4NDFBMENFMzcyMTgiLCJwdWJsaWNLZXkiOiI0MjNkNDA2NmI3ODQxYTBjZTM3MjE4IiwiaXNJbnRlcmFjdGl2ZSI6dHJ1ZSwiaWF0IjoxNzIxMjI5MjU4LCJleHAiOjE3MjEzMTU2NTh9.ds-DnuPV4uQtYkRIixgbioLlX-j-jh-UAKj8KqfxRvI"
user_id = "DLL8514"
publish_format = "JSON"
broadcast_mode = "Full"
# url = "http://192.168.1.163:3000" 
# url = "http://192.168.1.163:3006" 
# url = "http://jainam.ctrade.in:3001" 
url = "http://ctrade.jainam.in:3001"

sio = socketio.Client()

@sio.event
def connect():
    print("Connected to server")

@sio.on("1512-json-full")
def on_message_full(data):
    print("Full data:", data)

@sio.on("1512-json-partial")
def on_message_partial(data):
    print("Partial data:", data)

try:
    sio.connect(
        url,
        socketio_path='/marketdata/socket.io',
        auth={
            'token': access_token,
            'apiKey': api_key,
            'secretKey': secret_key,
            'userID': user_id,
            'publishFormat': publish_format,
            'broadcastMode': broadcast_mode
        }
    )
    
    sio.wait()
except Exception as e:
    print(f"Error connecting to socket: {e}")