import socketio
from datetime import datetime
import logging
import requests
import urllib3

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Set up logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Hardcoded configuration
ROOT_URL = "http://ctrade.jainam.in:3001"
BROADCAST_MODE = "Full"
DISABLE_SSL = True

class XTSConnect:
    def __init__(self, api_key, api_secret, source):
        self.api_key = api_key
        self.api_secret = api_secret
        self.source = source
        self.root_url = ROOT_URL

    def marketdata_login(self):
        try:
            url = f"{self.root_url}"
            params = {
                "appKey": self.api_key,
                "secretKey": self.api_secret,
                "source": self.source
            }
            response = requests.post(url, json=params, verify=not DISABLE_SSL)
            data = response.json()
            return data
        except Exception as e:
            logger.error(f"Login failed: {str(e)}")
            return None

    def send_subscription(self, instruments, xtsMessageCode):
        try:
            url = f"{self.root_url}/market/instruments/subscription"
            params = {'instruments': instruments, 'xtsMessageCode': xtsMessageCode}
            response = requests.post(url, json=params, headers={'Authorization': self.token}, verify=not DISABLE_SSL)
            return response.json()
        except Exception as e:
            logger.error(f"Subscription failed: {str(e)}")
            return None

class XTXWebSocket:
    def __init__(self, token, user_id):
        self.token = token
        self.user_id = user_id
        self.sio = socketio.Client(logger=True, engineio_logger=True, ssl_verify=not DISABLE_SSL)
        self.setup_events()

    def setup_events(self):
        @self.sio.event
        def connect():
            logger.info('Connected to XTX Market Data Socket!')
            self.subscribe_instruments()

        @self.sio.event
        def connect_error(data):
            logger.error(f'Connection failed: {data}')

        @self.sio.on('1512-json-full')
        def on_message1512_json_full(data):
            logger.info(f'LTP Full: {data}')

        @self.sio.on('1512-json-partial')
        def on_message1512_json_partial(data):
            now = datetime.now().strftime("%H:%M:%S")
            logger.info(f'{now} LTP Partial: {data}')

        @self.sio.event
        def disconnect():
            logger.info('Disconnected from XTX Market Data Socket!')

    def connect(self):
        url = f"{ROOT_URL}/socket.io/?token={self.token}&userID={self.user_id}&publishFormat=JSON&broadcastMode={BROADCAST_MODE}"
        logger.debug(f"Attempting to connect to: {url}")
        try:
            self.sio.connect(url, transports=['websocket'], wait_timeout=10)
            logger.info("Connected successfully")
        except Exception as e:
            logger.error(f"An unexpected error occurred: {e}")
            raise

    def subscribe_instruments(self):
        instruments = [
            {'exchangeSegment': 1, 'exchangeInstrumentID': 2885},
            {'exchangeSegment': 1, 'exchangeInstrumentID': 26000},
            {'exchangeSegment': 2, 'exchangeInstrumentID': 51601}
        ]
        self.sio.emit('subscribe', {'instruments': instruments, 'xtsMessageCode': 1512})
        logger.info(f'Subscribed to instruments: {instruments}')

    def run(self):
        try:
            self.connect()
            self.sio.wait()
        except Exception as e:
            logger.error(f"An error occurred: {e}")

if __name__ == "__main__":
    # XTS Connect configuration
    API_KEY = "9de916199527c9409f9704"
    API_SECRET = "Anua702#a$"
    SOURCE = "WEBAPI"

    # Initialize XTSConnect and login
    xt = XTSConnect(API_KEY, API_SECRET, SOURCE)
    login_response = xt.marketdata_login()

    if login_response and login_response.get('type') == 'success':
        token = login_response['result']['token']
        user_id = login_response['result']['userID']
        logger.info(f"Login successful. User ID: {user_id}")

        # Initialize and run XTXWebSocket
        xtx_socket = XTXWebSocket(token, user_id)
        xtx_socket.run()
    else:
        logger.error("Login failed. Please check your credentials.")