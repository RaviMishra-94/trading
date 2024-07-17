# core/mock_strategy.py

from datetime import datetime, time
import time as sleep_time
from .mock_input import MockXTS, MockWebSocketClient 

class LegsStrategy:
    def __init__(self, frontend_inputs, xts=None, websocket_client=None):
        self.xts = xts or MockXTS()
        self.websocket_client = websocket_client or MockWebSocketClient()
        self.load_inputs(frontend_inputs)
        self.current_cycle = 1
        self.legs = {'call': None, 'put': None}
        self.adjustments_count = 0

    def load_inputs(self, frontend_inputs):
        # Adjusting to handle different datetime formats
        entry_time_str = frontend_inputs['entryTime']
        exit_time_str = frontend_inputs['exitTime']

        if 'T' in entry_time_str:
            self.entry_time = datetime.fromisoformat(entry_time_str).time()
            self.exit_time = datetime.fromisoformat(exit_time_str).time()
        else:
            self.entry_time = datetime.strptime(entry_time_str, '%H:%M:%S').time()
            self.exit_time = datetime.strptime(exit_time_str, '%H:%M:%S').time()

        self.instrument = frontend_inputs['instrument']
        self.order_type = frontend_inputs['orderType']
        self.order_type2 = frontend_inputs['orderType2']
        self.lots = int(frontend_inputs['lots'])
        self.adjustment_trigger = float(frontend_inputs['adjustmentTrigger'])
        self.cycle_type = frontend_inputs['cycleType']
        self.max_loss = float(frontend_inputs['maxoss'])
        self.target = float(frontend_inputs['target'])

    def get_current_price(self):
        return self.websocket_client.get_latest_price(self.instrument)
    
    def find_atm_options(self):
        current_price = self.get_current_price()
        atm_call_strike = round(current_price + 0.5, -1)  
        atm_put_strike = round(current_price - 0.5, -1)   
        return f"{self.instrument}{atm_call_strike}CE", f"{self.instrument}{atm_put_strike}PE"

    def deploy_strangle(self):
        current_time = datetime.now().time()
        if current_time >= self.entry_time:
            call_option, put_option = self.find_atm_options()

            call_order = self.xts.placeOrder(call_option, 'SELL', self.lots, self.order_type, self.order_type2)
            put_order = self.xts.placeOrder(put_option, 'SELL', self.lots, self.order_type, self.order_type2)
            
            self.legs['call'] = call_order['order_id']
            self.legs['put'] = put_order['order_id']
            
            print(f"Deployed strangle: Call - {call_option}, Put - {put_option}")

    def check_adjustments(self):
        for leg_type, order_id in self.legs.items():
            order_status = self.xts.getOrderStatus(order_id)
            if order_status['status'] == 'COMPLETE':
                initial_premium = float(order_status['price'])
                current_premium = self.get_current_premium(leg_type)
                
                if current_premium >= initial_premium * self.adjustment_trigger:
                    condition = 'PROFIT' if current_premium > initial_premium else 'LOSS'
                    self.execute_adjustment(leg_type, condition)

    def get_current_premium(self, leg_type):
        option = self.xts.getOrderStatus(self.legs[leg_type])['symbol']
        return self.websocket_client.get_latest_price(option)

    def execute_adjustment(self, leg_type, condition):
        self.adjustments_count += 1
        cycle = self.determine_cycle()
        
        if self.should_adjust(cycle, condition):
            new_option = self.xts.get_new_option(self.instrument, leg_type, self.legs[leg_type])
            self.xts.close_position(self.legs[leg_type])
            self.legs[leg_type] = self.xts.placeOrder(new_option, 'SELL', self.lots, self.order_type, self.order_type2)
            print(f"Adjusted {leg_type} leg: New option - {new_option}")

    def determine_cycle(self):
        if self.cycle_type.startswith('Direct Cycle'):
            return int(self.cycle_type.split()[-1])
        else:
            return min(self.adjustments_count // 5 + 1, 3)

    def should_adjust(self, cycle, condition):
        if cycle == 1:
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count % 5 == 0)
        elif cycle == 2:
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count % 4 == 0)
        else:  # cycle 3
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count % 3 == 0)

    def calculate_current_pnl(self):
        # Calculate P&L based on current positions
        position = self.xts.getPosition()
        # Logic to calculate P&L from the position data
        return 50  # Dummy value for testing

    def exit_positions(self):
        for leg_type, order_id in self.legs.items():
            self.xts.cancelOrder(order_id)
        print("Exited all positions")

    def run_strategy(self, max_iterations=10):  # Add a parameter for max iterations
        self.xts.login()  
        self.deploy_strangle()
        iterations = 0  # Initialize iteration counter
        while not self.check_exit_conditions() and iterations < max_iterations:
            self.check_adjustments()
            sleep_time.sleep(1)
            iterations += 1  # Increment iteration counter
        self.exit_positions()

    def check_exit_conditions(self):
        # Add logic to check exit conditions based on max loss and target
        pnl = self.calculate_current_pnl()
        if pnl <= -self.max_loss or pnl >= self.target:
            return True
        current_time = datetime.now().time()
        if current_time >= self.exit_time:
            return True
        return False

if __name__ == '__main__':
    frontend_inputs = {
        'entry_time': '09:30:00',
        'instrument': 'NIFTY',
        'order_type': 'LIMIT',
        'order_type2': 'MIS',
        'lots': '1',
        'adjustment_trigger': '2',
        'cycle_type': 'Cycle 1',
        'max_loss': '1000',
        'target': '2000',
        'exit_time': '15:30:00'
    }
     
    strategy = LegsStrategy(frontend_inputs)
    strategy.run_strategy(max_iterations=10)  # Pass a max iterations value for testing
