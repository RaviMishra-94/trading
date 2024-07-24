# angelone.py
from flask import Flask, request, jsonify
from flask_cors import CORS
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient
import globals
import threading

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

def initialize_websocket():
    login_manager = WebsocketLoginManager()
    globals.ws_client = AngelWebSocketClient(login_manager)
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            globals.ws_client.connect()
            print("WebSocket connected successfully")
            break
        except Exception as e:
            print(f"WebSocket connection attempt {attempt + 1} failed: {str(e)}")
            if attempt == max_retries - 1:
                print("Failed to connect to WebSocket after maximum retries")


@app.route('/subscribe', methods=['POST'])
def subscribe():
    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange')
    segment = data.get('segment')
    mode = data.get('mode', 1)

    if not all([symbol, exchange, segment]):
        return jsonify({"error": "Missing required parameters"}), 400

    if globals.ws_client.subscribe(symbol, exchange, segment, mode):
        return jsonify({"message": f"Subscribed to {symbol} on {exchange} ({segment})"}), 200
    else:
        return jsonify({"error": "Subscription failed"}), 500

@app.route('/unsubscribe', methods=['POST'])
def unsubscribe():
    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange')
    segment = data.get('segment')
    mode = data.get('mode', 1)

    if not all([symbol, exchange, segment]):
        return jsonify({"error": "Missing required parameters"}), 400

    if globals.ws_client.unsubscribe(symbol, exchange, segment, mode):
        return jsonify({"message": f"Unsubscribed from {symbol} on {exchange} ({segment})"}), 200
    else:
        return jsonify({"error": "Unsubscription failed"}), 500

def run_flask():
    app.run(port=5001)

if __name__ == '__main__':
    
    flask_thread = threading.Thread(target=run_flask)
    flask_thread.start()
    
    print("Flask app is running on http://localhost:5001")
    initialize_websocket()
    
    try:
        while True:
            pass
    except KeyboardInterrupt:
        print("Shutting down...")