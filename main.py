# from core.strategy import get_lot_size, get_matching_names, convert_instrument_format, exchange_of_instrument
# from core.websocket_angelone_FnO.websocket_angelone_FnO import get_token_from_symbol_FnO
# import json
# from datetime import datetime, timedelta
import time

# data_fetcher = Strategy3()

# # Test the get_lot_size method
# instrument = "BANKNIFTY24JUL2450800CE"  
# lot_size = get_lot_size(instrument)


# result = get_matching_names('BANKNIFTY24JUL2449500PE')
# RESULT = get_token_from_symbol_FnO('BANKNIFTY24JUL2449500PE')
# print(RESULT)
# print(result)   
# instrument_initials = 'BANKNIFTY'
# strategy = Strategy()
# new_instruments = strategy.find_new_instruments()
# print(new_instruments)
# print(f"{len(new_instruments)}")



# test_cases = [  # weekly expiry
#     "BANKNIFTY07JUL2449500PE",
#     "CHOLAFIN24AUG1300CE",
#     "RELIANCE23JUL2449500PE",
#     "TATASTEEL23JUL2449500CE"
# ]

# for test in test_cases:
#     try:
#         converted = convert_instrument_format(test)
#         print(f"Original: {test}")
#         print(f"Converted: {converted}")
#         print()
#     except ValueError as e:
#         print(f"Error: {e}")
#         print()


# Test cases
# test_cases = [
#     "BANKNIFTY07JUL2449500PE",
#     "RELIANCE25JUL2449500PE",
#     "TATASTEEL23JUL2449500CE",
#     "BANKNIFTY31JUL2447000PE",  # Example of month-end expiry date
#     "NIFTY27JUL2447000CE",
#     "FINNIFTY30JUL2447000PE",
#     "SENSEX26JUL2447000CE",
#     "RELIANCE27JUL2447000PE"    # Example of month-end expiry date for default case
# ]

# for test in test_cases:
#     try:
#         converted = convert_instrument_format(test)
#         print(f"Original: {test}")
#         print(f"Converted: {converted}")
#         print()
#     except ValueError as e:
#         print(f"Error: {e}")
#         print()



# def mock_frontend_order():
#     return {
#         'entryTime': '2024-07-24T14:00:00',
#         'exitTime': '2024-07-24T15:30:00',
#         'adjustment': '1.5x',
#         'adjustmentCycle': 'Cycle 1',
#         'maxLoss': {'type': 'Percentage', 'value': '10'},
#         'target': {'type': 'Percentage', 'value': '10'},
#         'leg1': {
#             'instrument': 'BANKNIFTY24JUL2449500PE',
#             'orderType': 'MARKET',
#             'orderType2': 'NRML',
#             'lots': '1'
#         },
#         'leg2': {
#             'instrument': 'BANKNIFTY24JUL2455000CE',
#             'orderType': 'MARKET',
#             'orderType2': 'NRML',
#             'lots': '1'
#         }
#     }

# def main():
 
#     strategy = Strategy()
#     mock_order = mock_frontend_order()
#     strategy.get_order_from_frontend(mock_order, user_email="test@gmail.com")
#     strategy.start(mock_order)

# if __name__ == "__main__":
#     main()

# from typing import Set, List

# class SymbolFilter:
#     def __init__(self, leg1_data, leg2_data):
#         self.leg1_data = leg1_data
#         self.leg2_data = leg2_data

#     def find_new_instruments(self) -> List[str]:
#         symbols = get_matching_names('BANKNIFTY')
#         filtered_symbols = self.filter_symbols_pe_ce(symbols)
#         # print(f"Filtered symbols: {filtered_symbols}")
#         print(len(filtered_symbols))
#         return list(filtered_symbols)

#     def filter_symbols_pe_ce(self, symbols: Set[str]) -> Set[str]:
#         filtered_symbols = set()
        
#         leg1_instrument = self.leg1_data.get('instrument')
#         leg2_instrument = self.leg2_data.get('instrument')
        
#         prefix = leg1_instrument or leg2_instrument

#         if not prefix:
#             return filtered_symbols  # Return empty set if no valid prefix

#         prefix = prefix[:-7]  # Remove last 7 characters (strike price and option type)

#         for symbol in symbols:
#             if symbol.startswith(prefix):
#                 filtered_symbols.add(symbol)

#         return filtered_symbols

# def main():
#     # Sample data
#     leg1_data = {
#         'instrument': 'BANKNIFTY31JUL2452800PE',
#         'orderType': 'MARKET',
#         'productType': 'NRML',
#         'quantity': 25
#     }
#     leg2_data = {
#         'instrument': 'BANKNIFTY31JUL2452600CE',
#         'orderType': 'LIMIT',
#         'productType': 'MIS',
#         'quantity': 50
#     }

#     # Create an instance of SymbolFilter
#     symbol_filter = SymbolFilter(leg1_data, leg2_data)

#     # Test the find_new_instruments method
#     new_instruments = symbol_filter.find_new_instruments()

#     # print("\nNew instruments:")
#     # print(new_instruments)

#     # Test with leg2 instrument
#     symbol_filter.leg1_data['instrument'] = None
#     new_instruments_leg2 = symbol_filter.find_new_instruments()

#     # print("\nNew instruments (using leg2 instrument):")
#     # print(new_instruments_leg2)

# if __name__ == "__main__":
#     # main()
#     instrument = "FINNIFTY27AUG2424450CE"
#     result = convert_instrument_format(instrument)
#     exchange = exchange_of_instrument(instrument)
#     print(exchange)
#     print(result)


# from core.websocket_angelone_FnO.websocket_angelone_FnO import AngelWebSocketClient, WebsocketLoginManager, data_queue
# import time
# from logzero import logger
# import json, os, sqlite3, re, time
# from typing import Set
# import threading

# script_dir = os.path.dirname(os.path.abspath(__file__))
# db_filename = os.path.join(script_dir, 'core', 'websocket_angelone_FnO', 'scrip_master.db')
#
#
# class MockStrategy():
#     def __init__(self):
#         self.login_manager = WebsocketLoginManager()
#         self.ws_client = AngelWebSocketClient(self.login_manager)
#         self.leg1_status = 'open'
#         self.leg2_status = 'closed'
#         self.leg1_data = {'instrument': 'BANKNIFTY07AUG2453300CE'}
#         self.leg2_data = {}
#         self.instrument_initials = 'BANKNIFTY'
#
#     def get_ltp(self, instruments):
#         success = self.ws_client.subscribe(instruments, "NFO", "OPTIONS", 1)
#         if not success:
#             logger.error(f"Failed to subscribe to {instruments}")
#             return None
#         sleep = len(instruments) * 0.08
#         time.sleep(sleep)
#
#         return self.ws_client.latest_prices
#
#     def select_nearest_price_leg(self):
#         BATCH_SIZE = 200  # upper limit yet to be determined
#
#         try:
#             existing_leg = self.get_open_leg()
#             if not existing_leg:
#                 print("No open leg found. Cannot select new leg.")
#                 return None
#
#             existing_leg_price = self.get_ltp([existing_leg]).get(existing_leg)
#             if not existing_leg_price:
#                 print(f"Failed to get price for existing leg: {existing_leg}")
#                 return None
#
#             print(f"Existing leg price: {existing_leg_price}")
#             current_option_type = 'CE' if 'CE' in existing_leg else 'PE'
#             opposite_option_type = 'PE' if current_option_type == 'CE' else 'CE'
#
#             new_leg_instruments = find_new_instruments(existing_leg)
#             new_leg_instruments = [instrument for instrument in new_leg_instruments if instrument != existing_leg]
#
#             if not new_leg_instruments:
#                 print("No new leg instruments found.")
#                 return None
#
#             opposite_type_instruments = [
#                 instrument for instrument in new_leg_instruments
#                 if opposite_option_type in instrument
#             ]
#
#             if not opposite_type_instruments:
#                 print(f"No instruments found with {opposite_option_type} option type.")
#                 return None
#             print(f"Total opposite type instruments: {len(opposite_type_instruments)}")
#
#             # Process LTP calls in batches
#             new_leg_prices = {}
#             for i in range(0, len(opposite_type_instruments), BATCH_SIZE):
#                 batch = opposite_type_instruments[i:i + BATCH_SIZE]
#                 batch_prices = self.get_ltp(batch)
#                 if batch_prices:
#                     batch_prices.pop(existing_leg, None)
#                     new_leg_prices.update(batch_prices)
#                     new_leg_prices.pop(existing_leg, None)
#                     print(f"Processed batch {i // BATCH_SIZE + 1} of LTPs")
#                 else:
#                     print(f"Failed to get prices for batch {i // BATCH_SIZE + 1}")
#
#             print(f"Total instruments with LTP: {len(new_leg_prices)}")
#
#             suitable_instruments = [
#                 (instrument, price)
#                 for instrument, price in new_leg_prices.items()
#                 if price is not None and isinstance(price, (int, float)) and price <= existing_leg_price
#             ]
#
#             if not suitable_instruments:
#                 print(f"No suitable new leg instrument found with LTP less than or equal to the existing leg.")
#                 return None
#
#             nearest_instrument, nearest_price = max(suitable_instruments, key=lambda x: x[1])
#
#             print(f"Selected new leg instrument: {nearest_instrument} with LTP: {nearest_price}")
#
#             return nearest_instrument, nearest_price
#
#         except Exception as e:
#             logger.error(f"Error in select_nearest_price_leg: {str(e)}")
#             return None
#
#     def get_open_leg(self):
#         if self.leg1_status == 'open':
#             return self.leg1_data['instrument']
#         elif self.leg2_status == 'open':
#             return self.leg2_data['instrument']
#         else:
#             return None
#
#     # def find_new_instruments(self) -> Set[str]:
#     #     symbols = get_matching_names(self.instrument_initials)
#     #     filtered_symbols = self.filter_symbols_pe_ce(symbols)
#     #     return list(filtered_symbols)
#
#     def filter_symbols_pe_ce(self, symbols: Set[str]) -> Set[str]:
#         filtered_symbols = set()
#
#         leg1_instrument = self.leg1_data.get('instrument')
#         leg2_instrument = self.leg2_data.get('instrument')
#
#         prefix = leg1_instrument or leg2_instrument
#
#         if not prefix:
#             return filtered_symbols
#
#         prefix = prefix[:-7]
#
#         for symbol in symbols:
#             if symbol.startswith(prefix):
#                 filtered_symbols.add(symbol)
#
#         return filtered_symbols
#
#
# def find_new_instruments(existing_leg) -> Set[str]:
#     instrument_expiry = existing_leg[:-7]
#     symbols = get_matching_names(instrument_expiry)
#     # filtered_symbols = self.filter_symbols_pe_ce(symbols)
#     return list(symbols)
#
#
# def get_matching_names(symbol: str) -> Set[str]:
#     conn = sqlite3.connect(db_filename)
#     cursor = conn.cursor()
#     try:
#         cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Symbol LIKE ? OR Name LIKE ?",
#                        (f'{symbol}%', f'% {symbol}%'))
#         results = set(row[0] for row in cursor.fetchall())
#         return results
#     finally:
#         conn.close()
#
#
# def run_strategy(strategy):
#     time.sleep(2)  # Give some time for WebSocket to establish connection
#     result = strategy.select_nearest_price_leg()
#
#     if result:
#         nearest_instrument, nearest_price = result
#         print(f"Nearest leg selected: {nearest_instrument}")
#         print(f"Price of selected leg: {nearest_price}")
#     else:
#         print("Failed to select a nearest price leg.")

#
# if __name__ == "__main__":
#     mock_strategy = MockStrategy()
#
#     # Start the strategy execution in a separate thread
#     strategy_thread = threading.Thread(target=run_strategy, args=(mock_strategy,))
#     strategy_thread.start()
#
#     # Run the WebSocket client in the main thread
#     try:
#         mock_strategy.ws_client.connect()
#     except KeyboardInterrupt:
#         print("Interrupted by user, shutting down...")
#     finally:
#         mock_strategy.ws_client.disconnect()
#         strategy_thread.join()  # Wait for the strategy thread to finish
#
#     print("Script execution completed.")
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
#
# from core.market_data.market_data import GetMarketData
# from core.strategy import find_new_instruments
# # strat = Strategy(websocket_client=None, strategy_manager=None, strategy_id=None)
# market_data = GetMarketData()
#
#
# instruments = find_new_instruments("BANKNIFTY21AUG2448800PE")
# ce_instruments = [instrument for instrument in instruments if 'CE' in instrument]
# pe_instruments = [instrument for instrument in instruments if 'PE' in instrument]
#
# results = market_data.live_data_full_symbol_dict(ce_instruments, 'NFO')
# print(results)
# from core.pnl.pnl import Pnl
#
# pnl_calculator = Pnl()
# daily_pnl = pnl_calculator.update_pnl()
#
# # Print daily PnL
# for date, pnl in daily_pnl.items():
#     print(f"Date: {date}, PnL: {pnl}")

# from core.websocket_angelone_FnO.websocket_angelone_FnO import AngelWebSocketClient, WebsocketLoginManager
#
# man = WebsocketLoginManager()
# angel = AngelWebSocketClient(man)
#
#
# success = angel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')
# time.sleep(1)
# success2 = angel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')
# success3 = angel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')
# time.sleep(1)
# success4 = angel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')
#
#
# if success:
#     result = angel.get_ltp_ws('BANKNIFTY28AUG2449000PE')
#     print(result)
# if success2:
#     result2 = angel.get_ltp_ws('BANKNIFTY28AUG2449000PE')
#     print(result2)

from core.comms.telegram.telegram import AlertBot

alert = AlertBot()
message = "Hello,\nTest Message"

alert.send_message(message)