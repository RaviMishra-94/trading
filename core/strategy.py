# strategy.py
from .xts.xts import XTS, Order
from datetime import datetime, timedelta
import os
import sqlite3
import re
import time
from logzero import logger
from typing import Set
from .common.db_manager import DbManager
import json
from threading import Event, Thread, Lock

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'websocket_angelone_FnO', 'scrip_master.db')

class Strategy():
    def __init__(self, websocket_client):
        self.websocket_client = websocket_client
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
        # self.cycle_started_event = Event()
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
        self.realized_pnl = 0
        self.unrealized_pnl = 0
        self.total_pnl = 0
        self.adjustment_count = 0
        self.ce_prices = {}
        self.pe_prices = {}
        self.ce_instruments = []
        self.pe_instruments = []
        self.all_instruments = []
        self.fetch_thread = None
        self.subscribe_thread = None
        self.stop_fetching = Event()
        self.stop_subscribing = Event()
        self.load_credentials()
        self.load_session()
        self.login()

    # fetches the ltp directly from websocket_angelone_FnO's latest_prices dictionary
    # not suitable if large number of instruments are to be fetched or are already subscribed
    def get_ltp(self, instrument):
        return self.websocket_client.get_ltp_ws(instrument)

    # fetches full dictionary of latest_prices from websocket_angelone_FnO
    # this dictionary is being updated/populated continuously start_continuous_subscription method in strategy in a separate thread
    # two separte dictionaries are maintained in strategy for CE and PE instruments.
    # It is being done to speed up the process of fetching ltp while selecting instruments for adjustment
    def get_pe_ltp(self, pe_instruments):
        ltp = self.websocket_client.get_latest_price()
        return {instrument: ltp.get(instrument) for instrument in pe_instruments}

    def get_ce_ltp(self, ce_instruments):
        ltp = self.websocket_client.get_latest_price()
        return {instrument: ltp.get(instrument) for instrument in ce_instruments}

    # starts fetching prices of expiry of leg1 and leg2, where leg1 and leg2 expiry are same
    # it runs continuously in a separate thread
    def start_price_fetching(self):
        if self.fetch_thread is not None and self.fetch_thread.is_alive():
            print("Price fetching is already running.")
            return

        self.stop_fetching.clear()
        self.fetch_thread = Thread(target=self._fetch_prices_continuously)
        self.fetch_thread.start()
        print("Started continuous price fetching.")

    # stops fetching prices, when cycle is stopped and cleanup is called
    def stop_price_fetching(self):
        if self.fetch_thread is None or not self.fetch_thread.is_alive():
            print("Price fetching is not running.")
            return
        self.stop_fetching.set()
        self.fetch_thread.join()
        print("Stopped continuous price fetching.")

    # fetches prices of instruments continuously
    def _fetch_prices_continuously(self, interval=2):
        while not self.stop_fetching.is_set():
            ce_ltp = self.get_ce_ltp(self.ce_instruments)
            pe_ltp = self.get_pe_ltp(self.pe_instruments)
            with Lock():
                self.ce_prices = ce_ltp
                self.pe_prices = pe_ltp
            time.sleep(interval)

    # starts continuous subscription of instruments in a new thread
    # is to be started pre opening of legs so, instruments are already subscribed when legs are opened.
    # this approach reduces the time to fetch ltp
    def start_continuous_subscription(self):
        if self.subscribe_thread is not None and self.subscribe_thread.is_alive():
            print("Continuous subscription is already running.")
            return
        self.stop_subscribing.clear()
        self.subscribe_thread = Thread(target=self._subscribe_continuously)
        self.subscribe_thread.start()
        print("Started continuous subscription.")

    # stops continuous subscription of instruments, should to be called to close thread when cycle is stopped
    # presently being called in cleanup
    def stop_continuous_subscription(self):
        if self.subscribe_thread is None or not self.subscribe_thread.is_alive():
            print("Continuous subscription is not running.")
            return
        self.stop_subscribing.set()
        self.subscribe_thread.join()
        print("Stopped continuous subscription.")

    # subscribes to instruments continuously at an interval
    # it is done so beacuse angelone disconnects after some random time
    def _subscribe_continuously(self, interval=10):
        while not self.stop_subscribing.is_set():
            try:
                if self.exchange == 'NSE':
                    exchange = 'NFO'
                elif self.exchange == 'BSE':
                    exchange = 'BFO'
                else:
                    print(f"Unknown exchange: {self.exchange}")
                    return
                success = self.websocket_client.subscribe(self.all_instruments, exchange)
                if success:
                    print(f"Subscription successful at {time.strftime('%Y-%m-%d %H:%M:%S')}")
                else:
                    print(f"Subscription failed at {time.strftime('%Y-%m-%d %H:%M:%S')}")
            except Exception as e:
                print(f"Error during subscription: {str(e)}")
            time.sleep(interval)

    # fetches instruments from same expiry as leg1 and leg2, breaks them into two lists of CE and PE instruments
    def prefetch_sub(self):
        instruments = find_new_instruments(self.leg1_data.get('instrument', self.leg2_data.get('instrument')))
        self.all_instruments = instruments
        self.ce_instruments = [instrument for instrument in instruments if 'CE' in instrument]
        self.pe_instruments = [instrument for instrument in instruments if 'PE' in instrument]
        if self.exchange == 'NSE':
            exchange = 'NFO'
        elif self.exchange == 'BSE':
            exchange = 'BFO'

        success = self.websocket_client.subscribe(instruments, exchange)
        if success:
            print(f"subscirbed successful")
        else:
            print(f"subscription failed")

    # loads credentials for login into jainam
    def load_credentials(self):
        try:
            with open(self.credentials_file) as file:
                return json.load(file)
        except FileNotFoundError:
            print(f"Credentials file not found at {self.credentials_file}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the credentials file at {self.credentials_file}")
        return {}

    # loads session token from the session file, if expired or not present, logs in again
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

    def save_session(self):
        try:
            with open(self.session_file, 'w') as file:
                data = {
                    'token': self.token,
                    'timestamp': datetime.now().isoformat()
                }
                json.dump(data, file, indent=4)
                print(f"Session saved with token: {self.token}")
        except Exception as error:
            print(f"An error occurred while saving the session: {error}")

    """# add logic if order gives the following response, then relogin
            {
            "data": "error",
            "errorCode": "",
            "message": "Token/Authorization not found",
            "status": 1
        }"""
    # login to the Jainam API if the token is not present or expired
    def login(self):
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
        
    # gets the order data from the frontend and stores it in the order_data attribute
    def get_order_from_frontend(self, frontend_order, user_email):
        # Common
        entryTime = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        adjustement = float(frontend_order['adjustment'][:-1])  # 1.5x, 2.0x, 2.5x, 3.0x
        adjustmentCycle = frontend_order['adjustmentCycle']

        maxLoss = {
        'type': frontend_order['maxLoss']['type'],
        'value': float(frontend_order['maxLoss']['value'])
        }
    
        target = {
            'type': frontend_order['target']['type'],
            'value': float(frontend_order['target']['value'])
        }

        exitTime = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")
        
        # Leg 1  
        instrumentL1 = frontend_order['leg1']['instrument']
        orderTypeL1 = frontend_order['leg1']['orderType']
        productTypeL1 = frontend_order['leg1']['orderType2'] 
        instrumentL1_lot_size = get_lot_size(instrumentL1)
        lotsL1 = int(frontend_order['leg1']['lots'])
        quantityL1 = lotsL1 * instrumentL1_lot_size

        # Leg 2
        instrumentL2 = frontend_order['leg2']['instrument']
        orderTypeL2 = frontend_order['leg2']['orderType']
        productTypeL2 = frontend_order['leg2']['orderType2']
        instrumentL2_lot_size = get_lot_size(instrumentL2)
        lotsL2 = int(frontend_order['leg2']['lots'])
        quantityL2 = lotsL2 * instrumentL2_lot_size

        initial_alphaL1 = self.get_initial_alpha(instrumentL1)
        initial_alphaL2 = self.get_initial_alpha(instrumentL2)

        if initial_alphaL1 != initial_alphaL2:
            return False, "Index of the instruments do not match."
        
        self.exchange = exchange_of_instrument(instrumentL1)
        
        self.order_data = {
            'entryTime': entryTime,
            'adjustement': adjustement,
            'adjustmentCycle': adjustmentCycle,
            'maxLoss': maxLoss,
            'target': target,
            'exitTime': exitTime,
            'lotsL1': lotsL1,
            'lotsL2': lotsL2,
        }
        self.order_type ={ # subsequent orders will be placed with the same order type as the initial order
            'orderTypeL1': orderTypeL1,
            'orderTypeL2': orderTypeL2,
            'productTypeL1': productTypeL1,
            'productTypeL2': productTypeL2
        }

        self.leg1_data = {
            'instrument': instrumentL1,
            'orderType': orderTypeL1,
            'productType': productTypeL1,
            'quantity': quantityL1
        }

        self.leg2_data = {
            'instrument': instrumentL2,
            'orderType': orderTypeL2,
            'productType': productTypeL2,
            'quantity': quantityL2
        }

        self.user_email = user_email

        success, message = DbManager.save_frontend_order(
            self.order_data,
            self.leg1_data,
            self.leg2_data,
            self.user_email
        )

        if not success:
            print(f"Failed to save order data: {message}")
        # print(self.order_data, self.leg1_data, self.leg2_data)

    def get_status(self):  # for frontend
        try:
            self.update_pnl()
        except Exception as e:
            print(f"Error updating pnl: {e}")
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
            'total_pnl': self.total_pnl,
            'adjustment_count': self.adjustment_count,
            'email': self.user_email,
            'entryPriceL1': self.entryPriceL1,
            'entryPriceL2': self.entryPriceL2,
            'exitPriceL1': next(iter(self.exit_price.get(self.leg1_data.get('instrument'), {}).keys()), None),
            'exitPriceL2': next(iter(self.exit_price.get(self.leg2_data.get('instrument'), {}).keys()), None),
        }
    
    @staticmethod
    def get_initial_alpha(instrument):
        match = re.match(r"^[A-Za-z]+", instrument)
        match = match.group(0) if match else ""
        return match

    def start(self, data):
        try:
            if any(credential is None for credential in [self.token, self.apiKey, self.secretKey]):
                print("Check login credentials.")
                return

            print("Preparing to start strategy")

            self.get_order_from_frontend(data, user_email=data.get('useremail', 'test@gmail.com'))
            entry_time = self.order_data['entryTime']

            self.prefetch_sub()
            time.sleep(0.5)
            self.start_continuous_subscription()
            time.sleep(2)
            self.start_price_fetching()
            time.sleep(8)  # breathing time for fetching prices, so dictionary of approx 200 instruments is ready

            if not self.leg1_data or not self.leg2_data:
                print("Leg data is missing. Make sure to call get_order_from_frontend before starting the strategy.")
                return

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
            else:
                if status1 is False and status2 is False:
                    print("Error opening both legs")
                elif status1 is False:
                    print("Error opening leg 1")
                else:
                    if status2 is False:
                        if status1 is True:
                            print("Closing leg 1.")
                            self.close_leg(1)
                        print("Error opening leg 2")

                print("Exiting strategy as both legs could not be opened successfully.")
                self.cleanup()
                return
            # Only proceed with cycles if both legs are open
            # self.cycle_started_event.set()
            if self.order_data['adjustmentCycle'] == 'Cycle 1':
                self.cycle(1)
            elif self.order_data['adjustmentCycle'] == 'Cycle 2':
                self.cycle(2)
            elif self.order_data['adjustmentCycle'] == 'Cycle 3':
                self.cycle(3)

        except Exception as e:
            print(f"Error in execution of order: {e}")
            self.cleanup()
            # self.cycle_started_event.clear()

    # def is_cycle_started(self):
    #     return self.cycle_started_event.is_set()

    def cleanup(self):
        # self.cycle_started_event.is_set()
        self.close_all_positions()
        self.stop_price_fetching()
        self.stop_continuous_subscription()
        logger.info("Strategy cleanup completed")

    # dynamic cycle
    def cycle(self, no_of_adjustments):
        try:
            print(f"Executing Cycle{no_of_adjustments}")
            true_count = 0
            max_true_count = 5 - int(no_of_adjustments)

            while true_count < max_true_count:
                # Check if the cycle stop has been requested
                self.adjustment_count = true_count
                if self.stop_cycle_flag:
                    print("Cycle stop detected. Exiting cycle.")
                    self.cleanup()
                    return

                # Check if current time has reached or passed the exit time
                if datetime.now() >= self.order_data['exitTime']:
                    print("Exit time reached. Closing all positions and exiting cycle.")
                    self.cleanup()
                    return

                if self.adjustment_profit_leg():
                    true_count += 1
                    print(f"Adjustment successful. True count: {true_count}")
                    if true_count >= max_true_count:
                        print(f"Reached {max_true_count} successful adjustments. Moving to loss leg adjustments.")
                        break
                    if self.check_target_or_stoploss():
                        print("Target or stoploss reached. Exiting cycle.")
                        self.cleanup()
                        return
                else:
                    print("Adjustment not needed or unsuccessful.")
                time.sleep(1)

            print(f"Profit adjustments complete. Total successful adjustments: {true_count}. Starting loss leg adjustments.")

            while True:
                # Check if the cycle stop has been requested
                if self.stop_cycle_flag:
                    print("Cycle stop detected. Exiting cycle.")
                    self.cleanup()
                    return

                if datetime.now() >= self.order_data['exitTime']:
                    print("Exit time reached. Closing all positions and exiting cycle.")
                    self.cleanup()
                    return

                if self.adjustment_loss_leg():
                    print("Adjustment successful.")
                    self.adjustment_count += 1
                    break
                if self.check_target_or_stoploss():
                    print("Target or stoploss reached. Exiting cycle.")
                    self.cleanup()
                    return
                else:
                    print("Adjustment not needed or unsuccessful.")
                time.sleep(1)

            print("Cycle completed. Closing all positions.")
            self.cleanup()
        except Exception as e:
            print(f"Error in cycle: {e}")
            self.cleanup()

    def stop_cycle(self):
        """
        This method sets the stop_cycle_flag to True, which will stop the cycle when called externally.
        """
        self.stop_cycle_flag = True
        print("Cycle stop requested.")
        return True

    def place_order(self, transactionType, instrument, orderType, productType, quantity):
        converted_instrument = convert_instrument_format(instrument)
        if converted_instrument is None:
            print(f"Failed to convert instrument format for {instrument}. Aborting order placement.")
            return None, None

        current_datetime = datetime.now().strftime("%Y%m%d%H%M%S%f")
        uniqueOrderId = (instrument + current_datetime)[-18:]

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
            "uniqueOrderId": uniqueOrderId
        }
        order = Order(**order_data)
        try:
            result = self.jainam_instance.placeOrder(order=order, clientID="*****").to_dict()
            print(result)
            if result.get('status') == 0:
                orderId = result.get('orderId')
                time.sleep(0.2)
                status, entryPrice = self.get_entry_price(orderId)
                print(f"Order placed for leg with ID: {orderId} and entry price: {entryPrice}")
                return orderId, entryPrice, status
            else:
                print("Error placing order for leg")
                return None, None, False
        except Exception as error:
            print("An error occurred while placing order for leg:", error)
            return None, None, False

    def get_entry_price(self, orderId):
        order_status = self.jainam_instance.getOrderBook(userID="*****")
        order_status = order_status.to_dict()
        order_book = order_status.get('orderBook', [])
        for order in order_book:
            if order.get('orderId') != orderId:
                continue
            status = order.get('orderStatus', '').lower()
            if status in ['filled', 'ordered', 'success']:
                entryPrice = order.get('averagePrice')
                return True, entryPrice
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
        print(leg_data)

        leg_orderId, leg_entry_price, status = self.place_order('SELL', **leg_data)
        if status:
            if leg_number == 1:
                self.entryPriceL1 = leg_entry_price
            else:
                self.entryPriceL2 = leg_entry_price
            setattr(self, leg_status, 'open')
            self.entry_price = {
                leg_data.get('instrument'): {leg_entry_price: leg_data.get('quantity')}
            }
            try:
                success, message = DbManager.save_leg(self.user_email, leg_number, leg_data, "open", leg_entry_price, leg_orderId)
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

        leg_orderId, leg_exit_price, status = self.place_order('BUY', **leg_data)
        if status:
            self.exit_price = {
                leg_data['instrument']: {leg_exit_price: leg_data['quantity']}
            }
            setattr(self, leg_status, 'closed')

            try:
                success, message = DbManager.save_leg(self.user_email, leg_number, leg_data, "close", leg_exit_price, leg_orderId)
                leg_data.clear()  # Clear leg data after closing and saving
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

    def select_nearest_price_leg(self):
        try:
            existing_leg = self.get_open_leg()

            if 'CE' in existing_leg:
                existing_leg_price = self.ce_prices.get(existing_leg)
                opposite_type_prices = self.pe_prices
            else:
                existing_leg_price = self.pe_prices.get(existing_leg)
                opposite_type_prices = self.ce_prices

            if existing_leg_price is None:
                print("Existing leg price is None. Cannot proceed.")
                return None

            print(f"Existing leg price: {existing_leg_price}")

            nearest_instrument, nearest_price = max(
                ((instrument, price) for instrument, price in opposite_type_prices.items()
                 if price is not None and isinstance(price, (int, float)) and price <= existing_leg_price),
                key=lambda x: x[1],
                default=(None, None)
            )

            if nearest_instrument is None:
                print("No suitable new leg instrument found with LTP less than or equal to the existing leg.")
                return None

            print(f"Selected new leg instrument: {nearest_instrument} with LTP: {nearest_price}")
            return nearest_instrument, nearest_price

        except Exception as e:
            logger.error(f"Error in select_nearest_price_leg: {str(e)}")
            return None

    def adjustment_profit_leg(self):
        print("Adjusting profit leg")

        ltpL1 = self.get_ltp_with_retry(self.leg1_data['instrument'])
        ltpL2 = self.get_ltp_with_retry(self.leg2_data['instrument'])

        if ltpL1 is None or ltpL2 is None:
            print("Failed to retrieve LTP after maximum retries. Aborting adjustment.")
            return False

        print(self.leg1_data['instrument'], "price:", ltpL1, self.leg2_data['instrument'], "price:", ltpL2)

        if ltpL1 >= float(self.order_data['adjustement']) * ltpL2:
            self.close_leg(2)
            new_leg_instrument, new_price = self.select_nearest_price_leg()
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL1']
                instrumentL2 = new_leg_instrument
                quantityL2 = new_quantity
                orderTypeL2 = self.order_type['orderTypeL1']
                productTypeL2 = self.order_type['productTypeL1']
                self.leg2_data = {
                    'instrument': instrumentL2,
                    'orderType': orderTypeL2,
                    'productType': productTypeL2,
                    'quantity': quantityL2
                }

                status = self.open_new_leg()
                if status is False:
                    print("Error opening new leg.")
            return True

        if ltpL2 >= float(self.order_data['adjustement']) * ltpL1:
            self.close_leg(1)
            new_leg_instrument, new_price = self.select_nearest_price_leg()
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL2']
                instrumentL1 = new_leg_instrument
                quantityL1 = new_quantity
                orderTypeL1 = self.order_type['orderTypeL2']
                productTypeL1 = self.order_type['productTypeL2']
                self.leg1_data = {
                    'instrument': instrumentL1,
                    'orderType': orderTypeL1,
                    'productType': productTypeL1,
                    'quantity': quantityL1
                }
                status = self.open_new_leg()
                if status is False:
                    print("Error opening new leg.")
            return True
        return False

    def get_ltp_with_retry(self, instrument):
        max_retries = 3
        retry_delay = 1  # seconds
        for attempt in range(max_retries):
            if 'CE' in instrument:
                ltp = self.ce_prices.get(instrument)
            else:
                ltp = self.pe_prices.get(instrument)
            if ltp is not None:
                return ltp
            print(
                f"Attempt {attempt + 1}: LTP retrieval failed for {instrument}. Retrying in {retry_delay} second(s)...")
            time.sleep(retry_delay)
        return None

    def adjustment_loss_leg(self):
        print("Adjusting loss leg")

        ltpL1 = self.get_ltp_with_retry(self.leg1_data['instrument'])
        ltpL2 = self.get_ltp_with_retry(self.leg2_data['instrument'])

        if ltpL1 is None or ltpL2 is None:
            print("Failed to retrieve LTP after maximum retries. Aborting adjustment.")
            return False

        print(self.leg1_data['instrument'], "price:", ltpL1, self.leg2_data['instrument'], "price:", ltpL2)

        if ltpL1 >= float(self.order_data['adjustement']) * ltpL2:
            self.close_leg(1)
            new_leg_instrument, new_price = self.select_nearest_price_leg()
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL1']
                instrumentL1 = new_leg_instrument
                quantityL1 = new_quantity
                orderTypeL1 = self.order_type['orderTypeL1']
                productTypeL1 = self.order_type['productTypeL1']
                self.leg1_data = {
                    'instrument': instrumentL1,
                    'orderType': orderTypeL1,
                    'productType': productTypeL1,
                    'quantity': quantityL1
                }
                status = self.open_new_leg()
                if status is False:
                    print("Error opening new leg.")
            return True

        if ltpL2 >= float(self.order_data['adjustement']) * ltpL1:
            self.close_leg(2)
            new_leg_instrument, new_price = self.select_nearest_price_leg()
            print(new_leg_instrument, new_price)
            if new_leg_instrument:
                new_lot_size = get_lot_size(new_leg_instrument)
                new_quantity = new_lot_size * self.order_data['lotsL2']
                instrumentL2 = new_leg_instrument
                quantityL2 = new_quantity
                orderTypeL2 = self.order_type['orderTypeL2']
                productTypeL2 = self.order_type['productTypeL2']
                self.leg2_data = {
                    'instrument': instrumentL2,
                    'orderType': orderTypeL2,
                    'productType': productTypeL2,
                    'quantity': quantityL2
                }
                status = self.open_new_leg()
                if status is False:
                    print("Error opening new leg.")
            return True
        return False
    
    def update_pnl(self):
        self.calculate_unrealized_pnl()
        self.calculate_realized_pnl()
        # print(f"Realized P&L: {self.realized_pnl}")
        # print(f"Unrealized P&L: {self.unrealized_pnl}")
        self.total_pnl = self.realized_pnl + self.unrealized_pnl
        print(f"Current P&L - Realized: {self.realized_pnl}, Unrealized: {self.unrealized_pnl}, Total: {self.total_pnl}")

    def calculate_unrealized_pnl(self):
        self.unrealized_pnl = 0
        if self.leg1_status == 'open':
            if "CE" in self.leg1_data['instrument']:
                current_price = self.ce_prices.get(self.leg1_data['instrument'])
            else:
                current_price = self.pe_prices.get(self.leg1_data['instrument'])
            if not current_price:
                logger("LTP not found for leg 1 unrealized PNL")
            else:
                self.unrealized_pnl += (float(self.order_data['entryPriceL1']) - current_price) * float(self.leg1_data['quantity'])

        if self.leg2_status == 'open':
            if "CE" in self.leg1_data['instrument']:
                current_price = self.ce_prices.get(self.leg1_data['instrument'])
            else:
                current_price = self.pe_prices.get(self.leg1_data['instrument'])
            if not current_price:
                logger("LTP not found for leg 1 unrealized PNL")
            else:
                self.unrealized_pnl += (float(self.order_data['entryPriceL1']) - current_price) * float(
                    self.leg1_data['quantity'])

    def calculate_realized_pnl(self):
        try:
            for instrument, entry_data in self.entry_price.items():
                if instrument in self.exit_price:
                    entry_price, entry_quantity = next(iter(entry_data.items()))
                    exit_price, exit_quantity = next(iter(self.exit_price[instrument].items()))
                
                    self.realized_pnl += - (float(exit_price) * float(exit_quantity)) + (float(entry_price) * float(entry_quantity))
        except Exception as e:
            print(f"Error calculating realized PNL: {e}")

        print(f"Realized PNL: {self.realized_pnl}")

    def check_target_or_stoploss(self):
        target = self.order_data['target']
        max_loss = self.order_data['maxLoss']

        if target['type'] == 'Percentage':
            total_entry_value = float(self.entryPriceL1) * float(self.leg1_data['quantity']) + float(self.entryPriceL2) * float(self.leg2_data['quantity'])
            target_value = total_entry_value * (target['value'] / 100)
        else:  # MTM
            target_value = target['value']

        if max_loss['type'] == 'Percentage':
            total_entry_value = float(self.entryPriceL1) * float(self.leg1_data['quantity']) + float(self.entryPriceL2) * float(self.leg2_data['quantity'])
            max_loss_value = total_entry_value * (max_loss['value'] / 100)
        else:  # MTM
            max_loss_value = max_loss['value']

        if self.total_pnl >= target_value:
            print(f"Target reached: {self.total_pnl}")
            return True
        elif self.total_pnl <= -max_loss_value:
            print(f"Stop loss reached: {self.total_pnl}")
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
    # If the instrument starts with "SENSEX", return it as is
    if instrument.startswith("SENSEX"):
        return instrument

    month_map = {
        'JAN': '1', 'FEB': '2', 'MAR': '3', 'APR': '4',
        'MAY': '5', 'JUN': '6', 'JUL': '7', 'AUG': '8',
        'SEP': '9', 'OCT': '10', 'NOV': '11', 'DEC': '12'
    }

    last_expiry_days = {
        'BANKNIFTY': 'wednesday',
        'NIFTY': 'thursday',
        'FINNIFTY': 'tuesday',
        'SENSEX': 'friday',
        'default': 'thursday'
    }

    def get_last_expiry_date(year, month, day_name):
        last_day = datetime(year, month + 1, 1) - timedelta(days=1)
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

        month_num = int(month_map[month.upper()])
        year_num = int('20' + year)
        day_num = int(day)

        last_expiry_day_name = last_expiry_days.get(symbol, last_expiry_days['default'])
        last_expiry_date = get_last_expiry_date(year_num, month_num, last_expiry_day_name)
        
        if datetime(year_num, month_num, day_num) == last_expiry_date:
            new_format = f"{symbol}{year}{month.upper()}{strike_price}{option_type}"
        else:
            new_format = f"{symbol}{year}{month_num}{day}{strike_price}{option_type}"

        return new_format

    except ValueError as e:
        print(f"Error: {e}")
        return None
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return None

def exchange_of_instrument(instrument):
    if instrument.startswith("SENSEX"):
        return "BSE"
    else:
        return "NSE"    
