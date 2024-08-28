# websocket_angelone_FnO.py
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from core.market_data.market_data import GetMarketData
from SmartApi.smartConnect import SmartConnect
from core.comms.telegram.telegram import AlertBot
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from logzero import logger
from typing import List
import threading
import sqlite3
import pyotp
import time
import json
import os

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, '..', 'scrip_master.db')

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
                if (current_time - login_time).total_seconds() < 18000:  # 20 hours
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
        self.telegram = AlertBot()
        self.sws = None
        self.is_running = False
        self.latest_prices = {}
        self.subscribed_instruments = set()
        self.market_data = GetMarketData()
        self.last_telegram_message_time = 0
        self.last_reset_date = None
        self.is_connected = False
        self.connection_event = threading.Event()
        self.setup_websocket()

    def setup_websocket(self):
        self.sws = SmartWebSocketV2(auth_token=self.auth_token,
                                    api_key=self.api_key,
                                    client_code=self.client_code,
                                    feed_token=self.feed_token)
        self.sws.on_open = self.on_open
        self.sws.on_data = self.on_data
        self.sws.on_error = self.on_error
        self.sws.on_close = self.on_close

    def on_open(self, wsapp):
        logger.info("WebSocket connection opened.")
        self.is_connected = True
        self.connection_event.set()

    def on_close(self):
        logger.info("WebSocket connection closed.")
        self.is_connected = False
        self.connection_event.clear()

    def on_error(self, wsapp, error):
        self.latest_prices.clear()
        self.subscribed_instruments.clear()
        self.is_connected = False
        self.connection_event.clear()
        logger.error(f"WebSocket error: {error}")
        self.telegram_msg(str(error))
        try:
            logger.info(f"starting to restart websocket on_error:{error}")
            self.connect_again('on_error')
            time.sleep(2)
            logger.info(f"finished to restart websocket on_error:{error}")
        except Exception as e:
            print(f"could not connect_again{e}")

    def connect(self):
        if not self.sws:
            self.setup_websocket()
        self.is_running = True
        self.sws.connect()
        time.sleep(1)

    def wait_for_connection(self, timeout=None):
        return self.connection_event.wait(timeout=timeout)

    def disconnect(self):
        self.is_running = False
        if self.sws:
            self.sws.close_connection()
        logger.info("AngelWebSocketClient disconnected")
        self.latest_prices.clear()
        self.subscribed_instruments.clear()
        try:
            logger.info("starting to restart websocket due to disconnect")
            self.connect_again('disconnect')
            time.sleep(2)
            logger.info("finished to restart websocket due to disconnect")
        except Exception as e:
            print(f"could not connect_again{e}")

    def on_data(self, wsapp, message):
        # print(message)
        # message = None
        try:
            if message is None or message == "":
                self.latest_prices.clear()
                self.subscribed_instruments.clear()
                try:
                    logger.info("starting to restart websocket in on_data due to message = None")
                    self.connect_again('on_data')
                    time.sleep(2)
                    logger.info("finished to restart websocket in on_data due to message = None")
                except Exception as e:
                    print(f"could not connect_again{e}")

            data = json.loads(message) if isinstance(message, str) else message
            transformed_data = transform_market_data(data)
            self.latest_prices[transformed_data['stockSymbol']] = transformed_data['last_traded_price']
            # logger.debug(f"Raw message received: {message}")
            logger.debug(f"Transformed data: {transformed_data}")
        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")

    def connect_again(self, called_by):
        logger.info(f"Attempting to re-login and reconnect...called by:{called_by}")
        self.login_manager.login()
        self.api_key = self.login_manager.apiKey
        self.client_code = self.login_manager.client_code
        self.auth_token = self.login_manager.auth_token
        self.feed_token = self.login_manager.feed_token
        self.sws = None
        self.is_running = False
        self.latest_prices.clear()
        self.subscribed_instruments.clear()
        self.setup_websocket()
        self.connect()
        logger.info(f"Finished re-login and reconnect. called_by:{called_by}")
        time.sleep(2)

    def get_latest_price(self):
        return self.latest_prices

    def get_ltp_ws(self, symbol):
        result = self.latest_prices.get(symbol, 0)
        # print(f" get_ltp_ws = {symbol} : {result}")
        return result

    def market_data_fetcher(self, symbols, exchange):
        dict_prices = self.market_data.live_data_full_symbol_dict(symbols, exchange)
        self.latest_prices = dict_prices

    def check_and_reset_subscriptions(self):
        ist = ZoneInfo("Asia/Kolkata")
        now = datetime.now(ist)
        reset_time = now.replace(hour=9, minute=16, second=0, microsecond=0)

        if self.last_reset_date is None or now.date() > self.last_reset_date:
            if now.time() >= reset_time.time():
                self.subscribed_instruments.clear()
                self.last_reset_date = now.date()
                logger.info(f"Cleared subscribed_instruments at {now}")

    def subscribe(self, symbols: list, exchange: str, mode: int = 1) -> bool:
        """
        :param symbols: in format of angelone scripmaster
        :param exchange: string, NFO or BFO
        :param mode: integer
                It denotes the subscription type
                possible values -> 1, 2 and 3
                1 -> LTP
                2 -> Quote
                3 -> Snap Quote
        :return: boolean
        """
        if not self.sws or not self.is_running:
            logger.info("WebSocket not connected. Connecting now...")
            self.connect()
            time.sleep(2)
        self.check_and_reset_subscriptions()
        missing_instruments = [i for i in symbols if i not in self.subscribed_instruments]
        if missing_instruments:
            try:
                correlation_id = f"sub_{time.time()}"
                exchange_type = _get_exchange_type(exchange)
                token = _get_token_list(symbols)
                if not token:
                    logger.error(f"Failed to get token for {symbols}")
                    return False
                token_list = [{"exchangeType": exchange_type, "tokens": token}]
                self.sws.subscribe(correlation_id, mode, token_list)
                logger.info(f"Successfully subscribed to {symbols} on {exchange} with mode {mode}")
                self.subscribed_instruments.update(symbols)
                return True
            except Exception as e:
                logger.error(f"Error subscribing to {symbols}: {str(e)}")
                self.latest_prices.clear()
                self.subscribed_instruments.clear()
                self.telegram_msg(str(e))
                self.market_data_fetcher(symbols, exchange)
                self.is_connected = False
                self.connection_event.clear()
                try:
                    logger.info(f"starting to restart websocket in subscribe:{str(e)}")
                    self.connect_again('subsribe')
                    time.sleep(2)
                except Exception as e:
                    print(f"could not connect_again{e}")
                return False
        else:
            # logger.info(f"Already subscribed to {symbols}")
            return True

    def telegram_msg(self, message):
        current_time = time.time()
        if current_time - self.last_telegram_message_time >= 60:
            try:
                self.telegram.send_message(message)
                self.last_telegram_message_time = current_time
                logger.info(f"telegram message sent: {message}")
            except Exception as error:
                logger.error(f"Error in sending telegram message: {error}")
        else:
            logger.info(f"Telegram message rate-limited. Skipping this message.{message}")

    def unsubscribe(self, symbols: list, exchange: str, mode: int = 1) -> bool:
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False
        try:
            correlation_id = f"unsub_{time.time()}"
            exchange_type = _get_exchange_type(exchange)
            token = _get_token_list(symbols)
            if not token:
                logger.error(f"Failed to get token for {symbols}")
                return False
            token_list = [{"exchangeType": exchange_type, "tokens": token}]
            self.sws.unsubscribe(correlation_id, mode, token_list)
            logger.info(f"Successfully unsubscribed from {symbols} on {exchange} with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error unsubscribing from {symbols}: {str(e)}")
            return False

def _get_exchange_type(exchange: str) -> int:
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

def _get_token_list(symbols: list) -> List[str]:
    tokens = get_token_from_symbol_fno(symbols)
    if not tokens:
        logger.error(f"No tokens found for symbol: {symbols}")
        return []
    return tokens

def get_token_from_symbol_fno(symbols: List[str]) -> List[str]:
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

def get_exchange_from_symbol(instrument):
    if instrument.startswith("SENSEX"):
        return "BFO"
    else:
        return "NFO"
