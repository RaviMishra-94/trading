import sqlite3, os, time, json, pyotp
from typing import Set
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
from SmartApi.smartConnect import SmartConnect
from logzero import logger
from datetime import datetime, timezone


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
        self.login()

    def load_credentials(self):
            """Load credentials from JSON file."""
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
            try:
                file_path = os.path.join(self.websocket_data_dir, self.session_file)
                with open(file_path, 'r') as file:
                    session_data = json.load(file)
            except (FileNotFoundError, json.JSONDecodeError):
                session_data = None
            if session_data:
                login_time = datetime.strptime(session_data['timestamp'], "%Y-%m-%d %H:%M:%S%z")
                current_time = datetime.now(timezone.utc)
                time_diff = current_time - login_time
                if time_diff.total_seconds() < 72000:  # 20 hours in seconds
                    self.auth_token = session_data['jwtToken'].replace("Bearer ", "")
                    self.feed_token = session_data['feedToken']
                    print("Session restored.")
                    return True
            angel = SmartConnect(api_key=self.apiKey)
            totp = pyotp.TOTP(self.qrValue).now()
            data = angel.generateSession(self.client_code, self.password, totp)
            if data['status']:
                self.auth_token = data['data']['jwtToken'].replace("Bearer ", "")
                self.feed_token = data['data']['feedToken']
                self.save_session(data['data'])
                print("Login successful.")
                return True
            else:
                logger.error(f"Failed to login: {data}")
                return False
        except Exception as error:
            logger.error(f"An error occurred during login: {error}")
            return False


class AngelWebSocketClient:
    def __init__(self, api_key, client_code, auth_token, feed_token, on_data_callback):
        self.api_key = api_key
        self.client_code = client_code
        self.auth_token = auth_token
        self.feed_token = feed_token
        self.on_data_callback = on_data_callback
        self.sws = None
        self.wsapp = None
        self.is_running = False

    def setup_websocket(self):
        self.sws = SmartWebSocketV2(self.auth_token, self.api_key, self.client_code, self.feed_token)
        self.sws.on_open = self.on_open
        self.sws.on_data = self.on_data
        self.sws.on_error = self.on_error
        self.sws.on_close = self.on_close
        self.sws.connect()

    def on_open(self, wsapp):
        logger.info("WebSocket connection opened.")

    def on_close(self):
        logger.info("WebSocket connection closed.")

    def on_error(self, wsapp, error):
        logger.error(error)

    def on_data(self, wsapp, message):
        logger.info(f"Ticks: {message}")
        if self.on_data_callback:
            self.on_data_callback(message)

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

    def subscribe(self, symbol, exchange, segment, mode=1):
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False
        token_list = self.get_token_list(symbol, exchange, segment)
        if token_list is None:
            logger.error(f"Failed to get token for {symbol} on {exchange} ({segment})")
            return False
        try:
            correlation_id = f"sub_{time.time()}"
            self.sws.subscribe(correlation_id, mode, token_list)
            logger.info(f"Subscribed to {symbol} on {exchange} ({segment}) with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error subscribing to {symbol}: {str(e)}")
            return False

    def unsubscribe(self, symbol, exchange, segment, mode=1):
        if not self.sws:
            logger.error("WebSocket not initialized")
            return False
        token_list = self.get_token_list(symbol, exchange, segment)
        if token_list is None:
            logger.error(f"Failed to get token for {symbol} on {exchange} ({segment})")
            return False
        try:
            correlation_id = f"unsub_{time.time()}"
            self.sws.unsubscribe(correlation_id, mode, token_list)
            logger.info(f"Unsubscribed from {symbol} on {exchange} ({segment}) with mode {mode}")
            return True
        except Exception as e:
            logger.error(f"Error unsubscribing from {symbol}: {str(e)}")
            return False


    def get_token_list(self, symbol):
        token = get_matching_names_FnO(symbol)
        if token is None:
            logger.info("Token not found for the given symbol and exchange")
            return None
        token_list = [{"tokens": [token]}]
        return token_list


def get_matching_names_FnO(symbol: str) -> Set[str]:
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT Token FROM angelOne_scrip_data WHERE Symbol LIKE ?", (f'{symbol}%',))
            results = set(row[0] for row in cursor.fetchall())
            print(results)
        return results
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
        return set()
    
def run_angel_websocket():
    global angel_client, shutdown_event
    try:
        login_data = WebsocketLoginManager()
        angel_client = AngelWebSocketClient(
            api_key=login_data.apiKey,
            client_code=login_data.client_code,
            auth_token=login_data.auth_token,
            feed_token=login_data.feed_token,
        )
        angel_client.connect()
        logger.info("AngelOne WebSocket connected successfully")
        while not shutdown_event.is_set():
            shutdown_event.wait(1)
    except Exception as e:
        logger.error(f"Error in run_angel_websocket: {str(e)}")
    finally:
        if angel_client:
            angel_client.disconnect()
        logger.info("WebSocket thread shutting down")
    
if __name__ == '__main__':
    token = get_matching_names_FnO('')