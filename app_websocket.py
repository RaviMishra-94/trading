from flask import Flask, request, jsonify
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebSocketManager, AngelWebSocketClient
import threading
import logzero as logger

app = Flask(__name__)


class FlaskWebSocketManager(WebSocketManager):
    def __init__(self):
        super().__init__()
        self.websocket_thread = None

    def start_in_thread(self):
        if self.websocket_thread and self.websocket_thread.is_alive():
            return False, "WebSocket is already running"

        if not self.login_manager.login():
            return False, "Failed to login"

        self.angel_client = AngelWebSocketClient(
            api_key=self.login_manager.apiKey,
            client_code=self.login_manager.client_code,
            auth_token=self.login_manager.auth_token,
            feed_token=self.login_manager.feed_token,
        )
        self.angel_client.connect()
        logger.info("AngelOne WebSocket connected successfully")

        self.websocket_thread = threading.Thread(target=self.run)
        self.websocket_thread.start()
        return True, "WebSocket started successfully"

    def run(self):
        try:
            while not self.shutdown_event.is_set():
                self.shutdown_event.wait(1)
        except Exception as e:
            logger.error(f"An error occurred in WebSocket thread: {e}")
        finally:
            self.stop()

manager = FlaskWebSocketManager()

@app.route('/start', methods=['POST'])
def start_websocket():
    success, message = manager.start_in_thread()
    return jsonify({"success": success, "message": message})

@app.route('/subscribe', methods=['POST'])
def subscribe():
    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange', 'NFO')
    segment = data.get('segment', 'OPTIONS')
    
    if not symbol:
        return jsonify({"success": False, "message": "Symbol is required"}), 400
    
    if not manager.angel_client:
        return jsonify({"success": False, "message": "WebSocket is not connected"}), 400

    success = manager.angel_client.subscribe(symbol, exchange, segment)
    
    if success:
        return jsonify({"success": True, "message": f"Successfully subscribed to {symbol}"})
    else:
        return jsonify({"success": False, "message": f"Failed to subscribe to {symbol}"}), 400

@app.route('/unsubscribe', methods=['POST'])
def unsubscribe():
    data = request.json
    symbol = data.get('symbol')
    exchange = data.get('exchange', 'NFO')
    segment = data.get('segment', 'OPTIONS')
    
    if not symbol:
        return jsonify({"success": False, "message": "Symbol is required"}), 400
    
    if not manager.angel_client:
        return jsonify({"success": False, "message": "WebSocket is not connected"}), 400

    success = manager.angel_client.unsubscribe(symbol, exchange, segment)
    
    if success:
        return jsonify({"success": True, "message": f"Successfully unsubscribed from {symbol}"})
    else:
        return jsonify({"success": False, "message": f"Failed to unsubscribe from {symbol}"}), 400

@app.route('/stop', methods=['POST'])
def stop_websocket():
    if manager.websocket_thread and manager.websocket_thread.is_alive():
        manager.stop()
        manager.websocket_thread.join()
        return jsonify({"success": True, "message": "WebSocket stopped successfully"})
    else:
        return jsonify({"success": False, "message": "WebSocket is not running"}), 400

if __name__ == '__main__':
    app.run(debug=True)