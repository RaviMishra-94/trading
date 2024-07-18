from datetime import datetime
import time

class MockXTS:
    def login(self):
        print("Logged in to XTS")

    def placeOrder(self, instrument, side, quantity, order_type, order_type2):
        print(f"Placed order: {instrument}, {side}, {quantity}, {order_type}, {order_type2}")
        return {'order_id': 'mock_order_id'}

    def getOrderStatus(self, order_id):
        return {'status': 'COMPLETE', 'price': '100', 'symbol': 'MOCK_SYMBOL'}

    def close_position(self, order_id):
        print(f"Closed position for order: {order_id}")

    def place_order(self, instrument, side, quantity, order_type, order_type2):
        return self.placeOrder(instrument, side, quantity, order_type, order_type2)

    def get_new_option(self, instrument, leg_name, old_order_id):
        return f"{instrument}_NEW_{leg_name}"

    def cancelOrder(self, order_id):
        print(f"Cancelled order: {order_id}")

    def getPosition(self):
        return {'pnl': 50}

class MockWebSocketClient:
    def get_latest_price(self, instrument):
        return 100.0

class LegsStrategy:
    def __init__(self, frontend_inputs, xts=None, websocket_client=None):
        self.xts = xts or MockXTS()
        self.websocket_client = websocket_client or MockWebSocketClient()
        self.load_inputs(frontend_inputs)
        self.current_cycle = 1
        self.legs = {'leg1': None, 'leg2': None}
        self.adjustments_count = {'leg1': 0, 'leg2': 0}
        self.is_running = True

    def load_inputs(self, frontend_inputs):
        self.entry_time = datetime.fromisoformat(frontend_inputs['entryTime']).time()
        self.exit_time = datetime.fromisoformat(frontend_inputs['exitTime']).time()

        self.leg1 = frontend_inputs['leg1']
        self.leg2 = frontend_inputs['leg2']

        self.adjustment_trigger = self.parse_adjustment_trigger(frontend_inputs['adjustment'])
        self.cycle_type = frontend_inputs['adjustmentCycle']
        
        self.max_loss = frontend_inputs['maxLoss']
        self.target = frontend_inputs['target']

    def parse_adjustment_trigger(self, adjustment):
        return float(adjustment[:-1])

    def get_current_price(self, instrument):
        return self.websocket_client.get_latest_price(instrument)

    def deploy_legs(self):
        current_time = datetime.now().time()
        if current_time >= self.entry_time:
            for leg_name, leg_data in [('leg1', self.leg1), ('leg2', self.leg2)]:
                order = self.xts.placeOrder(
                    leg_data['instrument'],
                    'SELL',
                    int(leg_data['lots']),
                    leg_data['orderType'],
                    leg_data['orderType2']
                )
                self.legs[leg_name] = order['order_id']
                print(f"Deployed {leg_name}: {leg_data['instrument']}")

    def check_adjustments(self):
        for leg_name, order_id in self.legs.items():
            order_status = self.xts.getOrderStatus(order_id)
            if order_status['status'] == 'COMPLETE':
                initial_premium = float(order_status['price'])
                current_premium = self.get_current_premium(leg_name)

                if current_premium >= initial_premium * self.adjustment_trigger:
                    condition = 'PROFIT' if current_premium > initial_premium else 'LOSS'
                    self.execute_adjustment(leg_name, condition)

    def get_current_premium(self, leg_name):
        option = self.xts.getOrderStatus(self.legs[leg_name])['symbol']
        return self.websocket_client.get_latest_price(option)

    def execute_adjustment(self, leg_name, condition):
            self.adjustments_count[leg_name] += 1
            cycle = self.determine_cycle(leg_name)

            if self.should_adjust(cycle, condition, leg_name):  # Pass leg_name to should_adjust
                leg_data = getattr(self, leg_name)
                new_option = self.xts.get_new_option(leg_data['instrument'], leg_name, self.legs[leg_name])
                self.xts.close_position(self.legs[leg_name])
                self.legs[leg_name] = self.xts.place_order(
                    new_option,
                    'SELL',
                    int(leg_data['lots']),
                    leg_data['orderType'],
                    leg_data['orderType2']
                )
                print(f"Adjusted {leg_name}: New option - {new_option}")

    def determine_cycle(self, leg_name):
        if self.cycle_type.startswith('Direct Cycle'):
            return int(self.cycle_type.split()[-1])
        else:
            return min(self.adjustments_count[leg_name] // 5 + 1, 3)

    def should_adjust(self, cycle, condition, leg_name):  # Added leg_name parameter
        if cycle == 1:
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count[leg_name] % 5 == 0)
        elif cycle == 2:
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count[leg_name] % 4 == 0)
        else:  # cycle 3
            return condition == 'PROFIT' or (condition == 'LOSS' and self.adjustments_count[leg_name] % 3 == 0)

    def calculate_current_pnl(self):
        position = self.xts.getPosition()
        return position['pnl']

    def exit_positions(self):
        for leg_name, order_id in self.legs.items():
            self.xts.cancelOrder(order_id)
        print("Exited all positions")

    def kill_switch(self):
        self.exit_positions()
        self.is_running = False
        print("Kill switch activated. Exiting the program.")

    def kill_leg(self, leg_name):
        self.xts.cancelOrder(self.legs[leg_name])
        self.legs[leg_name] = None
        print(f"Kill switch activated for {leg_name}. Exiting the leg.")

    def run_strategy(self, max_iterations=100):
        self.xts.login()
        self.deploy_legs()
        iteration = 0
        while iteration < max_iterations and self.is_running:
            self.check_adjustments()
            current_pnl = self.calculate_current_pnl()
            
            # Check for max loss or target
            if (self.max_loss['type'] == 'Percentage' and current_pnl <= -float(self.max_loss['value'])) or \
               (self.max_loss['type'] == 'MTM' and current_pnl <= -float(self.max_loss['value'])) or \
               (self.target['type'] == 'Percentage' and current_pnl >= float(self.target['value'])) or \
               (self.target['type'] == 'MTM' and current_pnl >= float(self.target['value'])):
                self.kill_switch()
            
            if datetime.now().time() >= self.exit_time:
                self.exit_positions()
                break
            
            time.sleep(1)
            iteration += 1