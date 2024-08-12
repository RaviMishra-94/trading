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
        self.price_cache = {}
        self.cache_lock = threading.Lock()
        self.subscribed_instruments = set()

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
        missing_instruments = [i for i in instruments if i not in self.subscribed_instruments]
        if missing_instruments:
            success = self.ws_client.subscribe(missing_instruments, exchange, "OPTIONS", 1)
            if success:
                self.subscribed_instruments.update(missing_instruments)
            else:
                logger.error(f"Failed to subscribe to {missing_instruments}")
                return None

            sleep = len(missing_instruments) * 0.08
            print(f'time taken to subscribe: {sleep}')
            time.sleep(sleep)

        return self.ws_client.latest_prices

    # def update_price_cache(self, instruments, exchange):
    #     prices = self._get_ltp(instruments, exchange)
    #     if prices is not None:
    #         with self.cache_lock:
    #             self.price_cache.update(prices)
    #     else:
    #         logger.warning("Failed to update price cache due to subscription failure")
    #
    # def get_cached_price(self, instrument):
    #     with self.cache_lock:
    #         return self.price_cache.get(instrument)
    #
    # def get_cached_prices(self, instruments):
    #     with self.cache_lock:
    #         return {instrument: self.price_cache.get(instrument) for instrument in instruments}

websocket_manager = WebSocketManager()
