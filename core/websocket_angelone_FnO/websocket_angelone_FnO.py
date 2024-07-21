import sqlite3
import os
import time
import json
import pyotp
from typing import List, Dict, Any
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from SmartApi.smartConnect import SmartConnect
from logzero import logger
from datetime import datetime, timezone
import threading

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'scrip_master.db')

class WebsocketLoginManager:
    def __init__(self):
        self.websocket_data_dir = "core"
        self.session_file = "websocket_angelone_FnO/creds/session.json"
        self.credentials_file = "websocket_angelone_FnO/creds/credentials.json"
        self.credentials = self.load_credentials()
        self.apiKey = self.credentials.get("api_key")
        self.client_code = self.credentials.get("client_code")
        self.password = self.credentials.get("password")
        self.qrValue = self.credentials.get("qr_value")
        self.auth_token = None
        self.feed_token = None

    def load_credentials(self):
        file_path = os.path.join(self.websocket_data_dir, self.credentials_file)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Credentials file '{self.credentials_file}' not found.")
        with open(file_path, "r") as file:
            credentials = json.load(file)
        return credentials
    
    def save_session(self, session_data):
        session_data['timestamp'] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S%z")
        file_path = os.path.join(self.websocket_data_dir, self.session_file)
        with open(file_path, 'w') as file:
            json.dump(session_data, file, indent=4)

    def login(self):
        try:
            file_path = os.path.join(self.websocket_data_dir, self.session_file)
            try:
                with open(file_path, 'r') as file:
                    session_data = json.load(file)
                login_time = datetime.strptime(session_data['timestamp'], "%Y-%m-%d %H:%M:%S%z")
                current_time = datetime.now(timezone.utc)
                if (current_time - login_time).total_seconds() < 72000:  # 20 hours
                    self.auth_token = session_data['jwtToken'].replace("Bearer ", "")
                    self.feed_token = session_data['feedToken']
                    logger.info("Session restored.")
                    return True
            except (FileNotFoundError, json.JSONDecodeError):
                pass

            angel = SmartConnect(api_key=self.apiKey)
            totp = pyotp.TOTP(self.qrValue).now()
            data = angel.generateSession(self.client_code, self.password, totp)
            if data['status']:
                self.auth_token = data['data']['jwtToken'].replace("Bearer ", "")
                self.feed_token = data['data']['feedToken']
                self.save_session(data['data'])
                logger.info("Login successful.")
                return True
            else:
                logger.error(f"Failed to login: {data}")
                return False
        except Exception as error:
            logger.error(f"An error occurred during login: {error}")
            return False

class AngelWebSocketClient:
    def __init__(self, api_key, client_code, auth_token, feed_token):
        self.api_key = api_key
        self.client_code = client_code
        self.auth_token = auth_token
        self.feed_token = feed_token
        self.sws = None
        self.is_running = False
        self.input_request_dict = {}
        self.SUBSCRIBE_ACTION = 1
        self.UNSUBSCRIBE_ACTION = 0
        self.DEPTH = 4  # Assuming DEPTH mode is 4 based on the provided code

    def setup_websocket(self):
        self.sws = SmartWebSocketV2(self.auth_token, self.api_key, self.client_code, self.feed_token)
        self.sws.on_open = self.on_open
        self.sws.on_data = self.on_data
        self.sws.on_error = self.on_error
        self.sws.on_close = self.on_close

    def on_open(self, wsapp):
        logger.info("WebSocket connection opened.")

    def on_close(self):
        logger.info("WebSocket connection closed.")

    def on_error(self, wsapp, error):
        logger.error(f"WebSocket error: {error}")

    def on_data(self, wsapp, message):
        logger.info(f"Received data: {message}")

    def connect(self):
        if not self.sws:
            self.setup_websocket()
        self.is_running = True
        self.sws.connect()

    def disconnect(self):
        self.is_running = False
        if self.sws:
            self.sws.close_connection()
        logger.info("AngelWebSocketClient disconnected")

    def subscribe(self, symbol: str, exchange: str, segment: str, mode: int = 1) -> bool:
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False

        try:
            correlation_id = f"sub_{time.time()}"
            exchange_type = self._get_exchange_type(exchange)
            token = self._get_token_list(symbol)
            
            if not token:
                logger.error(f"Failed to get token for {symbol}")
                return False

            token_list = [{"exchangeType": exchange_type, "tokens": token}]
            print(token_list)

            self.sws.subscribe(correlation_id, mode, token_list)
            
            logger.info(f"Successfully subscribed to {symbol} on {exchange} ({segment}) with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error subscribing to {symbol}: {str(e)}")
            return False

    def unsubscribe(self, symbol: str, exchange: str, segment: str, mode: int = 1) -> bool:
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False

        try:
            correlation_id = f"unsub_{time.time()}"
            exchange_type = self._get_exchange_type(exchange)
            token = self._get_token_list(symbol, exchange, segment)
            
            if not token:
                logger.error(f"Failed to get token for {symbol}")
                return False

            token_list = [{"exchangeType": exchange_type, "tokens": [token]}]

            self.sws.unsubscribe(correlation_id, mode, token_list)
            
            logger.info(f"Successfully unsubscribed from {symbol} on {exchange} ({segment}) with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error unsubscribing from {symbol}: {str(e)}")
            return False
        
    def _get_exchange_type(self, exchange: str) -> int:
        exchange_types = {
            "NSE": 1,
            "NFO": 2,
            "BSE": 3,
            "BFO": 4,
            "MCX": 5,
            "NCX": 7,
            "CDS": 13
        }
        return exchange_types.get(exchange.upper(), 1) 
        
    def _get_token_list(self, symbol: str) -> List[Dict[str, List[str]]]:
        tokens = get_matching_names_FnO(symbol)
        print(tokens)
        if not tokens:
            logger.error(f"No tokens found for symbol: {symbol}")
            return []
        return tokens

def get_matching_names_FnO(symbol: str) -> List[str]:
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT Token FROM angelOne_scrip_data WHERE Symbol LIKE ?", (f'{symbol}%',))
            results = [row[0] for row in cursor.fetchall()]
        logger.info(f"Found tokens for {symbol}: {results}")
        return results
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        return []
    
def get_symbol_from_token(token, exchange_type):
    exchange_map = {1: "NSE", 2: "BSE", 4: "NFO", 6: "CDS", 7: "MCX", 13: "NCDEX"}
    exchange = exchange_map.get(exchange_type, "Unknown")
    
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT Symbol FROM angelOne_scrip_data WHERE Token = ? AND Segment = ?", (token, exchange))
        row = cursor.fetchone()
        if row:
            symbol = row[0]
            if symbol.endswith('-EQ'):
                symbol = symbol[:-3]  # Remove '-EQ' suffix
            return symbol
        else:
            return "Unknown"
    except Exception as e:
        logger.error(f"Error fetching symbol from database: {str(e)}")
        return "Unknown"
    finally:
        conn.close()

def transform_market_data(data):
    exchange_map = {1: "NSE", 2: "BSE", 4: "NFO", 6: "CDS", 7: "MCX", 13: "NCDEX"}
    exchange = exchange_map.get(data['exchange_type'], "Unknown")
    
    symbol = get_symbol_from_token(data['token'], data['exchange_type'])

    transformed_data = {
        "subscription_mode": data['subscription_mode'],
        "exchange": exchange,
        "stockSymbol": symbol,
        "sequence_number": data['sequence_number'],
        "exchange_timestamp": data['exchange_timestamp'],
        "last_traded_price": data['last_traded_price'] / 100,
        "subscription_mode_val": data['subscription_mode_val']
    }
    
    return transformed_data

def on_market_data(message):
    try:
        transformed_message = transform_market_data(message)
        socketio.emit('market_data', transformed_message, namespace='/')
        logger.info(f"Emitted transformed market data: {transformed_message}")
    except Exception as e:
        logger.error(f"Error transforming market data: {str(e)}")

class WebSocketManager:
    def __init__(self):
        self.login_manager = WebsocketLoginManager()
        self.angel_client = None
        self.shutdown_event = threading.Event()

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

        try:
            while not self.shutdown_event.is_set():
                self.shutdown_event.wait(1)
        except KeyboardInterrupt:
            logger.info("Received interrupt. Shutting down...")
        finally:
            self.stop()

    def stop(self):
        self.shutdown_event.set()
        if self.angel_client:
            self.angel_client.disconnect()
        logger.info("WebSocket manager stopped")

if __name__ == '__main__':
    manager = WebSocketManager()
    try:
        manager.start()
    except Exception as e:
        logger.error(f"An error occurred: {e}")
    finally:
        manager.stop()