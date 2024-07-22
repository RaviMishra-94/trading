from core.strategy3 import Strategy3, get_lot_size, get_matching_names


# data_fetcher = Strategy3()

# # Test the get_lot_size method
# instrument = "BANKNIFTY24JUL2450800CE"  
# lot_size = get_lot_size(instrument)


# result = get_matching_names('BANKNIFTY')
# print(len(result))   
instrument_initials = 'BANKNIFTY'
strategy = Strategy3(instrument_initials)
new_instruments = strategy.find_new_instruments()
print(new_instruments)
print(f"{len(new_instruments)}")

