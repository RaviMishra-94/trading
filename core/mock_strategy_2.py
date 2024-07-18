from datetime import datetime
from .mock_input import MockXTS, MockWebSocketClient
import time
import sys


class LegsStrategy:
    def __init__(self, frontend_inputs, xts=None, websocket_client=None):
        self.xts = xts or MockXTS()
        self.websocket_client = websocket_client or MockWebSocketClient()
        self.load_inputs(frontend_inputs)
        self.current_cycle = 1
        self.legs = {'call': None, 'put': None}
        self.adjustments_count = 0
        self.is_running = True

    def load_inputs(self, frontend_inputs):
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
        self.adjustment_trigger = self.parse_adjustment_trigger(frontend_inputs['adjustment'])
        self.cycle_type = frontend_inputs['adjustmentCycle']
        self.max_loss = float(frontend_inputs['maxLoss'])
        self.target = float(frontend_inputs['target'])

    def parse_adjustment_trigger(self, adjustment):
        return float(adjustment[:-1])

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
            self.legs[leg_type] = self.xts.place_order(new_option, 'SELL', self.lots, self.order_type, self.order_type2)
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
        position = self.xts.getPosition()
        return 50

    def exit_positions(self):
        for leg_type, order_id in self.legs.items():
            self.xts.cancelOrder(order_id)
        print("Exited all positions")

    def kill_switch(self):
        self.exit_positions()
        self.is_running = False
        print("Kill switch activated. Exiting the program.")

    def kill_leg(self, leg_type):
        self.xts.cancelOrder(self.legs[leg_type])
        self.is_running = False
        print(f"Kill switch activated for {leg_type} leg. Exiting the program.")

    def run_strategy(self, max_iterations=100):
        self.xts.login()
        self.deploy_strangle()
        iteration = 0
        while iteration < max_iterations and self.is_running:
            self.check_adjustments()
            time.sleep(1)
            iteration += 1


if __name__ == '__main__':
    frontend_inputs = {
        'entryTime': '2024-07-20T00:15:37',
        'instrument': 'IDEAFORGE',
        'orderType': 'Market',
        'orderType2': 'MIS',
        'lots': '10',
        'adjustment': '1.5x',
        'adjustmentCycle': 'Cycle 3',
        'maxLossType': 'Percentage',
        'maxLoss': '10',
        'targetType': 'Percentage',
        'target': '10',
        'exitTime': '2024-07-20T00:15:58'
    }

    strategy = LegsStrategy(frontend_inputs)
    strategy.run_strategy(max_iterations=10)