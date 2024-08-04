from threading import Thread
from .strategy import Strategy

class StrategyManager:
    def __init__(self):
        self.strategies = {}

    def create_strategy(self, strategy_id, user_email):
        strategy = Strategy()
        self.strategies[strategy_id] = {
            'strategy': strategy,
            'user_email': user_email,
            'thread': None
        }
        return strategy

    def get_strategy(self, strategy_id):
        return self.strategies.get(strategy_id, {}).get('strategy')

    def remove_strategy(self, strategy_id):
        if strategy_id in self.strategies:
            del self.strategies[strategy_id]

    def start_strategy(self, strategy_id, data):
        strategy_info = self.strategies.get(strategy_id)
        if strategy_info:
            strategy = strategy_info['strategy']
            thread = Thread(target=self._run_strategy, args=(strategy, data))
            thread.start()
            strategy_info['thread'] = thread

    def _run_strategy(self, strategy, data):
        try:
            strategy.get_order_from_frontend(data, user_email=data.get('useremail', 'test@gmail.com'))
            strategy.start(data)
        except Exception as e:
            print(f"Error in strategy execution: {str(e)}")

    def stop_strategy(self, strategy_id):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            return strategy.stop_cycle()
        return False

    def close_leg(self, strategy_id, leg_number):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            return strategy.close_leg(leg_number)
        return False

    def get_status(self, strategy_id):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            return strategy.get_status()
        return None