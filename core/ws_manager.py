import threading
import time
from logzero import logger
from .websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient

class WebSocketManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(WebSocketManager, cls).__new__(cls)
                cls._instance.initialize()
            return cls._instance

    def initialize(self):
        self.login_manager = WebsocketLoginManager()
        self.ws_client = None
        self.ws_thread = None
        self.is_running = False

    def start(self):
        if not self.is_running:
            self.is_running = True
            self.ws_thread = threading.Thread(target=self._run_websocket)
            self.ws_thread.start()

    def _run_websocket(self):
        self.ws_client = AngelWebSocketClient(self.login_manager)
        self.ws_client.connect()

    def stop(self):
        self.is_running = False
        if self.ws_client:
            self.ws_client.disconnect()
        if self.ws_thread:
            self.ws_thread.join()
    
    def _get_ltp(self, instruments, exchange):
        success = self.ws_client.subscribe(instruments, exchange, "OPTIONS", 1)
        if not success:
            logger.error(f"Failed to subscribe to {instruments}")
            return None
        sleep = len(instruments) * 0.08
        time.sleep(sleep)

        return self.ws_client.latest_prices

websocket_manager = WebSocketManager()