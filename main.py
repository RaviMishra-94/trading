from core.strategy import Strategy, get_lot_size, get_matching_names
from core.websocket_angelone_FnO.websocket_angelone_FnO import get_token_from_symbol_FnO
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
# strategy = Strategy3(instrument_initials)
# new_instruments = strategy.find_new_instruments()
# print(new_instruments)
# print(f"{len(new_instruments)}")


def mock_frontend_order():
    return {
        'entryTime': '2024-08-23T14:00:00',
        'exitTime': '2024-08-23T15:00:00',
        'adjustment': '1.5x',
        'adjustmentCycle': 'Cycle 1',
        'maxLoss': {'type': 'Percentage', 'value': '10'},
        'target': {'type': 'Percentage', 'value': '10'},
        'leg1': {
            'instrument': 'BANKNIFTY24JUL2449500PE',
            'orderType': 'MARKET',
            'orderType2': 'NRML',
            'lots': '1'
        },
        'leg2': {
            'instrument': 'BANKNIFTY24JUL2449500CE',
            'orderType': 'MARKET',
            'orderType2': 'NRML',
            'lots': '1'
        }
    }

def main():
 
    strategy = Strategy()
    mock_order = mock_frontend_order()
    strategy.get_order_from_frontend(mock_order, user_email="test@gmail.com")
    strategy.start(mock_order)

if __name__ == "__main__":
    main()