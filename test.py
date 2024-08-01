
from core.websocket_angelone_FnO.websocket_angelone_FnO import AngelWebSocketClient, WebsocketLoginManager, data_queue
import time
from logzero import logger
import json, os, sqlite3, re, time
from typing import Set
import threading

script_dir = os.path.dirname(os.path.abspath(__file__))
db_filename = os.path.join(script_dir, 'core', 'websocket_angelone_FnO', 'scrip_master.db')


class MockStrategy():
    def __init__(self):
        self.login_manager = WebsocketLoginManager()
        self.ws_client = AngelWebSocketClient(self.login_manager)
        self.leg1_status = 'open'
        self.leg2_status = 'closed'
        self.leg1_data = {'instrument': 'BANKNIFTY07AUG2453300CE'}
        self.leg2_data = {}
        self.instrument_initials = 'BANKNIFTY'


    def get_ltp(self, instruments):
        success = self.ws_client.subscribe(instruments, "NFO", "OPTIONS", 1)
        if not success:
            logger.error(f"Failed to subscribe to {instruments}")
            return None
        sleep = len(instruments) * 0.08
        time.sleep(sleep)

        return self.ws_client.latest_prices
    
    def select_nearest_price_leg(self):
        BATCH_SIZE = 200  # This can be adjusted for testing

        try:
            existing_leg = self.get_open_leg()
            if not existing_leg:
                print("No open leg found. Cannot select new leg.")
                return None

            existing_leg_prices = self.get_ltp([existing_leg])
            if not existing_leg_prices or existing_leg not in existing_leg_prices:
                print(f"Failed to get price for existing leg: {existing_leg}")
                return None

            existing_leg_price = existing_leg_prices[existing_leg]
            if existing_leg_price is None:
                print(f"Price for existing leg is None: {existing_leg}")
                return None

            print(f"Existing leg price: {existing_leg_price}")
            current_option_type = 'CE' if 'CE' in existing_leg else 'PE'
            opposite_option_type = 'PE' if current_option_type == 'CE' else 'CE'
            
            new_leg_instruments = self.find_new_instruments()
            new_leg_instruments = [instrument for instrument in new_leg_instruments if instrument != existing_leg]

            if not new_leg_instruments:
                print("No new leg instruments found.")
                return None

            opposite_type_instruments = [
                instrument for instrument in new_leg_instruments
                if opposite_option_type in instrument
            ]
            
            if not opposite_type_instruments:
                print(f"No instruments found with {opposite_option_type} option type.")
                return None
            print(f"Total opposite type instruments: {len(opposite_type_instruments)}")

            # Process LTP calls in batches
            new_leg_prices = {}
            self.ws_client.latest_prices.clear()
            for i in range(0, len(opposite_type_instruments), BATCH_SIZE):
                batch = opposite_type_instruments[i:i+BATCH_SIZE]
                batch_prices = self.get_ltp(batch)
                if batch_prices:
                    new_leg_prices.update(batch_prices)
                    print(f"Processed batch {i//BATCH_SIZE + 1} of LTPs")
                else:
                    print(f"Failed to get prices for batch {i//BATCH_SIZE + 1}")

            print(f"Total instruments with LTP: {len(new_leg_prices)}")
            logger.info("Current latest_prices dictionary:")
            for symbol, price in self.ws_client.latest_prices.items():
                logger.info(f"{symbol}: {price}")

            # Now that we have all LTPs, process suitable instruments
            suitable_instruments = [
                (instrument, price) 
                for instrument, price in new_leg_prices.items() 
                if price is not None and isinstance(price, (int, float)) and price <= existing_leg_price
            ]

            if not suitable_instruments:
                print(f"No suitable new leg instrument found with LTP less than or equal to the existing leg.")
                return None

            nearest_instrument, nearest_price = max(suitable_instruments, key=lambda x: x[1])
            
            print(f"Selected new leg instrument: {nearest_instrument} with LTP: {nearest_price}")
            
            return nearest_instrument, nearest_price

        except Exception as e:
            logger.error(f"Error in select_nearest_price_leg: {str(e)}")
            return None
    
    def get_open_leg(self):
        if self.leg1_status == 'open':
            return self.leg1_data['instrument']
        elif self.leg2_status == 'open':
            return self.leg2_data['instrument']
        else:
            return None
        
    def find_new_instruments(self) -> Set[str]:
        symbols = get_matching_names(self.instrument_initials)
        filtered_symbols = self.filter_symbols_pe_ce(symbols)
        return list(filtered_symbols)
    
    def filter_symbols_pe_ce(self, symbols: Set[str]) -> Set[str]:
        filtered_symbols = set()
        
        leg1_instrument = self.leg1_data.get('instrument')
        leg2_instrument = self.leg2_data.get('instrument')
        
        prefix = leg1_instrument or leg2_instrument

        if not prefix:
            return filtered_symbols 

        prefix = prefix[:-7]  

        for symbol in symbols:
            if symbol.startswith(prefix):
                filtered_symbols.add(symbol)

        return filtered_symbols
    
def get_matching_names(symbol: str) -> Set[str]:
    conn = sqlite3.connect(db_filename) 
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Symbol LIKE ? OR Name LIKE ?", (f'{symbol}%', f'% {symbol}%'))
        results = set(row[0] for row in cursor.fetchall())
        return results
    finally:
        conn.close()


def run_strategy(strategy):
    time.sleep(2)  # Give some time for WebSocket to establish connection
    result = strategy.select_nearest_price_leg()

    if result:
        nearest_instrument, nearest_price = result
        print(f"Nearest leg selected: {nearest_instrument}")
        print(f"Price of selected leg: {nearest_price}")
    else:
        print("Failed to select a nearest price leg.")



if __name__ == "__main__":
    mock_strategy = MockStrategy()
    
    # Start the strategy execution in a separate thread
    strategy_thread = threading.Thread(target=run_strategy, args=(mock_strategy,))
    strategy_thread.start()

    # Run the WebSocket client in the main thread
    try:
        mock_strategy.ws_client.connect()
    except KeyboardInterrupt:
        print("Interrupted by user, shutting down...")
    finally:
        mock_strategy.ws_client.disconnect()
        strategy_thread.join()  # Wait for the strategy thread to finish

    print("Script execution completed.")
    # mock_strategy = MockStrategy()
    
    # # Start the WebSocket client connection
    # ws_thread = threading.Thread(target=mock_strategy.ws_client.connect)
    # ws_thread.start()

    # # Give some time for WebSocket to establish connection
    # time.sleep(2)

    # # Run get_ltp
    # instruments = ['BANKNIFTY31JUL2452500CE']
    # latest_prices = mock_strategy.get_ltp(instruments)
    # if latest_prices:
    #     for instrument, price in latest_prices.items():
    #         print(f"LTP for {instrument}: {price}")
    # else:
    #     print("Failed to get LTP")

