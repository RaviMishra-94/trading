# websocket_call.py
from .websocket_angelone_FnO import AngelWebSocketClient, WebsocketLoginManager
import threading
import time

class WebsocketCall:
    def __init__(self):
        self.login_manager = WebsocketLoginManager()
        self.angel_client = None
        self.websocket_thread = None

    def start_websocket(self):
        if self.websocket_thread and self.websocket_thread.is_alive():
            return True, "WebSocket is already running"

        if self.login_manager.auth_token and self.login_manager.feed_token:
            self.angel_client = AngelWebSocketClient(
                self.login_manager.apiKey,
                self.login_manager.client_code,
                self.login_manager.auth_token,
                self.login_manager.feed_token
            )
            self.websocket_thread = threading.Thread(target=self.angel_client.connect)
            self.websocket_thread.start()
            return True, "WebSocket started successfully"
        else:
            return False, "Failed to login"

    def subscribe(self, symbol):
        if not symbol:
            return False, "Symbol is required"
        
        if not self.angel_client or not self.websocket_thread or not self.websocket_thread.is_alive():
            try:
                success, message = self.start_websocket()
                time.sleep(1)
                if not success:
                    return False, f"Failed to start WebSocket: {message}"
            except Exception as e:
                return False, f"Error starting WebSocket: {str(e)}"

        try:
            success = self.angel_client.subscribe(symbol, 'NFO', 'OPTIONS')
            
            if success:
                return True, f"Successfully subscribed to {symbol}"
            else:
                return False, f"Failed to subscribe to {symbol}"
        except Exception as e:
            return False, f"Error during subscription: {str(e)}"

    def unsubscribe(self, symbol, exchange="NFO", segment="OPTIONS"):
        if not symbol:
            return False, "Symbol is required"
        
        if not self.angel_client:
            return False, "WebSocket is not connected"

        success = self.angel_client.unsubscribe(symbol, exchange, segment)
        
        if success:
            return True, f"Successfully unsubscribed from {symbol}"
        else:
            return False, f"Failed to unsubscribe from {symbol}"

    def stop_websocket(self):
        if self.websocket_thread and self.websocket_thread.is_alive():
            if self.angel_client:
                self.angel_client.disconnect()
            self.websocket_thread.join()
            self.angel_client = None
            self.websocket_thread = None
            return True, "WebSocket stopped successfully"
        else:
            return False, "WebSocket is not running"
    