# strategy3.py
from .xts.xts import XTS, Order
from datetime import datetime, timedelta
import json, os, sqlite3, re
from logzero import logger
from typing import Set
from .websocket_angelone_FnO.websocket_call import WebsocketCall


script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'websocket_angelone_FnO', 'scrip_master.db')

class Strategy3():
    def __init__(self, instrument_initials=None ) :
        # self.ws = AngelWebSocketClient()
        self.root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        self.credentials_dir = os.path.join(self.root_dir, 'credentials')
        self.session_file = os.path.join(self.credentials_dir, 'session.json')
        self.credentials_file = os.path.join(self.credentials_dir, 'creds.json')
        self.credentials = self.load_credentials()
        self.apiKey = self.credentials.get("apiKey")
        self.secretKey = self.credentials.get("secretKey")
        self.token = None
        self.jainam_instance = None 
        self.order_data = None 
        self.jainam_instance = None
        self.leg1 = None
        self.leg2 = None
        self.leg1_status = 'closed'
        self.leg2_status = 'closed' 
        self.order_data = {}
        self.leg1_data = {}
        self.leg2_data = {}
        self.instrument_initials = instrument_initials
        self.load_credentials()
        self.load_session()
        self.login()

    # load credentials from the credentials file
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
                self.timestamp = datetime.fromisoformat(data.get('timestamp'))
                print(f"Loaded session token: {self.token} at {self.timestamp}")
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

    # login to the Jainam API if the token is not present or expired
    def login(self):
        if self.token and self.timestamp:
            elapsed_time = datetime.now() - self.timestamp
            if elapsed_time < timedelta(hours=10):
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
    def get_order_from_frontend(self, frontend_order):
        # Common
        entryTime = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        adjustement = int(frontend_order['adjustement'][:-1])  # 1.5x, 2.0x, 2.5x, 3.0x
        adjustmentCycle = frontend_order['adjustmentCycle']
        maxLoss = frontend_order['maxLoss']
        target = frontend_order['target']
        exitTime = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")
        
        # Leg 1
        instrumentL1 = frontend_order['leg1']['instrument']
        entryPriceL1 = get_ltp(instrumentL1)
        orderTypeL1 = frontend_order['leg1']['orderType']
        productTypeL1 = frontend_order['leg1']['orderType2'] 
        instrumentL1_lot_size = get_lot_size(instrumentL1)   
        lotsL1 = frontend_order['leg1']['lots']
        quantityL1 = lotsL1 * instrumentL1_lot_size

        # Leg 2
        instrumentL2 = frontend_order['leg2']['instrument']
        entryPriceL2 = get_ltp(instrumentL2)
        orderTypeL2 = frontend_order['leg2']['orderType']
        productTypeL2 = frontend_order['leg2']['orderType2']
        instrumentL2_lot_size = get_lot_size(instrumentL2)
        lotsL2 = frontend_order['leg2']['lots']
        quantityL2 = lotsL2 * instrumentL2_lot_size

        initial_alphaL1 = self.get_initial_alpha(instrumentL1)
        initial_alphaL2 = self.get_initial_alpha(instrumentL2)

        if initial_alphaL1 != initial_alphaL2:
            return False, "Initial alphabets of the instruments do not match."
        
        self.order_data = {
            'entryTime': entryTime,
            'adjustement': adjustement,
            'adjustmentCycle': adjustmentCycle,
            'maxLoss': maxLoss,
            'target': target,
            'exitTime': exitTime,
        }

        self.leg1_data = {
            'instrument': instrumentL1,
            'orderType': orderTypeL1,
            'productType': productTypeL1,
            'quantity': quantityL1,
            'entryPrice': entryPriceL1
        }

        self.leg2_data = {
            'instrument': instrumentL2,
            'orderType': orderTypeL2,
            'productType': productTypeL2,
            'quantity': quantityL2,
            'entryPrice': entryPriceL2
        }

        return entryPriceL1, entryPriceL2

    def get_initial_alpha(self, instrument):
            match = re.match(r"^[A-Za-z]+", instrument)
            match = match.group(0) if match else ""
            self.instrument_initials = match
            return match

    # starts the strategy
    def start(self, frontend_order):
        if any(credential is None for credential in [self.token, self.apiKey, self.secretKey]):
            print("Check login credentials.")
            return

        print("Starting strategy")
        openL1 = self.open_leg1()
        openL2 = self.open_leg2()

        if openL1 is None: 
            print("Error opening legs. Exiting.")
            return
        if openL2 is None:  
            print("Error opening legs. Exiting.")
            return
        
        self.get_order_from_frontend(frontend_order)
        if self.order_data['adjustmentCycle'] == 'Cycle 1':
            self.cycle(4)
        elif self.order_data['adjustmentCycle'] == 'Cycle 2':
            self.cycle(3)
        elif self.order_data['adjustmentCycle'] == 'Cycle 3':
            self.cycle(2)

    # places the order for the legs

    def open_leg1(self):
        instrumentL1 = self.order_data.get('instrumentL1')
        orderTypeL1 = self.order_data.get('orderTypeL1')
        productTypeL1 = self.order_data.get('productTypeL1')
        quantityL1 = self.order_data.get('quantityL1')

        if not all([instrumentL1, orderTypeL1, productTypeL1, quantityL1]):
            print("Error: Missing order data.")
            return None

        leg1_orderId = self.place_order('SELL', instrumentL1, orderTypeL1, productTypeL1, quantityL1)
        if leg1_orderId:
            self.leg1 = self.order_data['instrumentL1']
            self.leg1_status = 'open'
        return leg1_orderId

    def open_leg2(self):    
        instrumentL2 = self.order_data.get('instrumentL2')
        orderTypeL2 = self.order_data.get('orderTypeL2')
        productTypeL2 = self.order_data.get('productTypeL2')
        quantityL2 = self.order_data.get('quantityL2')

        if not all([instrumentL2, orderTypeL2, productTypeL2, quantityL2]):
            print("Error: Missing order data.")
            return None

        leg2_orderId = self.place_order('SELL', instrumentL2, orderTypeL2, productTypeL2, quantityL2)
        if leg2_orderId:
            self.leg2 = self.order_data['instrumentL2']
            self.leg2_status = 'open'
        return leg2_orderId

    def closing_leg1(self):
        instrumentL1 = self.order_data.get('instrumentL1')
        orderTypeL1 = self.order_data.get('orderTypeL1')
        productTypeL1 = self.order_data.get('productTypeL1')
        quantityL1 = self.order_data.get('quantityL1')

        if not all([instrumentL1, orderTypeL1, productTypeL1, quantityL1]):
            print("Error: Missing order data.")
            return None

        leg1_orderId = self.place_order('BUY', instrumentL1, orderTypeL1, productTypeL1, quantityL1)
        if leg1_orderId:
            self.leg1_status = 'closed'
        return leg1_orderId

    def closing_leg2(self):
        instrumentL2 = self.order_data.get('instrumentL2')
        orderTypeL2 = self.order_data.get('orderTypeL2')
        productTypeL2 = self.order_data.get('productTypeL2')
        quantityL2 = self.order_data.get('quantityL2')

        if not all([instrumentL2, orderTypeL2, productTypeL2, quantityL2]):
            print("Error: Missing order data.")
            return None

        leg2_orderId = self.place_order('BUY', instrumentL2, orderTypeL2, productTypeL2, quantityL2)
        if leg2_orderId:
            self.leg2_status = 'closed'
        return leg2_orderId


    def place_order(self, transactionType, instrument, orderType, productType, quantity):
        current_datetime = datetime.now().strftime("%Y%m%d%H%M%S%f") # current time in milliseconds
        uniqueOrderId = (instrument + current_datetime)[-18:] 
        
        leg1_order = {
            "transactionType": transactionType,
            "tradingSymbol": instrument,
            "exchange": "NSE",
            "segment": "FO",
            "orderType": orderType,
            "productType": productType,
            "price": 0,
            "quantity": quantity,
            "discQuantity": 0,
            "duration": "IOC",  # IOC, DAY
            "stopLossPrice": 0,
            "uniqueOrderId": uniqueOrderId
        }
        orderL1 = Order(**leg1_order)

        try:
            result = self.jainam_instance.placeOrder(order=orderL1, clientID="*****").to_dict()
            if result.get('status') != 0:
                orderId = result['orderId']
                return orderId
            else:
                print("Error placing order for leg")
                return None
        except Exception as error:
            print("An error occurred while placing order for leg:", error)
            return None
        
    def update_order_data(self, leg_number, instrument, quantity):
        if leg_number == 1:
            self.order_data['instrumentL1'] = instrument
            self.order_data['quantityL1'] = quantity
        elif leg_number == 2:
            self.order_data['instrumentL2'] = instrument
            self.order_data['quantityL2'] = quantity

    def clear_leg_data(self, leg_number):
        if leg_number == 1:
            self.order_data['instrumentL1'] = None
            self.order_data['quantityL1'] = None
        elif leg_number == 2:
            self.order_data['instrumentL2'] = None
            self.order_data['quantityL2'] = None

    def open_new_leg(self, instrument, quantity):
        if self.leg1_status == 'closed':
            self.update_order_data(1, instrument, quantity)
            order_id = self.open_leg1()
            if order_id:
                self.leg1_status = 'open'
            return order_id
        elif self.leg2_status == 'closed':
            self.update_order_data(2, instrument, quantity)
            order_id = self.open_leg2()
            if order_id:
                self.leg2_status = 'open'
            return order_id
        else:
            print("Both legs are already open. Cannot open new leg.")
            return None

    def close_leg(self, leg_number):
        if leg_number == 1 and self.leg1_status == 'open':
            order_id = self.closing_leg1()
            if order_id:
                self.leg1_status = 'closed'
                self.clear_leg_data(1)
            return order_id
        elif leg_number == 2 and self.leg2_status == 'open':
            order_id = self.closing_leg2()
            if order_id:
                self.leg2_status = 'closed'
                self.clear_leg_data(2)
            return order_id
        else:
            print(f"Leg {leg_number} is not open. Cannot close.")
            return None

    def get_open_leg(self):
        if self.leg1_status == 'open':
            return self.order_data['instrumentL1']
        elif self.leg2_status == 'open':
            return self.order_data['instrumentL2']
        else:
            return None

    def get_closed_leg(self):
        if self.leg1_status == 'closed':
            return self.order_data['instrumentL1']
        elif self.leg2_status == 'closed':
            return self.order_data['instrumentL2']
        else:
            return None

    def select_nearest_price_leg(self):
        existing_leg = self.get_open_leg()
        if not existing_leg:
            print("No open leg found. Cannot select new leg.")
            return None

        existing_leg_price = get_ltp(existing_leg)
        
        new_leg_instruments = self.find_new_instruments()
        if not new_leg_instruments:
            print("No new leg instruments found.")
            return None
        
        new_leg_prices = {instrument: get_ltp(instrument) for instrument in new_leg_instruments}

        suitable_instruments = [
            (instrument, price) 
            for instrument, price in new_leg_prices.items() 
            if price <= existing_leg_price
        ]

        if not suitable_instruments:
            print("No suitable new leg instrument found with LTP less than or equal to the existing leg.")
            return None

        nearest_instrument, nearest_price = max(suitable_instruments, key=lambda x: x[1])
        
        print(f"Selected new leg instrument: {nearest_instrument} with LTP: {nearest_price}")
        
        return nearest_instrument, nearest_price
           

    def extract_date_from_symbol(self, symbol: str) -> datetime:
        start_pos = len(self.instrument_initials)
        date_str = symbol[start_pos:start_pos + 7] 
        try:
            return datetime.strptime(date_str, "%d%b%y")
        except ValueError:
            return datetime.min 

    def filter_symbols_by_date(self, symbols: Set[str]) -> Set[str]:
        today = datetime.today()
        filtered_symbols = {
            symbol for symbol in symbols
            if self.extract_date_from_symbol(symbol) > today
        }
        return filtered_symbols

    def find_new_instruments(self) -> Set[str]:
        symbols = get_matching_names(self.instrument_initials)
        filtered_symbols = self.filter_symbols_by_date(symbols)
        return list(filtered_symbols)
                
        
    # dynamic cycle
    def cycle(self, no_of_adjustments):
        print(f"Executing Cycle{5-int(no_of_adjustments)}")
        true_count = 0
        max_true_count = int(no_of_adjustments)
        adjustments = 0

        while true_count < max_true_count:
            adjustments += 1
            print(f"adjustment - {adjustments}")
            if self.adjustment_profit_leg():
                true_count += 1
                print(f"Adjustment successful. True count: {true_count}")
                if true_count >= max_true_count:
                    print(f"Reached {max_true_count} successful adjustments. Exiting cycle.")
                    break
            else:
                print("Adjustment not needed or unsuccessful.")
            # Optional: to prevent infinite loop
            if adjustments >= 1000: 
                print("Reached maximum allowed iterations. Exiting cycle.")
                break
        print(f"Cycle 1 completed. Total successful adjustments: {true_count}")
        
        while True:
            if self.adjustment_loss_leg():
                print("Adjustment successful.")
            else:
                print("Adjustment not needed or unsuccessful.")
         
            if adjustments >= 1000:
                print("Reached maximum allowed iterations. Exiting cycle.")
                break

    # adjustment methods
    def adjustment_profit_leg(self):
        print("Adjusting profit leg")

        ltpL1 = get_ltp(self.order_data['instrumentL1'])
        ltpL2 = get_ltp(self.order_data['instrumentL2'])

        if ltpL1 >= self.order_data['adjustment'] * self.order_data['entryPriceL1']:
            self.close_leg(self.order_data['instrumentL1'])
            self.open_new_leg(self.near_l2, self.quantity_what) #??
            return True

        if ltpL2 >= self.order_data['instrumentL1'] * self.order_data['entryPriceL2']:
            self.close_new_leg(self.order_data['instrumentL2'])
            self.open_new_leg(self.near_l1, self.quanity_what) #??
            return True

        return False

    def adjustment_loss_leg(self):
        print("Adjusting loss leg")
    
        ltpL1 = self.get_ltp(self.order_data['instrumentL1'])
        ltpL2 = self.get_ltp(self.order_data['instrumentL2'])

        if ltpL1 <= self.order_data['adjustment'] * self.entryPriceL1:
            self.close_new_leg(self.order_data['instrumentL1'])
            self.open_new_leg(self.near_l2, self.order_data['quantityL1'])
            return True

        if ltpL2 <= self.order_data['adjustment'] * self.entryPriceL2:
            self.close_new_leg(self.order_data['instrumentL2'])
            self.open_new_leg(self.near_l2, self.quantity_what) #?? 
            return True

        return False


def get_lot_size(instrument):
    try:
        with sqlite3.connect(db_filename) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT LotSize FROM angelOne_scrip_data WHERE Symbol = ?", (instrument,))
            result = cursor.fetchone()
        if result:
            lotSize = result[0]
            logger.info(f"{instrument} lot size: {lotSize}")
            return lotSize
        else:
            logger.info(f"No symbol found for token {instrument}")
            return ""
    except sqlite3.Error as e:
        logger.error(f"Database error: {e}")
        return ""
    
def get_matching_names(symbol: str) -> Set[str]:
    conn = sqlite3.connect(db_filename) 
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Symbol LIKE ? OR Name LIKE ?", (f'{symbol}%', f'% {symbol}%'))
        results = set(row[0] for row in cursor.fetchall())
        return results
    finally:
        conn.close()

def get_ltp(instrument):
    websocket_client = WebsocketCall()
    success, message = websocket_client.subscribe(instrument)
    if not success:
        return None
    
    ltp = websocket_client.angel_client.get_ltp(instrument)
    if ltp:
        stockSymbol = ltp.get('stockSymbol')
        last_traded_price = ltp.get('last_traded_price')
        if stockSymbol == instrument:
            return last_traded_price
    return None



