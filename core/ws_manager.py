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
        self.subscribed_symbols = set()
        self.latest_prices = {}

    def start(self):
        if not self.is_running:
            self.is_running = True
            self.ws_thread = threading.Thread(target=self._run_websocket)
            self.ws_thread.start()

    def _run_websocket(self):
        self.ws_client = AngelWebSocketClient(self.login_manager)
        self.ws_client.connect()
        while self.is_running:
            time.sleep(1)
            if self.ws_client:
                self.latest_prices = self.ws_client.latest_prices

    def stop(self):
        self.is_running = False
        if self.ws_client:
            self.ws_client.disconnect()
        if self.ws_thread:
            self.ws_thread.join()

    def subscribe(self, symbols, exchange, segment, mode=1):
        if not self.ws_client:
            logger.error("WebSocket client not initialized")
            return False

        new_symbols = set(symbols) - self.subscribed_symbols
        if new_symbols:
            success = self.ws_client.subscribe(list(new_symbols), exchange, segment, mode)
            if success:
                self.subscribed_symbols.update(new_symbols)
            return success
        return True

    def get_latest_price(self, symbol):
        return self.latest_prices.get(symbol)

    def get_latest_prices(self):
        return self.latest_prices

websocket_manager = WebSocketManager()