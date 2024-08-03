# websocket_angelone_FnO.py

import sqlite3
import os
import time
import json
import pyotp
from typing import List, Dict
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from SmartApi.smartConnect import SmartConnect
from logzero import logger
from datetime import datetime, timezone
from queue import Queue
from collections import deque

data_queue = Queue()

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'scrip_master.db')



class RateMeasurer:
    def __init__(self, window_size=100):
        self.window_size = window_size
        self.timestamps = deque(maxlen=window_size)

    def add_timestamp(self):
        self.timestamps.append(time.time())

    def get_rate(self):
        if len(self.timestamps) < 2:
            return 0
        elapsed_time = self.timestamps[-1] - self.timestamps[0]
        if elapsed_time == 0:
            return 0
        return (len(self.timestamps) - 1) / elapsed_time

rate_measurer = RateMeasurer()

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
        self.login()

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
    def __init__(self, login_manager: WebsocketLoginManager):
        self.login_manager = login_manager
        self.login_manager.login()
        self.api_key = login_manager.apiKey
        self.client_code = login_manager.client_code
        self.auth_token = login_manager.auth_token
        self.feed_token = login_manager.feed_token
        self.sws = None
        self.is_running = False
        self.latest_prices = {}
        self.setup_websocket()
      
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
        try:
            data = json.loads(message) if isinstance(message, str) else message
            transformed_data = transform_market_data(data)
            # logger.info(f"Received data: {transformed_data}")
            # Put the transformed data into the shared queue
            # data_queue.put(transformed_data)
            self.latest_prices[transformed_data['stockSymbol']] = transformed_data['last_traded_price']
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")

    def get_latest_price(self, instrument):
        return self.latest_prices.get(instrument, None)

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

    def subscribe(self, symbols: str, exchange: str, segment: str, mode: int = 1) -> bool:
        if not self.sws or not self.is_running:
            logger.info("WebSocket not connected. Connecting now...")
            self.connect()
            time.sleep(2)  

        try:
            correlation_id = f"sub_{time.time()}"
            exchange_type = self._get_exchange_type(exchange)
            token = self._get_token_list(symbols)
            
            if not token:
                logger.error(f"Failed to get token for {symbols}")
                return False

            token_list = [{"exchangeType": exchange_type, "tokens": token}]
            # logger.debug(f"Subscription token list: {token_list}")

            self.sws.subscribe(correlation_id, mode, token_list)
            
            # logger.info(f"Successfully subscribed to {symbols} on {exchange} ({segment}) with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error subscribing to {symbols}: {str(e)}")
            return False

    def unsubscribe(self, symbol: str, exchange: str, segment: str, mode: int = 1) -> bool:
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False

        try:
            correlation_id = f"unsub_{time.time()}"
            exchange_type = self._get_exchange_type(exchange)
            token = self._get_token_list(symbol)
            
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
        
    def _get_token_list(self, symbols: str) -> List[Dict[str, List[str]]]:
        tokens = get_token_from_symbol_FnO(symbols)
        if not tokens:
            logger.error(f"No tokens found for symbol: {symbols}")
            return []
        return tokens

def get_token_from_symbol_FnO(symbols: List[str]) -> List[str]:
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            tokens = []
            for symbol in symbols:
                cursor.execute("SELECT DISTINCT Token FROM angelOne_scrip_data WHERE Symbol LIKE ?", (f'{symbol}%',))
                tokens.extend([row[0] for row in cursor.fetchall()])
        print(len(tokens))
        return tokens
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        return []

    
def get_symbol_from_token_fno(tokens: str) -> str:
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Token = ?", (tokens,))
            result = cursor.fetchone()
        if result:
            symbol = result[0]
            return symbol
        else:
            logger.info(f"No symbol found for token {tokens}")
            return ""
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        return ""

def transform_market_data(data):
    exchange_map = {
        "NSE": 1,
        "NFO": 2,
        "BSE": 3,
        "BFO": 4,
        "MCX": 5,
        "NCX": 7,
        "CDS": 13
    }
    exchange = exchange_map.get(data['exchange_type'], "Unknown")
    
    symbol = get_symbol_from_token_fno(data['token'])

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
