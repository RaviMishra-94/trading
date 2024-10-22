# strategy.py
from .market_data.market_data import GetMarketData
from core.comms.telegram.telegram import AlertBot
from datetime import datetime, timedelta, time as dt_time
from .common.db_manager import DbManager
from .xts.xts import XTS, Order
from threading import Event
from logzero import logger
from typing import Set
import requests
import sqlite3
import random
import json
import time
import pytz
import re
import os

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'scrip_master.db')

# controller 1
class Strategy:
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
        self.leg1_status = 'closed'
        self.leg2_status = 'closed'
        self.cycle_started_event = Event()
        self.order_data = {}
        self.order_type = {}
        self.leg1_data = {}
        self.leg2_data = {}
        self.entryPriceL1 = None # for adjustment and stoploss
        self.entryPriceL2 = None # for adjustment and stoploss
        self.entry_price = {} # for pnl
        self.exit_price = {} # for pnl
        self.user_email = None
        self.stop_cycle_flag = False
        self.exchange = None
        self.current_realized_pnl = 0
        self.current_unrealized_pnl = 0
        self.current_total_pnl = 0
        self.aggregate_realized_pnl = 0
        self.aggregate_pnl = 0
        self.adjustment_count = 0 # count of only respective cylce that is running
        self.total_adjustment_count = 0 # count of all cycles
        self.ce_prices = {}
        self.pe_prices = {}
        self.ce_instruments = []
        self.pe_instruments = []
        self.all_instruments = []
        self.ltp_l1 = 0
        self.ltp_l2 = 0
        self.subscribed_instruments_for_unsubscription = set()
        self.load_session()
        self.login()
        self.websocket_url = "http://localhost:5001"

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

    def get_ltp_backup(self, instrument):
        market_ltp = self.ltp_from_market_data([instrument])
        symbol_ltp = market_ltp.get(instrument)
        return symbol_ltp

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
            return result
        except requests.RequestException as e:
            logger.error(f"Error connecting to WebSocket server: {e}")
            return None

    def prefetch_instruments(self):
        """
        gets instuments in same expiry as leg1 and leg2. saves them in three lists.
        prefetching is done as it saves time during finding new instrument
        """
        instruments = find_new_instruments(self.leg1_data.get('instrument', self.leg2_data.get('instrument')))
        self.all_instruments = instruments
        self.ce_instruments = [instrument for instrument in instruments if 'CE' in instrument]
        self.pe_instruments = [instrument for instrument in instruments if 'PE' in instrument]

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

    def load_credentials(self):
        """
        loads credentials for login into jainam
        reads from folder credentials
        """
        try:
            with open(self.credentials_file) as file:
                return json.load(file)
        except FileNotFoundError:
            print(f"Credentials file not found at {self.credentials_file}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the credentials file at {self.credentials_file}")
        return {}

    def load_session(self):
        """
        loads session token from the session file, if expired or not present, logs in again
        session file and login credentials are in folder credentials
        """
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

    def get_order_from_frontend(self, frontend_order, user_email):
        """
        gets the order data from the frontend and stores it in attributes: order_data, order_type, leg1_data, leg2_data
        """
        # Common data for both legs
        entry_time = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        adjustement = float(frontend_order['adjustment'][:-1])  # 1.5x, 2.0x, 2.5x, 3.0x
        adjustment_cycle = frontend_order['adjustmentCycle']
        max_loss = {
        'type': frontend_order['maxLoss']['type'],
        'value': float(frontend_order['maxLoss']['value'])
        }
        target = {
            'type': frontend_order['target']['type'],
            'value': float(frontend_order['target']['value'])
        }
        exit_time = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")
        
        # Leg 1  
        instrument_l1 = frontend_order['leg1']['instrument']
        order_type_l1 = frontend_order['leg1']['orderType']
        product_type_l1 = frontend_order['leg1']['orderType2']
        instrument_l1_lot_size = get_lot_size(instrument_l1)
        lots_l1 = int(frontend_order['leg1']['lots'])
        quantity_l1 = lots_l1 * instrument_l1_lot_size

        # Leg 2
        instrument_l2 = frontend_order['leg2']['instrument']
        order_type_l2 = frontend_order['leg2']['orderType']
        product_type_l2 = frontend_order['leg2']['orderType2']
        instrument_l2_lot_size = get_lot_size(instrument_l2)
        lots_l2 = int(frontend_order['leg2']['lots'])
        quantity_l2 = lots_l2 * instrument_l2_lot_size

        initial_alpha_l1 = self.get_initial_alpha(instrument_l1)
        initial_alpha_l2 = self.get_initial_alpha(instrument_l2)
        if initial_alpha_l1 != initial_alpha_l2:
            return False, "Index of the instruments do not match."
        self.exchange = exchange_of_instrument(instrument_l1)
        self.order_data = {
            'entryTime': entry_time,
            'adjustement': adjustement,
            'adjustmentCycle': adjustment_cycle,
            'maxLoss': max_loss,
            'target': target,
            'exitTime': exit_time,
            'lotsL1': lots_l1,
            'lotsL2': lots_l2,
        }
        self.order_type ={ # subsequent orders will be placed with the same order type as the initial order
            'orderTypeL1': order_type_l1,
            'orderTypeL2': order_type_l2,
            'productTypeL1': product_type_l1,
            'productTypeL2': product_type_l2
        }
        self.leg1_data = {
            'instrument': instrument_l1,
            'orderType': order_type_l1,
            'productType': product_type_l1,
            'quantity': quantity_l1
        }
        self.leg2_data = {
            'instrument': instrument_l2,
            'orderType': order_type_l2,
            'productType': product_type_l2,
            'quantity': quantity_l2
        }
        self.user_email = user_email
        success, message = DbManager.save_frontend_order(
            self.strategy_id,
            self.order_data,
            self.leg1_data,
            self.leg2_data,
            self.user_email
        )
        if not success:
            print(f"Failed to save order data: {message}")

    def get_status(self):  # for frontend
        """
        being called by emit_strategy_status() in app per second to emit data to frontend via socket.io
        """
        return {
            'leg1_status': self.leg1_status,
            'leg2_status': self.leg2_status,
            'leg1_data': {
                'instrument': self.leg1_data.get('instrument'),
                'orderType': self.leg1_data.get('orderType'),
                'productType': self.leg1_data.get('productType'),
                'quantity': self.leg1_data.get('quantity')
            },
            'leg2_data': {
                'instrument': self.leg2_data.get('instrument'),
                'orderType': self.leg2_data.get('orderType'),
                'productType': self.leg2_data.get('productType'),
                'quantity': self.leg2_data.get('quantity')
            },
            'order_data': {
                'entryTime': self.order_data['entryTime'].isoformat() if isinstance(self.order_data['entryTime'], datetime) else self.order_data['entryTime'],
                'adjustment': self.order_data['adjustement'],
                'adjustmentCycle': self.order_data['adjustmentCycle'],
                'maxLoss': self.order_data['maxLoss'],
                'target': self.order_data['target'],
                'exitTime': self.order_data['exitTime'].isoformat() if isinstance(self.order_data['exitTime'], datetime) else self.order_data['exitTime'],
                'lotsL1': self.order_data['lotsL1'],
                'lotsL2': self.order_data['lotsL2']
            },
            'total_pnl': self.aggregate_pnl,
            'adjustment_count': self.total_adjustment_count,
            'email': self.user_email,
            'entryPriceL1': self.entryPriceL1,
            'entryPriceL2': self.entryPriceL2
        }


    @staticmethod
    def get_initial_alpha(instrument):
        match = re.match(r"^[A-Za-z]+", instrument)
        match = match.group(0) if match else ""
        return match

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
                return
            print("Preparing to start strategy")
            self.get_order_from_frontend(data, user_email=data.get('useremail', 'test@gmail.com'))
            if not self.leg1_data or not self.leg2_data:
                print("Leg data is missing. Make sure to call get_order_from_frontend before starting the strategy.")
                return

            self.prefetch_instruments()

            entry_time = self.order_data['entryTime']
            while datetime.now() < entry_time:
                time_left = entry_time - datetime.now()
                print(f"Waiting to start. Time left: {time_left}")
                time.sleep(1)

            status1 = self.open_leg(1)
            print(f"leg1 status>> {status1}")
            status2 = self.open_leg(2)
            print(f"leg2 status>> {status2}")

            if status1 is True and status2 is True:
                print("Both legs opened successfully.")
                self.cycle_started_event.set()
                if self.order_data['adjustmentCycle'] == 'Cycle 1':
                    self.cycle1()
                elif self.order_data['adjustmentCycle'] == 'Direct Cycle 2':
                    self.direct_cycle2()
                elif self.order_data['adjustmentCycle'] == 'Direct Cycle 3':
                    self.direct_cycle3()
            elif status1 is True and status2 is False:
                self.close_leg(1)
                print("Error opening leg 2, exiting strategy")
                self.cycle_started_event.clear()
            elif status1 is False and status2 is True:
                self.close_leg(2)
                print("Error opening leg 1, exiting strategy")
                self.cycle_started_event.clear()
            else:
                print("Exiting strategy as both legs could not be opened successfully.")
                self.cycle_started_event.clear()
                return
        except Exception as e:
            print(f"Error in execution of order: {e}")
            self.cleanup()

    def is_cycle_started(self):
        return self.cycle_started_event.is_set()

    def cleanup(self):
        self.cycle_started_event.clear()
        self.close_all_positions()
        self.unsubscribe()
        self.strategy_manager.remove_strategy(self.strategy_id)
        logger.info("Strategy cleanup completed")

    def cycle1(self):
        try:
            if not self.cycling(4):
                self.cleanup()
                return
            if not self.cycling(3):
                self.cleanup()
                return
            self.cycle_till_eod(2)
            self.cleanup()
        except Exception as e:
            print(f"Error in cycle1: {e}")
            self.cleanup()

    def direct_cycle2(self):
        try:
            if not self.cycling(3):
                self.cleanup()
                return
            self.cycle_till_eod(2)
            self.cleanup()
        except Exception as e:
            print(f"Error in direct_cycle2: {e}")
            self.cleanup()

    def direct_cycle3(self):
        try:
            self.cycle_till_eod(2)
            self.cleanup()
        except Exception as e:
            print(f"Error in direct_cycle3: {e}")
            self.cleanup()

    def cycle_till_eod(self, profit_adjustments):
        try:
            while datetime.now() < self.order_data['exitTime']:
                if not self.cycling(profit_adjustments):
                    return
            logger.info("Exit time reached. Exiting cycle.")
            message = f"Exit time reached. Closing legs"
            self.telegram_message(message)
        except Exception as e:
            print(f"Error in cycle_till_eod: {e}")
            raise

    def cycling(self, profit_adjustments):
        true_count = 0
        while true_count < profit_adjustments:
            if not self.is_trading_time():
                print("Outside trading hours. Pausing...")
                time.sleep(60)
                continue
            self.adjustment_count = true_count
            if self.check_exit_conditions():
                return False
            elif self.adjustment_profit_leg():
                true_count += 1
                self.total_adjustment_count += 1
                self.update_pnl_safely()
                pnl_message = f"P&L - Realized: {self.aggregate_realized_pnl}, Unrealized: {self.current_unrealized_pnl}, Total: {self.aggregate_pnl}"
                self.telegram_message(pnl_message)
                print(f"Profit adjustment successful. True count: {true_count}")
            else:
                print("Profit adjustment not needed or unsuccessful.")
            self.update_pnl_safely()
            time.sleep(1)

        self.adjustment_count = true_count
        print("Profit adjustments complete, starting loss adjustments.")

        while True:
            if not self.is_trading_time():
                print("Outside trading hours. Pausing...")
                time.sleep(60)
                continue
            if self.check_exit_conditions():
                return False
            if self.adjustment_loss_leg():
                print("Loss adjustment successful.")
                self.adjustment_count += 1
                self.total_adjustment_count += 1
                self.update_pnl_safely()
                pnl_message = f"P&L - Realized: {self.aggregate_realized_pnl}, Unrealized: {self.current_unrealized_pnl}, Total: {self.aggregate_pnl}"
                self.telegram_message(pnl_message)
                break
            else:
                print("Loss adjustment not needed or unsuccessful.")
            self.update_pnl_safely()
            time.sleep(1)
        print(f"Cycle completed. Adjustments in this cycle: {self.adjustment_count}, Total adjustments: {self.total_adjustment_count}")
        return True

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

    def check_minimum_ltp_condition(self):
        try:
            if (self.ltp_l1 is not None and self.ltp_l1 != '' and float(self.ltp_l1) > 0 and
                    self.ltp_l2 is not None and self.ltp_l2 != '' and float(self.ltp_l2) > 0):
                if float(self.ltp_l1) < 5 and float(self.ltp_l2) < 5:
                    print("Premia of leg1 and leg2 below 5, exiting.")
                    return True
        except ValueError:
            print("Invalid LTP values detected. Skipping LTP-based exit condition.")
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
        if self.check_minimum_ltp_condition():
            return True
        return False

    def update_pnl_safely(self):
        try:
            self.update_pnl()
        except Exception as e:
            print(f"Error updating pnl: {e}")

    def stop_cycle(self):
        """
        This method sets the stop_cycle_flag to True, which will stop the cycle when called externally.
        """
        self.stop_cycle_flag = True
        print("Cycle stop requested.")
        return True # always returning true need to introduce condtions, check if legs closed or not then return accordingly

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

    def open_new_leg(self):
        if self.leg1_status == 'closed':
            success = self.open_leg(1)
            return success
        elif self.leg2_status == 'closed':
            success = self.open_leg(2)
            return success
        else:
            print("Both legs are already open. Cannot open new leg.")
            return False

    def close_leg(self, leg_number):
        if leg_number == 1 and self.leg1_status == 'open':
            success = self.closing_leg(1)
            return success
        elif leg_number == 2 and self.leg2_status == 'open':
            success = self.closing_leg(2)
            return success
        else:
            print(f"Leg {leg_number} is not open. Cannot close.")
            return False

    def open_leg(self, leg_number):
        leg_data = self.leg1_data if leg_number == 1 else self.leg2_data
        leg_status = 'leg1_status' if leg_number == 1 else 'leg2_status'
        if not leg_data:
            print(f"Error: Missing leg{leg_number} data.")
            return None
        leg_order_id, leg_entry_price, status = self.place_order('SELL', **leg_data)
        if status:
            if leg_number == 1:
                self.entryPriceL1 = leg_entry_price
            else:
                self.entryPriceL2 = leg_entry_price
            setattr(self, leg_status, 'open')
            self.entry_price.setdefault(leg_data.get('instrument'), []).append((leg_entry_price, leg_data.get('quantity')))
            # self.entry_price.setdefault(leg_data.get('instrument'), {})[leg_entry_price] = leg_data.get('quantity')
            try:
                success, message = DbManager.save_leg(self.strategy_id, self.user_email, leg_number,
                                                      leg_data, "open", leg_entry_price, leg_order_id)
                if not success:
                    print(f"Failed to save opening data of leg{leg_number}: {message}")
            except Exception as e:
                print(f"Failed to save opening data of leg{leg_number}: {e}")
            return True
        return False

    def closing_leg(self, leg_number):
        leg_data = self.leg1_data if leg_number == 1 else self.leg2_data
        leg_status = 'leg1_status' if leg_number == 1 else 'leg2_status'
        if not all(leg_data.values()):
            print(f"Error: Missing leg{leg_number} data.")
            return None
        leg_order_id, leg_exit_price, status = self.place_order('BUY', **leg_data)
        if status:
            self.exit_price.setdefault(leg_data.get('instrument'), []).append((leg_exit_price, leg_data.get('quantity')))
            # self.exit_price.setdefault(leg_data.get('instrument'), {})[leg_exit_price] = leg_data.get('quantity')
            setattr(self, leg_status, 'closed')
            try:
                success, message = DbManager.save_leg(self.strategy_id, self.user_email, leg_number,
                                                      leg_data, "close", leg_exit_price, leg_order_id)
                leg_data.clear()
                if not success:
                    print(f"Failed to save closing data of leg{leg_number}: {message}")
            except Exception as e:
                print(f"Failed to save closing data of leg{leg_number}: {e}")
            return True
        return False

    def close_all_positions(self):
        if self.leg1_status == 'open':
            status1 = self.close_leg(1)
            if status1 is False:
                print("Error closing leg 1.")
        if self.leg2_status == 'open':
            status2 = self.close_leg(2)
            if status2 is False:
                print("Error closing leg 2.")
        if self.leg1_status == 'closed' and self.leg2_status == 'closed':
            print("All positions closed.")
            self.leg1_data.clear()
            self.leg2_data.clear()
            return True, True
        elif self.leg1_status == 'open' and self.leg2_status == 'closed':
            print("Leg 1 still open. Closing leg 1.")
            self.leg2_data.clear()
            return False, True
        elif self.leg1_status == 'closed' and self.leg2_status == 'open':
            print("Leg 2 still open. Closing leg 2.")
            self.leg1_data.clear()
            return True, False
        else:
            print("Error closing all positions.")
            return False, False

    def get_open_leg(self):
        if self.leg1_status == 'open':
            return self.leg1_data['instrument']
        elif self.leg2_status == 'open':
            return self.leg2_data['instrument']
        else:
            return None

    def select_nearest_price_leg(self, existing_leg):
        try:
            existing_leg_price = self.get_ltp(existing_leg)
            if existing_leg_price is None:
                print("Existing leg price is None. Cannot proceed.")
                return None
            if 'CE' in existing_leg:
                opposite_type_prices = self.ltp_from_market_data(self.pe_instruments)
            else:
                opposite_type_prices = self.ltp_from_market_data(self.ce_instruments)
            nearest_instrument, nearest_price = max(
                ((instrument, price) for instrument, price in opposite_type_prices.items()
                 if price is not None and isinstance(price, (int, float)) and price <= existing_leg_price),
                key=lambda x: x[1],
                default=(None, None)
            )
            if nearest_instrument is None:
                print("No suitable new leg instrument found with LTP less than or equal to the existing leg.")
                return None
            print(f"Existing price leg {existing_leg_price}")
            print(f"Selected new leg instrument: {nearest_instrument} with LTP: {nearest_price}")
            return nearest_instrument, nearest_price
        except Exception as e:
            logger.error(f"Error in select_nearest_price_leg: {str(e)}")
            return None

    def get_ltp_with_retry(self, instrument):
        max_retries = 3
        retry_delay = 1  # seconds
        for attempt in range(max_retries):
            ltp = self.get_ltp(instrument)
            if ltp is not None:
                return ltp
            print(
                f"Attempt {attempt + 1}: LTP retrieval failed for {instrument}. Retrying in {retry_delay} second(s)...")
            time.sleep(retry_delay)
        return None

    def adjustment_profit_leg(self):
        print("Adjusting profit leg")
        ltp_l1 = self.get_ltp_with_retry(self.leg1_data['instrument'])
        ltp_l2 = self.get_ltp_with_retry(self.leg2_data['instrument'])
        if ltp_l1 is None or ltp_l2 is None:
            print("Failed to retrieve LTP after maximum retries. Aborting adjustment.")
            return False
        self.ltp_l1 = ltp_l1
        self.ltp_l2 = ltp_l2
        print(self.leg1_data['instrument'], "price:", ltp_l1, self.leg2_data['instrument'], "price:", ltp_l2)
        if ltp_l1 >= float(self.order_data['adjustement']) * ltp_l2:
            new_leg_instrument, new_price = self.select_nearest_price_leg(self.leg1_data['instrument'])
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                leg_to_close = self.leg2_data.get('instrument')
                success = self.close_leg(2)
                if not success:
                    logger.info(f"unable to close leg2: {leg_to_close} ")
                    return False
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL2']
                instrument_l2 = new_leg_instrument
                quantity_l2 = new_quantity
                order_type_l2 = self.order_type['orderTypeL2']
                product_type_l2 = self.order_type['productTypeL2']
                self.leg2_data = {
                    'instrument': instrument_l2,
                    'orderType': order_type_l2,
                    'productType': product_type_l2,
                    'quantity': quantity_l2
                }
                status = self.open_new_leg()
                if status is False:
                    logger.info(f"closed leg2: {leg_to_close}, but unable to open new leg:{new_leg_instrument}")
                else:
                    count = int(self.total_adjustment_count) + 1
                    adjustment_message = f"Total Adjustments Count:{count}\nProfit Adjustment: Closed Leg 2 ({leg_to_close}) and opened new Leg 2 ({new_leg_instrument})"
                    self.telegram_message(adjustment_message)
                self.update_pnl_safely()
                self._save_pnl()
                # self.aggregate_realized_pnl += self.current_realized_pnl
                return True

        if ltp_l2 >= float(self.order_data['adjustement']) * ltp_l1:
            new_leg_instrument, new_price = self.select_nearest_price_leg(self.leg2_data['instrument'])
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                leg_to_close = self.leg1_data.get('instrument')
                success = self.close_leg(1)
                if not success:
                    logger.info(f"unable to close leg1: {leg_to_close} ")
                    return False
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL1']
                instrument_l1 = new_leg_instrument
                quantity_l1 = new_quantity
                order_type_l1 = self.order_type['orderTypeL1']
                product_type_l1 = self.order_type['productTypeL1']
                self.leg1_data = {
                    'instrument': instrument_l1,
                    'orderType': order_type_l1,
                    'productType': product_type_l1,
                    'quantity': quantity_l1
                }
                status = self.open_new_leg()
                if status is False:
                    logger.info(f"closed leg1: {leg_to_close}, but unable to open new leg:{new_leg_instrument}")
                else:
                    count = int(self.total_adjustment_count) + 1
                    adjustment_message = f"Total Adjustments Count:{count}\nProfit Adjustment: Closed Leg 1 ({leg_to_close}) and opened new Leg 1 ({new_leg_instrument})"
                    self.telegram_message(adjustment_message)
                self.update_pnl_safely()
                self._save_pnl()
                # self.aggregate_realized_pnl += self.current_realized_pnl
                return True
        return False

    def adjustment_loss_leg(self):
        print("Adjusting loss leg")
        ltp_l1 = self.get_ltp_with_retry(self.leg1_data['instrument'])
        ltp_l2 = self.get_ltp_with_retry(self.leg2_data['instrument'])
        if ltp_l1 is None or ltp_l2 is None:
            print("Failed to retrieve LTP after maximum retries. Aborting adjustment.")
            return False
        self.ltp_l1 = ltp_l1
        self.ltp_l2 = ltp_l2
        print(self.leg1_data['instrument'], "price:", ltp_l1, self.leg2_data['instrument'], "price:", ltp_l2)
        if ltp_l1 >= float(self.order_data['adjustement']) * ltp_l2:
            new_leg_instrument, new_price = self.select_nearest_price_leg(self.leg2_data['instrument'])
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                leg_to_close = self.leg1_data.get('instrument')
                success = self.close_leg(1)
                if not success:
                    logger.info(f"unable to close leg1: {leg_to_close} ")
                    return False
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL1']
                instrument_l1 = new_leg_instrument
                quantity_l1 = new_quantity
                order_type_l1 = self.order_type['orderTypeL1']
                product_type_l1 = self.order_type['productTypeL1']
                self.leg1_data = {
                    'instrument': instrument_l1,
                    'orderType': order_type_l1,
                    'productType': product_type_l1,
                    'quantity': quantity_l1
                }
                status = self.open_new_leg()
                if status is False:
                    logger.info(f"closed leg1: {leg_to_close}, but unable to open new leg:{new_leg_instrument}")
                else:
                    count = int(self.total_adjustment_count) + 1
                    adjustment_message = f"Total Adjustments Count:{count}\nLoss Adjustment: Closed Leg 1 ({leg_to_close}) and opened new Leg 1 ({new_leg_instrument})"
                    self.telegram_message(adjustment_message)
                self.update_pnl_safely()
                self._save_pnl()
                # self.aggregate_realized_pnl += self.current_realized_pnl
                return True

        if ltp_l2 >= float(self.order_data['adjustement']) * ltp_l1:
            new_leg_instrument, new_price = self.select_nearest_price_leg(self.leg1_data['instrument'])
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                leg_to_close = self.leg2_data.get('instrument')
                success = self.close_leg(2)
                if not success:
                    logger.info(f"unable to close leg2: {leg_to_close} ")
                    return False
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL2']
                instrument_l2 = new_leg_instrument
                quantity_l2 = new_quantity
                order_type_l2 = self.order_type['orderTypeL2']
                product_type_l2 = self.order_type['productTypeL2']
                self.leg2_data = {
                    'instrument': instrument_l2,
                    'orderType': order_type_l2,
                    'productType': product_type_l2,
                    'quantity': quantity_l2
                }
                status = self.open_new_leg()
                if status is False:
                    logger.info(f"closed leg2: {leg_to_close}, but unable to open new leg:{new_leg_instrument}")
                else:
                    count = int(self.total_adjustment_count) + 1
                    adjustment_message = f"Total Adjustments Count:{count}\nLoss Adjustment: Closed Leg 2 ({leg_to_close}) and opened new Leg 2 ({new_leg_instrument})"
                    self.telegram_message(adjustment_message)
                self.update_pnl_safely()
                self._save_pnl()
                # self.aggregate_realized_pnl += self.current_realized_pnl
                return True
        return False

    def _save_pnl(self):
        try:
            success, doc_id = DbManager.save_pnl(self.strategy_id, self.current_total_pnl, self.current_unrealized_pnl,
                                                 self.current_realized_pnl, self.total_adjustment_count, self.user_email)
            if success:
                print(f"pnl_data saved in {doc_id}")
        except Exception as e:
            print(f"saving pnl issue: {e}")

    def update_pnl(self):
        self.calculate_unrealized_pnl()
        current_realized_pnl = self.calculate_realized_pnl()
        self.aggregate_realized_pnl = current_realized_pnl
        self.current_total_pnl = self.aggregate_realized_pnl + self.current_unrealized_pnl
        self.aggregate_pnl = self.aggregate_realized_pnl + self.current_unrealized_pnl
        print(f"P&L - Realized: {self.aggregate_realized_pnl}, Unrealized: {self.current_unrealized_pnl}, Total: {self.aggregate_pnl}")

    def calculate_unrealized_pnl(self):
        unrealized_pnl1 = 0
        unrealized_pnl2 = 0
        try:
            if self.leg1_status == 'open':
                current_price = self.get_ltp(self.leg1_data['instrument'])
                if not current_price:
                    print("LTP not found for leg 1 unrealized PNL")
                else:
                    unrealized_pnl1 = (float(self.entryPriceL1) - float(current_price)) * float(self.leg1_data['quantity'])
                    log1 = {
                        "timestamp": datetime.now().isoformat(),
                        "entryPriceL1": self.entryPriceL1,
                        "current_price": current_price,
                        "leg1_qty": self.leg1_data['quantity'],
                        "unrealized_pnl1": unrealized_pnl1
                    }
                    logger.info(f"Leg 1 Unrealized PNL Data: {json.dumps(log1)}")
            if self.leg2_status == 'open':
                current_price = self.get_ltp(self.leg2_data['instrument'])
                if not current_price:
                    print("LTP not found for leg 1 unrealized PNL")
                else:
                    unrealized_pnl2 = (float(self.entryPriceL2) - float(current_price)) * float(self.leg2_data['quantity'])
                    log2 = {
                        "timestamp": datetime.now().isoformat(),
                        "entryPriceL2": self.entryPriceL2,
                        "current_price": current_price,
                        "leg2_qty": self.leg2_data['quantity'],
                        "unrealized_pnl2": unrealized_pnl2
                    }
                    logger.info(f"Leg 1 Unrealized PNL Data: {json.dumps(log2)}")
            self.current_unrealized_pnl = unrealized_pnl1 + unrealized_pnl2
        except Exception as e:
            print(f"unrealized pnl issue: {e}")

    def calculate_realized_pnl(self):
        realized_pnl = 0
        try:
            for instrument, entry_data_list in self.entry_price.items():
                if instrument in self.exit_price:
                    exit_data_list = self.exit_price[instrument]
                    for (entry_price, entry_quantity), (exit_price, exit_quantity) in zip(entry_data_list,
                                                                                          exit_data_list):
                        quantity = min(float(entry_quantity), float(exit_quantity))
                        realized_pnl += (float(entry_price) - float(exit_price)) * quantity

            print(f"Calculated realized PNL: {realized_pnl}")
            return realized_pnl
        except Exception as e:
            print(f"Error calculating realized PNL: {e}")
            return 0

    def check_target_or_stoploss(self):
        target = self.order_data['target']
        max_loss = self.order_data['maxLoss']
        total_entry_value = float(self.entryPriceL1) * float(self.leg1_data['quantity']) + float(self.entryPriceL2) * float(self.leg2_data['quantity'])
        if target['type'] == 'Percentage':
            target_value = total_entry_value * (target['value'] / 100)
        else:  # MTM
            target_value = target['value']
        if max_loss['type'] == 'Percentage':
            max_loss_value = total_entry_value * (max_loss['value'] / 100)
        else:  # MTM
            max_loss_value = max_loss['value']
        if self.aggregate_pnl < 0:
            if abs(self.aggregate_pnl) >= max_loss_value:
                logger.info(f"Stop loss reached: Current PNL: {self.aggregate_pnl}, Max Loss: {max_loss_value}")
                message = f"Stop loss reached: Current PNL: {self.aggregate_pnl}, Max Loss: {max_loss_value}. Closing legs"
                self.telegram_message(message)
                return True
        else:
            if self.aggregate_pnl >= target_value:
                logger.info(f"Target reached: Current PNL: {self.aggregate_pnl}, Target: {target_value}")
                message = f"Target reached: Current PNL: {self.aggregate_pnl}, Target: {target_value}. Closing legs"
                self.telegram_message(message)
                return True
        return False

def find_new_instruments(existing_leg) -> list[str]:
    instrument_expiry = existing_leg[:-7]
    symbols = get_matching_names(instrument_expiry)
    return list(symbols)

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

# gets the matching names from the database(angelone table)
def get_matching_names(symbol: str) -> Set[str]:
    conn = sqlite3.connect(db_filename) 
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Symbol LIKE ? OR Name LIKE ?", (f'{symbol}%', f'% {symbol}%'))
        results = set(row[0] for row in cursor.fetchall())
        return results
    finally:
        conn.close()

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

def exchange_of_instrument(instrument):
    if instrument.startswith("SENSEX"):
        return "BSE"
    else:
        return "NSE"    
