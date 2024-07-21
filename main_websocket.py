import logging
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebSocketManager, AngelWebSocketClient

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class CustomWebSocketManager(WebSocketManager):
    def start(self):
        if not self.login_manager.login():
            logger.error("Failed to login. Exiting.")
            return

        self.angel_client = AngelWebSocketClient(
            api_key=self.login_manager.apiKey,
            client_code=self.login_manager.client_code,
            auth_token=self.login_manager.auth_token,
            feed_token=self.login_manager.feed_token,
        )
        self.angel_client.connect()
        logger.info("AngelOne WebSocket connected successfully")

        # Subscribe to BANKNIFTY24JUL2450800CE
        symbol = "BANKNIFTY24JUL2450800CE"
        exchange = "NFO"
        segment = "OPTIONS"
        success = self.angel_client.subscribe(symbol, exchange, segment)
        
        if success:
            logger.info(f"Successfully subscribed to {symbol}")
        else:
            logger.error(f"Failed to subscribe to {symbol}")

        try:
            while not self.shutdown_event.is_set():
                self.shutdown_event.wait(1)
        except KeyboardInterrupt:
            logger.info("Received interrupt. Shutting down...")
        finally:
            self.stop()

if __name__ == '__main__':
    manager = CustomWebSocketManager()
    try:
        manager.start()
    except Exception as e:
        logger.error(f"An error occurred: {e}")
    finally:
        manager.stop()