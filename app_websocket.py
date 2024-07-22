from flask import Flask, request, jsonify
from flask_cors import CORS
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient
import threading
import time

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

login_manager = WebsocketLoginManager()
angel_client = None
websocket_thread = None
    
def start_websocket():
    global angel_client, websocket_thread

    if websocket_thread and websocket_thread.is_alive():
        return True, "WebSocket is already running"

    if login_manager.auth_token and login_manager.feed_token:
        angel_client = AngelWebSocketClient(
            login_manager.apiKey,
            login_manager.client_code,
            login_manager.auth_token,
            login_manager.feed_token
        )
        websocket_thread = threading.Thread(target=angel_client.connect)
        websocket_thread.start()
        return True, "WebSocket started successfully"
    else:
        return False, "Failed to login"

@app.route('/subscribe', methods=['POST'])
def subscribe():
    global angel_client, websocket_thread

    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange', 'NFO')
    segment = data.get('segment', 'OPTIONS')
    
    if not symbol:
        return jsonify({"success": False, "message": "Symbol is required"}), 400
    
    if not angel_client or not websocket_thread or not websocket_thread.is_alive():
        try:
            success, message = start_websocket()
            time.sleep(1)
            if not success:
                return jsonify({"success": False, "message": f"Failed to start WebSocket: {message}"}), 500
        except Exception as e:
            return jsonify({"success": False, "message": f"Error starting WebSocket: {str(e)}"}), 500

    try:
        success = angel_client.subscribe(symbol, exchange, segment)
        
        if success:
            return jsonify({"success": True, "message": f"Successfully subscribed to {symbol}"})
        else:
            return jsonify({"success": False, "message": f"Failed to subscribe to {symbol}"}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Error during subscription: {str(e)}"}), 500

@app.route('/unsubscribe', methods=['POST'])
def unsubscribe():
    global angel_client
    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange', 'NFO')
    segment = data.get('segment', 'OPTIONS')
    
    if not symbol:
        return jsonify({"success": False, "message": "Symbol is required"}), 400
    
    if not angel_client:
        return jsonify({"success": False, "message": "WebSocket is not connected"}), 400

    success = angel_client.unsubscribe(symbol, exchange, segment)
    
    if success:
        return jsonify({"success": True, "message": f"Successfully unsubscribed from {symbol}"})
    else:
        return jsonify({"success": False, "message": f"Failed to unsubscribe from {symbol}"}), 400

@app.route('/stop', methods=['POST'])
def stop_websocket():
    global angel_client, websocket_thread
    if websocket_thread and websocket_thread.is_alive():
        if angel_client:
            angel_client.disconnect()
        websocket_thread.join()
        angel_client = None
        websocket_thread = None
        return jsonify({"success": True, "message": "WebSocket stopped successfully"})
    else:
        return jsonify({"success": False, "message": "WebSocket is not running"}), 400

if __name__ == '__main__':
    app.run(debug=True)