from core.xts.xts import XTS, Order
from core.websocket_angelone_FnO.websocket_angelone_FnO import AngelWebSocketClient
from datetime import datetime, timedelta
import json, os
from core.decorators import extract_keys


class Strategy3():
    def __init__(self) -> None:
        self.ws = AngelWebSocketClient()
        self.apiKey = None
        self.secretKey = None
        self.token = None
        self.jainam_instance = None 
        self.order_data = None 
        self.jainam_instance = None
        self.load_credentials()
        self.load_session()
        self.login()

    # load credentials from the credentials file
    def load_credentials(self):
        credentials_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'credentials', 'creds.json')
        try:
            with open(credentials_path) as file:
                data = json.load(file)
                self.apiKey = data.get('apiKey')
                self.secretKey = data.get('secretKey')
                print(data)
        except FileNotFoundError:
            print(f"Credentials file not found at {credentials_path}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the credentials file at {credentials_path}")
        except KeyError as e:
            print(f"Missing key in the credentials file: {e}")

    # load session token from the session file
    def load_session(self):
        session_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'credentials', 'session.json')
        try:
            with open(session_path) as file:
                data = json.load(file)
                self.token = data.get('token')
                self.timestamp = datetime.fromisoformat(data.get('timestamp'))
                print(f"Loaded session token: {self.token} at {self.timestamp}")
        except FileNotFoundError:
            print(f"Session file not found at {session_path}")
        except json.JSONDecodeError:
            print(f"Error decoding JSON from the session file at {session_path}")
        except KeyError as e:
            print(f"Missing key in the session file: {e}")

    # save session token to the session file
    def save_session(self):
        session_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'credentials', 'session.json')
        try:
            with open(session_path, 'w') as file:
                data = {
                    'token': self.token,
                    'timestamp': datetime.now().isoformat()
                }
                json.dump(data, file)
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
    def get_order_from_frontend(self, frontend_order) :
        # common
        entryTime = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        adjustement = int(frontend_order['adjustement'][:-1]) # 1.5x, 2.0x, 2.5x, 3.0x
        adjustmentCycle =  frontend_order['adjustmentCycle']
        maxLoss = frontend_order['maxLoss']
        target = frontend_order['target']
        exitTime = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")
        
        # leg 1
        instrumentL1 = frontend_order['leg1']['instrument']
        orderTypeL1 = frontend_order['leg1']['orderType']
        productTypeL1 = frontend_order['leg1']['orderType2'] 

        instrumentL1_lot_size = self.get_lot_size(instrumentL1)   
        lotsL1 = frontend_order['leg1']['lots']
        quantityL1 = lotsL1 * instrumentL1_lot_size

        # leg 2
        instrumentL2 = frontend_order['leg2']['instrument']
        orderTypeL2 = frontend_order['leg2']['orderType']
        productTypeL2 = frontend_order['leg2']['orderType2']

        instrumentL2_lot_size = self.ws.get_lot_size(instrumentL2)
        lotsL2 = frontend_order['leg2']['lots']
        quantityL2 = lotsL2 * instrumentL2_lot_size
        
        self.order_data = {
            'entryTime': entryTime,
            'instrumentL1': instrumentL1,
            'orderTypeL1': orderTypeL1,
            'productTypeL1': productTypeL1,
            'quantityL1': quantityL1,
            'instrumentL2': instrumentL2,
            'orderTypeL2': orderTypeL2,
            'productType2': productTypeL2,
            'quantityL2': quantityL2,
            'adjustement': adjustement,
            'adjustmentCycle': adjustmentCycle,
            'maxLossPercentage': maxLoss['value'] if maxLoss['type'] == 'Percentage' else None,
            'maxLossMTM': maxLoss['value'] if maxLoss['type'] == 'MTM' else None,
            'targetPercentage': target['value'] if target['type'] == 'Percentage' else None,
            'targetMTM': target['value'] if target['type'] == 'MTM' else None,
            'exitTime': exitTime
        }

    # starts the strategy
    def start(self, frontend_order):
        if any(credential is None for credential in [self.token, self.apiKey, self.secretKey]):
            print("Check login credentials.")
            return

        print("Starting strategy")
        openL1, openL2 = self.open_legs()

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
    def open_legs(self):
        leg1_orderId = self.place_order('SELL', self.order_data['instrumentL1'], self.order_data['orderTypeL1'], self.order_data['productTypeL1'], self.order_data['quantityL1'])
        leg2_orderId = self.place_order('SELL', self.order_data['instrumentL1'], self.order_data['orderTypeL1'], self.order_data['productTypeL1'], self.order_data['quantityL1'])
        return leg1_orderId, leg2_orderId

    def closing_leg(self):
        leg1 = self.place_order('BUY', self.order_data['instrumentL1'], self.order_data['orderTypeL1'], self.order_data['productTypeL1'], self.order_data['quantityL1'])
        leg2 = self.place_order('BUY', self.order_data['instrumentL1'], self.order_data['orderTypeL1'], self.order_data['productTypeL1'], self.order_data['quantityL1'])
        return leg1, leg2

    def place_order(self, transactionType, instrument, orderType, productType, quantity):
        print("Placing order for Leg 1")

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
        
    def open_new_leg(self):
        instrument = self.order_data['instrumentL2']    
        current_datetime = datetime.now().strftime("%Y%m%d%H%M%S%f") # current time in milliseconds
        uniqueOrderId = (instrument + current_datetime)[-18:] 
        new_leg = {
            "transactionType": "SELL", 
            "tradingSymbol": instrument, # ?
            "exchange": "NSE",
            "segment": "FO",
            "orderType": self.order_data['orderTypeL2'], # ?
            "productType": self.order_data['productType2'], # ?
            "price": 0,
            "quantity": self.order_data['quantityL2'], # ? 
            "discQuantity": 0,
            "duration": "IOC",  # IOC, DAY
            "stopLossPrice": 0,
            "uniqueOrderId": uniqueOrderId
        }
        order_newleg = Order(**new_leg)
        print("Opening new leg")
        try:
            result_newleg = self.jainam_instance.placeOrder(order=order_newleg, clientID="*****").to_dict()
            if result_newleg.get('status') != 0:
                self.orderId_newleg = result_newleg['orderId']
                return True, self.orderId_newleg
            else:
                print("Error placing order for new leg")
                return False, None
        except Exception as error:
            print("An error occurred while placing order for new leg:", error)
            return False, None

    def close_new_leg(self):    
        print("Closing new leg")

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

        ltpL1 = self.get_ltp(self.order_data['instrumentL1'])
        ltpL2 = self.get_ltp(self.order_data['instrumentL2'])

        if ltpL1 >= self.order_data['adjustment'] * self.entryPriceL1:
            self.close_new_leg(self.order_data['instrumentL1'])
            self.open_new_leg(self.near_l2, self.quantity_what) #??
            return True

        if ltpL2 >= self.order_data['instrumentL1'] * self.entryPriceL2:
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

    def get_ltp(self, instrument):
        # will come from websocket
        return self.ws.get_ltp(instrument)
    
    def get_lot_size(self, instrument):
        # will come from .db
        pass
    

    

    