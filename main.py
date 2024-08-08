from core.strategy import get_lot_size, get_matching_names, convert_instrument_format, exchange_of_instrument
# from core.websocket_angelone_FnO.websocket_angelone_FnO import get_token_from_symbol_FnO
import json
from datetime import datetime, timedelta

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

if __name__ == "__main__":
    # main()
    instrument = "FINNIFTY27AUG2424450CE"
    result = convert_instrument_format(instrument)
    exchange = exchange_of_instrument(instrument)
    print(exchange) 
    print(result)