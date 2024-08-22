from main import angel as newangel
import time



success2 = newangel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')
time.sleep(1)
success3 = newangel.subscribe(['BANKNIFTY28AUG2449000PE'], 'NFO')




if success3:
    result = newangel.get_ltp_ws('BANKNIFTY28AUG2449000PE')
    print(result)
if success2:
    result2 = newangel.get_ltp_ws('BANKNIFTY28AUG2449000PE')
    print(result2)
