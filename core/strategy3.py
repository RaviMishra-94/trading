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

    def get_order_from_frontend(self, frontend_order) :
        # common
        entryTime = datetime.strptime(frontend_order['entryTime'], "%Y-%m-%dT%H:%M:%S")
        
        # leg 1
        instrumentL1 = frontend_order['leg1']['instrument']
        orderTypeL1 = frontend_order['leg1']['orderType']
        productTypeL1 = frontend_order['leg1']['orderType2'] 

        instrumentL1_lot_size = self.ws.get_lot_size(instrumentL1)   
        lotsL1 = frontend_order['leg1']['lots']
        quantityL1 = lotsL1 * instrumentL1_lot_size

        # leg 2
        instrumentL2 = frontend_order['leg2']['instrument']
        orderTypeL2 = frontend_order['leg2']['orderType']
        productTypeL2 = frontend_order['leg2']['orderType2']

        instrumentL2_lot_size = self.ws.get_lot_size(instrumentL2)
        lotsL2 = frontend_order['leg2']['lots']
        quantityL2 = lotsL2 * instrumentL2_lot_size
        
        # common
        adjustement = int(frontend_order['adjustement'][:-1]) # 1.5x, 2.0x, 2.5x, 3.0x

        if frontend_order['adjustmentCycle'] == 'Cycle1':
            adjustmentCycle = 1
        elif frontend_order['adjustmentCycle'] == 'Cycle2':
            adjustmentCycle = 2
        elif frontend_order['adjustmentCycle'] == 'Cycle3':
            adjustmentCycle = 3

        maxLoss = frontend_order['maxLoss']
        target = frontend_order['target']
        exitTime = datetime.strptime(frontend_order['exitTime'], "%Y-%m-%dT%H:%M:%S")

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

    def start(self, frontend_order):
        if self.token is None:
            print("No token found, exiting.")
            return
        
        print("Starting strategy")

        self.get_order_from_frontend(frontend_order)

        if self.order_data['adjustmentCycle'] == 1:
            self.cycle1()
        elif self.order_data['adjustmentCycle'] == 2:
            self.cycle2()
        elif self.order_data['adjustmentCycle'] == 3:
            self.cycle3()

    def open_leg1(self):
        self.place_leg1_order('SELL')

    def closing_leg1(self):
        self.place_leg2_order('BUY')

    def open_leg2(self):
        self.place_leg2_order('SELL')

    def closing_leg2(self):
        self.place_leg2_order('BUY')

    def place_leg1_order(self, transactionType):
        print("Placing order for Leg 1")
        
        leg1_order = {
            "transactionType": transactionType,
            "tradingSymbol": self.order_data['instrumentL1'],
            "exchange": "NSE",
            "segment": "FO",
            "orderType": self.order_data['orderTypeL1'],
            "productType": self.order_data['productTypeL1'],
            "price": 0,
            "quantity": self.order_data['quantityL1'],
            "discQuantity": 0,
            "duration": "IOC",  # IOC, DAY
            "stopLossPrice": 0,
            "uniqueOrderId": "rv190724BLM"
        }
        orderL1 = Order(**leg1_order)

        try:
            resultL1 = self.jainam_instance.placeOrder(order=orderL1, clientID="*****").to_dict()
            if resultL1.get('status') != 0:
                self.orderIdL1 = resultL1['orderId']
                return True, self.orderIdL1
            else:
                print("Error placing order for leg 1")
                return False, None
        except Exception as error:
            print("An error occurred while placing order for leg 1:", error)
            return False, None

    def place_leg2_order(self, transactionType):
        print("Placing order for Leg 2")
        
        leg2_order = {
            "transactionType": transactionType,
            "tradingSymbol": self.order_data['instrumentL2'],
            "exchange": "NSE",
            "segment": "FO",
            "orderType": self.order_data['orderTypeL2'],
            "productType": self.order_data['productType2'],
            "price": 0,
            "quantity": self.order_data['quantityL2'],
            "discQuantity": 0,
            "duration": "IOC",  # IOC, DAY
            "stopLossPrice": 0,
            "uniqueOrderId": "rv190724BLM"
        }
        orderL2 = Order(**leg2_order)

        try:
            resultL2 = self.jainam_instance.placeOrder(order=orderL2, clientID="*****").to_dict()
            if resultL2.get('status') != 0:
                self.orderIdL2 = resultL2['orderId']
                return True, self.orderIdL2
            else:
                print("Error placing order for leg 2")
                return False, None
        except Exception as error:
            print("An error occurred while placing order for leg 2:", error)
            return False, None

    # def place_initial_legs(self):
    #     print("Opening legs")
        
    #     leg1_result = self.place_leg1_order()
    #     leg2_result = self.place_leg2_order()

    #     return {
    #         "leg1": {"success": leg1_result[0], "orderId": leg1_result[1]},
    #         "leg2": {"success": leg2_result[0], "orderId": leg2_result[1]}
    #     }

    def open_new_leg(self):
        print("Opening new leg")

    def close_new_leg(self):    
        print("Closing new leg")
        
    def cycle1(self):
        print("Executing Cycle 1")

        for i in range(4): # Adjustment 1,2,3,4
            self.adjustment_profit_leg()
            profit = self.check_profit()
            if profit >= self.order_data['adjustment']:
                self.close_leg()
                self.open_new_leg()

        self.adjustment_loss_leg() # Adjustment 5

        

    def cycle2(self):
        print("Executing Cycle 2")

        adjustment_count = 0    
        for i in range(4): # Adjustment 1,2,3
            self.adjustment_profit_leg()
            profit = self.check_profit()
            if profit >= self.order_data['adjustment']:
                self.close_leg()
                self.open_new_leg()

        self.adjustment_loss_leg() # Adjustment 4

    def cycle3(self):
        print("Executing Cycle 3")

        for i in range(4): # Adjustment 1,2
            self.adjustment_profit_leg()
            profit = self.check_profit()
            if profit >= self.order_data['adjustment']:
                self.close_leg()
                self.open_new_leg()

        self.adjustment_loss_leg() # Adjustment 3

    

    