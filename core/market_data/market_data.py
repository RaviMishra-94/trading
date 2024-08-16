import os
import json
import pyotp
from datetime import datetime, timezone
from core.angelone.angelone import AngelOne
from core.body import Order
from logzero import logger
# from common.log_config import market_data_angelone_logger as logger

class GetMarketData:
    def __init__(self):
        self.market_data_dir = "market_data/utils"
        self.login_data_file = "login_data.json"
        self.credentials_file = "login_credentials.json"
        self.credentials = self.load_credentials()
        self.apiKey = self.credentials.get("apiKey")
        self.client_code = self.credentials.get("client_code")
        self.password = self.credentials.get("password")
        self.qrValue = self.credentials.get("qrValue")

    def load_credentials(self):
        """Load credentials from JSON file."""
        file_path = os.path.join(self.market_data_dir, self.credentials_file)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Credentials file '{self.credentials_file}' not found.")
        with open(file_path, "r") as file:
            credentials = json.load(file).get("admin", {})
        return credentials
    
    def get_login_data_path(self):
        """Get the full path to the login data file."""
        return os.path.join(self.market_data_dir, self.login_data_file)

    def login(self):
        """Perform login and save session data."""
        try:
            totp = pyotp.TOTP(self.qrValue).now()
            angel = AngelOne(api_key=self.apiKey)
            result = angel.generateSession(self.client_code, self.password, totp)
            os.makedirs(self.market_data_dir, exist_ok=True)
            file_path = self.get_login_data_path()
            result['DateTime'] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S%z") # Datetime of initial login
            with open(file_path, "w") as file:
                json.dump(result, file, indent=4)
            return result
        except Exception as error:
            logger.error(f"Error during login: {error}")
            return {"error@market_login": str(error)}, 500

    def is_login_required(self):
        """Check if a new login is required based on the last login time."""
        file_path = self.get_login_data_path()
        if not os.path.exists(file_path):
            return True
        with open(file_path, "r") as file:
            login_data = json.load(file)
        timestamp = login_data.get("DateTime")
        if timestamp:
            login_time = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S%z") # Datetime of initial/last login
            current_time = datetime.now(timezone.utc)
            time_diff = current_time - login_time
            if time_diff.total_seconds() >= 72000:  # 20 hours in seconds
                return True
        return False

    def live_data(self, orders): # -EQ has to be concatenated to the trading symbol
        """Fetch live market data for given orders."""
        try:
            if self.is_login_required():
                login_result = self.login()
                if 'error@market_login' in login_result:
                    return login_result       
            file_path = self.get_login_data_path()
            with open(file_path, "r") as file:
                login_data = json.load(file)
            jwt_token = login_data.get("data", {}).get("jwtToken")
            if jwt_token:
                angel = AngelOne(api_key=self.apiKey, access_token=jwt_token)  
                order_objects = []
                for order_data in orders:
                    order = Order(
                        segment= 'EQUITY' if order_data['segment'] == 'CASH' else order_data['segment'],
                        tradingSymbol=order_data['tradingSymbol'],
                        exchange=order_data['exchange']
                    )
                    order_objects.append(order)
                result = angel.getMarketData(order_objects)
                return result
            else:
                logger.error("Jwt not found")
                return {"error": "Jwt not found"}, 404
        except Exception as error:
            logger.error(f"Error fetching live data: {error}")
            return {"error@live_data": str(error)}, 500
        
    def live_data_full_symbol(self, symbols): 
        """Fetch live market data for given orders."""
        try:
            if self.is_login_required():
                login_result = self.login()
                if 'error@market_login' in login_result:
                    return login_result       
            file_path = self.get_login_data_path()
            with open(file_path, "r") as file:
                login_data = json.load(file)
            jwt_token = login_data.get("data", {}).get("jwtToken")
            if jwt_token:
                angel = AngelOne(api_key=self.apiKey, access_token=jwt_token)  
                results = []
                for symbol in symbols:         
                    result = angel.getMarketDataNew(symbol)
                results.append(result)
                return results
            else:
                logger.error("Jwt not found")
                return {"error": "Jwt not found"}, 404
        except Exception as error:
            logger.error(f"Error fetching live data: {error}")
            return {"error@live_data": str(error)}, 500

    def live_data_full_symbol_dict(self, symbols):
        """Fetch live market data for given orders."""
        try:
            if self.is_login_required():
                login_result = self.login()
                if 'error@market_login' in login_result:
                    return login_result
            file_path = self.get_login_data_path()
            with open(file_path, "r") as file:
                login_data = json.load(file)
            jwt_token = login_data.get("data", {}).get("jwtToken")

            if jwt_token:
                angel = AngelOne(api_key=self.apiKey, access_token=jwt_token)
                results_dict = {}
                for i in range(0, len(symbols), 50):
                    batch_symbols = symbols[i:i + 50]
                    batch_results_dict = {}
                    for symbol in batch_symbols:
                        result = angel.getMarketDataNew(symbol)
                        batch_results_dict[symbol] = result
                    results_dict.update(batch_results_dict)
                return results_dict
            else:
                print("Jwt not found")
                return {"error": "Jwt not found"}
        except Exception as error:
            print(f"Error fetching live data: {error}")
            return {"error": str(error)}
