# controller2.py
from .market_data.market_data import GetMarketData
from core.comms.telegram.telegram import AlertBot
from datetime import datetime, timedelta
from .common.db_manager import DbManager
from .xts.xts import XTS, Order
from logzero import logger
import requests
import sqlite3
import json
import time
import re
import os
import pytz
import random

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'scrip_master.db')


class Controller2:
    def __init__(self, strategy_manager, strategy_id):
        self.market_data = GetMarketData()
        self.telegram = AlertBot()
        self.strategy_manager = strategy_manager
        self.strategy_id = strategy_id
        self.root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        self.credentials_dir = os.path.join(self.root_dir, 'credentials')
        self.session_file = os.path.join(self.credentials_dir, 'session.json')
        self.credentials_file = os.path.join(self.credentials_dir, 'creds.json')
        self.credentials = self.load_credentials()
        self.apiKey = self.credentials.get("apiKey")
        self.secretKey = self.credentials.get("secretKey")
        self.token = None
        self.jainam_instance = None
        self.times_stamp = None
        self.order_data = {}
        self.order_type = {}
        self.leg_data = {}
        self.leg_status = 'closed'
        self.entryPrice = None
        self.exitPrice = None
        self.entry_price = {} # for pnl
        self.exit_price = {} # for pnl
        self.user_email = None
        self.stop_cycle_flag = False
        self.exchange = None
        self.unrealized_pnl = 0
        self.subscribed_instruments_for_unsubscription = set()
        self.load_session()
        self.login()
        self.websocket_url = "http://localhost:5001"

    def load_credentials(self):
        try:
            with open(self.credentials_file) as file:
                return json.load(file)
        except FileNotFoundError:
            print(f"Credentials file not found at {self.credentials_file}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the credentials file at {self.credentials_file}")
        return {}

    def load_session(self):
        try:
            with open(self.session_file) as file:
                data = json.load(file)
                self.token = data.get('token')
                self.times_stamp = datetime.fromisoformat(data.get('timestamp'))
                print(f"Loaded session token: {self.token} at {self.times_stamp}")
        except FileNotFoundError:
            print(f"Session file not found at {self.session_file}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the session file at {self.session_file}")
        except KeyError as e:
            print(f"Missing key in the session file: {e}")

    def login(self):
        """
        login to the Jainam API if the token is not present or expired
        """
        if self.token and self.times_stamp:
            elapsed_time = datetime.now() - self.times_stamp
            if elapsed_time < timedelta(hours=8):
                print(f"Using existing session token: {self.token}")
                self.jainam_instance = XTS(api_key=self.apiKey, secret_key=self.secretKey, access_token=self.token)
                return self.token
            else:
                print("Existing session token expired, logging in again.")
        try:
            temp_jainam_instance = XTS(api_key=self.apiKey, secret_key=self.secretKey)
            result = temp_jainam_instance.login()
            if result['type'] == 'success':
                self.token = result['result']['token']
                self.jainam_instance = XTS(api_key=self.apiKey, secret_key=self.secretKey, access_token=self.token)
                self.save_session()
                print(f"New token obtained: {self.token}")
                return self.token
            else:
                print("Login failed:", result['description'])
                return None
        except Exception as error:
            print("An error occurred during login:", error)
            return None

    def save_session(self):
        """
        Saves session token in folder credentials
        """
        try:
            os.makedirs(os.path.dirname(self.session_file), exist_ok=True)
            with open(self.session_file, 'w') as file:
                data = {
                    'token': self.token,
                    'timestamp': datetime.now().isoformat()
                }
                json.dump(data, file, indent=4)
                print(f"Session saved with token: {self.token}")
        except PermissionError:
            print(f"Permission denied: Unable to write to {self.session_file}")
        except Exception as error:
            print(f"An error occurred while saving the session: {error}")

    def get_ltp(self, instrument):
        """
        Fetches the LTP directly from the WebSocket server with a fallback to market data
        """
        ltp_data = self.get_ltp_websocket(instrument)
        if ltp_data is None:
            logger.warning(f"No data received from WebSocket for {instrument}. Falling back to backup method.")
            return self.get_ltp_backup(instrument)
        ltp = ltp_data.get(instrument)
        if ltp is None or ltp == 0:
            logger.warning(f"No data received from WebSocket for {instrument}. Falling back to backup method.")
            return self.get_ltp_backup(instrument)
        return ltp

    def get_ltp_websocket(self, instrument):
        """
        Fetches LTP from the WebSocket server
        :param instrument: Instrument symbol
        :return: Dictionary with LTP data or None if there's an error
        """
        self.subscribed_instruments_for_unsubscription.add(instrument)
        params = {
            "symbol": instrument,
            "exchange": self.exchange_to_sub_unsub()
        }
        try:
            response = requests.post(f"{self.websocket_url}/get-ltp", json=params)
            response.raise_for_status()
            result = response.json()
            if "error" in result:
                logger.error(f"Error fetching LTP: {result['error']}")
                return None
            return result
        except requests.RequestException as e:
            logger.error(f"Error connecting to WebSocket server: {e}")
            return None

    def get_ltp_backup(self, instrument):
        market_ltp = self.ltp_from_market_data([instrument])
        symbol_ltp = market_ltp.get(instrument)
        return symbol_ltp

    def ltp_from_market_data(self, instruments):
        """
        :param instruments, exchange_to_sub_unsub = NFO or BFO
        :return: results: dictionary {instrument:ltp,....}
        """
        max_retries = 3
        retry_count = 0

        while retry_count < max_retries:
            try:
                results = self.market_data.live_data_full_symbol_dict(instruments, self.exchange_to_sub_unsub())
                if isinstance(results, dict) and "error" not in results:
                    print("Used market data for opposite type instrument")
                    return results
                else:
                    raise Exception(f"Error in results: {results}")
            except Exception as e:
                retry_count += 1
                if retry_count < max_retries:
                    wait_time = random.uniform(1, 3)
                    print(f"Attempt {retry_count} failed. Retrying in {wait_time:.2f} seconds...")
                    time.sleep(wait_time)
                else:
                    print(f"All {max_retries} attempts failed. Last error: {str(e)}")
                    return {"error": str(e)}

    def exchange_to_sub_unsub(self):
        if self.exchange == 'NSE':
            return 'NFO'
        else:
            return 'BFO'

    def unsubscribe(self):
        """
        Should be called at the end of execution of strategy
        """
        for instrument in self.subscribed_instruments_for_unsubscription:
            data = {
                "symbol": instrument,
                "exchange": self.exchange_to_sub_unsub()
            }
            try:
                response = requests.post(f"{self.websocket_url}/unsubscribe", json=data)
                response.raise_for_status()
                logger.info(f"Unsubscribed from {instrument}")
            except requests.RequestException as e:
                logger.error(f"Error unsubscribing from {instrument}: {e}")

    def get_order_from_frontend(self, frontend_order, user_email):
        """
        gets the order data from the frontend and stores it in attributes: order_data, order_type, leg1_data, leg2_data
        """
        # Common data for both legs
        entry_time = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        exit_time = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")

        # Leg 1
        instrument= frontend_order['leg']['instrument']
        order_type = frontend_order['leg']['orderType']
        product_type = frontend_order['leg']['orderType2']
        transaction_type = frontend_order['leg']['transactionType']
        instrument_lot_size = get_lot_size(instrument)
        lots = int(frontend_order['leg']['lots'])
        quantity = lots * instrument_lot_size

        max_loss = {
            'type': frontend_order['maxLoss']['type'],
            'value': float(frontend_order['maxLoss']['value'])
        }
        target = {
            'type': frontend_order['target']['type'],
            'value': float(frontend_order['target']['value'])
        }

        self.exchange = exchange_of_instrument(instrument)
        self.order_data = {
            'entryTime': entry_time,
            'maxLoss': max_loss,
            'target': target,
            'exitTime': exit_time,
            'lots': lots,
        }
        self.leg_data = {
            'instrument': instrument,
            'orderType': order_type,
            'productType': product_type,
            'quantity': quantity,
            'transactionType': transaction_type
        }
        self.user_email = user_email
        success, message = DbManager.save_frontend_order_controller2(
            self.strategy_id,
            self.leg_data,
            self.user_email
        )
        if not success:
            print(f"Failed to save order data: {message}")

    def get_status(self):  # for frontend
        """
        being called by emit_strategy_status() in app per second to emit data to frontend via socket.io
        """
        return {
            'leg_status': self.leg_status,
            'leg_data': {
                'instrument': self.leg_data.get('instrument'),
                'orderType': self.leg_data.get('orderType'),
                'productType': self.leg_data.get('productType'),
                'transactionType': self.leg_data.get('transactionType'),
                'quantity': self.leg_data.get('quantity')
            },
            'order_data': {
                'entryTime': self.order_data['entryTime'].isoformat() if isinstance(self.order_data['entryTime'], datetime) else self.order_data['entryTime'],
                'maxLoss': self.order_data['maxLoss'],
                'target': self.order_data['target'],
                'exitTime': self.order_data['exitTime'].isoformat() if isinstance(self.order_data['exitTime'], datetime) else self.order_data['exitTime'],
                'lots': self.order_data['lots'],
            },
            'total_pnl': self.unrealized_pnl,
            'email': self.user_email,
            'entryPrice': self.entryPrice,
            'exitPrice': next(iter(self.exit_price.get(self.leg_data.get('instrument'), {}).keys()), None)
        }

    def telegram_message(self, message):
        try:
            self.telegram.send_message(message)
            logger.info(f"telegram message sent: {message}")
        except Exception as error:
            logger.error(f"Error in sending telegram message: {error}")

    def start(self, data):
        try:
            if any(credential is None for credential in [self.token, self.apiKey, self.secretKey]):
                print("Check login credentials.")
                return "Check login credentials."
            print("Preparing to start strategy")
            self.get_order_from_frontend(data, user_email=data.get('useremail', 'test@gmail.com'))
            if not self.leg_data:
                print("Leg data is missing. Make sure to call get_order_from_frontend before starting the strategy.")
                return "Leg data is missing. "

            entry_time = self.order_data['entryTime']
            while datetime.now() < entry_time:
                time_left = entry_time - datetime.now()
                print(f"Waiting to start. Time left: {time_left}")
                time.sleep(1)

            status = self.open_leg()
            print(f"leg status>> {status}")

            if status:
                print("leg opened successfully.")
                self.cycling()
            else:
                print("Leg could not be opened.")
                return "Leg could not be opened."
        except Exception as e:
            print(f"Error in execution of order: {e}")
            self.cleanup()

    def cleanup(self):
        self.unsubscribe()
        self.strategy_manager.remove_strategy(self.strategy_id)
        logger.info("Strategy cleanup completed")

    @staticmethod
    def is_trading_time():
        ist = pytz.timezone('Asia/Kolkata')
        now = datetime.now(ist)
        # Check if it's a weekday (Monday = 0, Sunday = 6)
        if now.weekday() >= 5:
            return False
        trading_start = now.replace(hour=9, minute=15, second=0, microsecond=0)
        trading_end = now.replace(hour=15, minute=30, second=0, microsecond=0)
        return trading_start <= now <= trading_end

    def cycling(self):
        try:
            while True:
                if not self.is_trading_time():
                    print("Outside trading hours. Pausing...")
                    time.sleep(60)
                    continue
                if self.check_exit_conditions():
                    break
                self.update_pnl()
                time.sleep(1)
        except Exception as e:
            print(f"Error during cycling: {e}")
        finally:
            if self.leg_status == 'open':
                self.close_open_positions()
            self.cleanup()
            return False

    def check_exit_conditions(self):
        if self.stop_cycle_flag:
            print("Cycle stop detected. Exiting cycle.")
            return True
        if datetime.now() >= self.order_data['exitTime']:
            print("Exit time reached. Closing all positions and exiting cycle.")
            return True
        if self.check_target_or_stoploss():
            print("Target or stoploss reached. Exiting cycle.")
            return True
        return False

    def stop_cycle(self):
        """
        This method sets the stop_cycle_flag to True, which will stop the cycle when called externally.
        """
        self.stop_cycle_flag = True
        print("Cycle stop requested.")
        return True

    def open_leg(self):
        if not self.leg_data:
            print(f"Error: Missing leg data.")
            return "Error: Missing leg data."
        leg_order_id, leg_entry_price, status = self.place_order(**self.leg_data)
        if status:
            self.entryPrice = leg_entry_price
            setattr(self, 'leg_status', 'open')
            self.entry_price.setdefault(self.leg_data.get('instrument'), {})[leg_entry_price] = self.leg_data.get('quantity')
            try:
                success, message = DbManager.save_leg_controller2(self.strategy_id,
                                                                  self.user_email,
                                                                  self.leg_data,
                                                                  self.leg_data.get('transactionType'),
                                                                  leg_entry_price,
                                                                  leg_order_id)
                if not success:
                    print(f"Failed to save opening data of leg {self.leg_data.get('instrument')}: {message}")
            except Exception as e:
                print(f"Failed to save opening data of leg{self.leg_data.get('instrument')}: {e}")
            return True
        return False

    def close_open_positions(self):
        if self.leg_status == 'open':
            opposite_transaction = 'SELL' if self.leg_data['transactionType'] == 'BUY' else 'BUY'
            close_order = self.leg_data.copy()
            close_order['transactionType'] = opposite_transaction
            order_id, exit_price, status = self.place_order(**close_order)
            if status:
                self.exitPrice = exit_price
                self.leg_status = 'closed'
                self.exit_price.setdefault(self.leg_data.get('instrument'), {})[exit_price] = close_order.get(
                    'quantity')
                try:
                    success, message = DbManager.save_leg_controller2(self.strategy_id,
                                                                      self.user_email,
                                                                      close_order,
                                                                      opposite_transaction,
                                                                      exit_price,
                                                                      order_id
                                                                    )
                    if not success:
                        print(f"Failed to save closing data of leg {close_order.get('instrument')}: {message}")
                except Exception as e:
                    print(f"Failed to save closing data of leg {close_order.get('instrument')}: {e}")
            else:
                print(f"Failed to close position for {close_order.get('instrument')}")

    def place_order(self, transactionType, instrument, orderType, productType, quantity):
        converted_instrument = convert_instrument_format(instrument)
        if converted_instrument is None:
            print(f"Failed to convert instrument format for {instrument}. Aborting order placement.")
            return None, None
        current_datetime = datetime.now().strftime("%Y%m%d%H%M%S%f")
        unique_order_id = (instrument + current_datetime)[-18:]
        order_data = {
            "transactionType": transactionType,
            "tradingSymbol": converted_instrument,
            "exchange": self.exchange,
            "segment": "FO",
            "orderType": orderType,
            "productType": "NRML" if productType == "NORMAL" else productType,
            "price": 0,
            "quantity": int(quantity),
            "discQuantity": 0,
            "duration": "IOC",  # IOC, DAY
            "stopLossPrice": 0,
            "uniqueOrderId": unique_order_id
        }
        order = Order(**order_data)
        max_retries = 2
        for attempt in range(max_retries):
            try:
                result = self.jainam_instance.placeOrder(order=order, clientID="*****").to_dict()
                print(result)
                if result.get('status') == 0:
                    order_id = result.get('orderId')
                    time.sleep(0.1)
                    status, entry_price = self.get_entry_price(order_id)
                    print(f"Order placed for leg with ID: {order_id} and entry price: {entry_price}")
                    return order_id, entry_price, status
                elif result.get('status') == 1 and result.get('message') in ["Token/Authorization not found", "Invalid Token"]:
                    self.token = None
                    self.times_stamp = None
                    self.login()
                    if attempt < max_retries - 1:
                        continue
                    else:
                        print("Failed to place order after re-login attempt.")
                        return None, None, False
                else:
                    print(f"Error placing order for leg: {result.get('message')}")
                    return None, None, False
            except Exception as error:
                print("An error occurred while placing order for leg:", error)
                return None, None, False

    def get_entry_price(self, order_id):
        """
        calls orderbook to get entry/exit price, status is not called as it is unrealiable.
        :param order_id
        :return: boolean, entry/exit price
        """
        order_status = self.jainam_instance.getOrderBook(userID="*****")
        order_status = order_status.to_dict()
        order_book = order_status.get('orderBook', [])
        for order in order_book:
            if order.get('orderId') != order_id:
                continue
            status = order.get('orderStatus', '').lower()
            if status in ['filled', 'ordered', 'success']:
                entry_price = order.get('averagePrice')
                return True, entry_price
            else:
                return False, None
        return False, None

    def update_pnl(self):
        try:
            self.calculate_unrealized_pnl()
            print(f"pnl : {self.unrealized_pnl}")
        except Exception as e:
            logger.erro(f"there was an issue updating pnl {e}")

    def calculate_unrealized_pnl(self):
        unrealized_pnl = 0
        try:
            if self.leg_status == 'open':
                current_price = self.get_ltp(self.leg_data['instrument'])
                if not current_price:
                    print("LTP not found for unrealized PNL")
                else:
                    unrealized_pnl = (float(current_price) - float(self.entryPrice)) * float(self.leg_data['quantity'])
                    log1 = {
                        "timestamp": datetime.now().isoformat(),
                        "entryPrice": self.entryPrice,
                        "current_price": current_price,
                        "quantity": self.leg_data['quantity'],
                        "unrealized_pnl": unrealized_pnl
                    }
                    logger.info(f"Unrealized PNL Data: {json.dumps(log1)}")
            else:
                logger.info("leg not open")
            self.unrealized_pnl = unrealized_pnl
        except Exception as e:
            print(f"unrealized pnl issue: {e}")

    def check_target_or_stoploss(self):
        target = self.order_data['target']
        max_loss = self.order_data['maxLoss']
        total_entry_value = float(self.entryPrice) * float(self.leg_data['quantity'])
        if target['type'] == 'Percentage':
            target_value = total_entry_value * (target['value'] / 100)
        else:  # MTM
            target_value = target['value']
        if max_loss['type'] == 'Percentage':
            max_loss_value = total_entry_value * (max_loss['value'] / 100)
        else:  # MTM
            max_loss_value = max_loss['value']
        if self.unrealized_pnl < 0:
            if abs(self.unrealized_pnl) >= max_loss_value:
                logger.info(f"Stop loss reached: Current PNL: {self.unrealized_pnl}, Max Loss: {max_loss_value}")
                message = f"Stop loss reached: Current PNL: {self.unrealized_pnl}, Max Loss: {max_loss_value}. Closing leg"
                self.telegram_message(message)
                return True
        else:
            if self.unrealized_pnl >= target_value:
                logger.info(f"Target reached: Current PNL: {self.unrealized_pnl}, Target: {target_value}")
                message = f"Target reached: Current PNL: {self.unrealized_pnl}, Target: {target_value}. Closing leg"
                self.telegram_message(message)
                return True
        return False

# converts symbol from frontend format(angelone) to the format required by the Jainam API
def convert_instrument_format(instrument):
    if instrument.startswith("SENSEX"):
        return instrument
    month_map = {
        'JAN': '1', 'FEB': '2', 'MAR': '3', 'APR': '4',
        'MAY': '5', 'JUN': '6', 'JUL': '7', 'AUG': '8',
        'SEP': '9', 'OCT': 'O', 'NOV': '11', 'DEC': '12' # nov, dec needs to be reviewed
    }
    last_expiry_days = {
        'BANKNIFTY': 'wednesday',
        'NIFTY': 'thursday',
        'FINNIFTY': 'tuesday',
        'SENSEX': 'friday',
        'default': 'thursday'
    }
    def get_last_expiry_date(expiry_year, expiry_month, day_name):
        last_day = datetime(expiry_year, expiry_month + 1, 1) - timedelta(days=1)
        while last_day.strftime('%A').lower() != day_name:
            last_day -= timedelta(days=1)
        return last_day
    try:
        date_pattern = r'(\d{2})([A-Z]{3})(\d{2})'
        match = re.search(date_pattern, instrument)
        if not match:
            raise ValueError(f"Could not find date pattern in instrument: {instrument}")
        day, month, year = match.groups()
        date_start = instrument.index(match.group())
        symbol = instrument[:date_start]
        strike_price_and_type = instrument[date_start + 7:]
        option_type = strike_price_and_type[-2:]
        strike_price = strike_price_and_type[:-2]
        month_num = int(month_map[month.upper()] if month.upper() != 'OCT' else '10')
        year_num = int('20' + year)
        day_num = int(day)
        last_expiry_day_name = last_expiry_days.get(symbol, last_expiry_days['default'])
        last_expiry_date = get_last_expiry_date(year_num, month_num, last_expiry_day_name)
        if datetime(year_num, month_num, day_num) == last_expiry_date:
            new_format = f"{symbol}{year}{month.upper()}{strike_price}{option_type}"
        else:
            new_format = f"{symbol}{year}{month_map[month.upper()]}{day}{strike_price}{option_type}"
        return new_format
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return None

# get the lot size of the instrument from the database(angelone table)
def get_lot_size(instrument):
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT LotSize FROM angelOne_scrip_data WHERE Symbol = ?", (instrument,))
            result = cursor.fetchone()
        if result:
            lot_size = result[0]
            logger.info(f"{instrument} lot size: {lot_size}")
            return int(lot_size)
        else:
            logger.info(f"No symbol found for token {instrument}")
            return ""
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        return ""

def exchange_of_instrument(instrument):
    if instrument.startswith("SENSEX"):
        return "BSE"
    else:
        return "NSE"
