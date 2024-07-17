

class MockWebSocketClient:
    def get_latest_price(self, instrument):
        # Return a dummy price for testing
        return 100.0


class MockXTS:
    def login(self):
        print("Mock login successful")

    def placeOrder(self, option, action, lots, order_type, order_type2):
        # Return a dummy order response for testing
        return {'order_id': f'{option}_{action}_{lots}'}

    def getOrderStatus(self, order_id):
        # Return a dummy order status for testing
        return {'status': 'COMPLETE', 'price': '100.0', 'symbol': 'NIFTY100CE'}

    def close_position(self, order_id):
        print(f"Mock position closed: {order_id}")

    def get_new_option(self, instrument, leg_type, current_option):
        # Return a new dummy option for testing
        return f"{instrument}110{leg_type.upper()}"

    def getPosition(self):
        # Return dummy position data for testing
        return [{'symbol': 'NIFTY100CE', 'pnl': 100}, {'symbol': 'NIFTY100PE', 'pnl': -50}]
    
    def cancelOrder(self, order_id):
        print(f"Mock order canceled: {order_id}")
