from threading import Thread
from .strategy import Strategy
from logzero import logger

class StrategyManager:
    def __init__(self, websocket_client):
        self.websocket_client = websocket_client
        self.strategies = {}

    def create_and_start_strategy(self, strategy_id, user_email, data):
        strategy = Strategy(self.websocket_client, self, strategy_id)
        self.strategies[strategy_id] = {
            'strategy': strategy,
            'user_email': user_email,
            'thread': None
        }
        thread = Thread(target=self._run_strategy, args=(strategy_id, strategy, data))
        thread.start()
        self.strategies[strategy_id]['thread'] = thread
        logger.info(f"Strategy {strategy_id} created and started")
        cycle_started = strategy.cycle_started_event.wait(timeout=15)
        return cycle_started

    def _run_strategy(self, strategy_id, data):
        strategy = self.strategies[strategy_id]['strategy']
        try:
            strategy.start(data)
        except Exception as e:
            logger.error(f"Error in strategy {strategy_id} execution: {str(e)}")
            self.remove_strategy(strategy_id)

    def get_strategy(self, strategy_id):
        return self.strategies.get(strategy_id, {}).get('strategy')

    def remove_strategy(self, strategy_id):
        if strategy_id in self.strategies:
            del self.strategies[strategy_id]

    def stop_strategy(self, strategy_id):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            success = strategy.stop_cycle()
            if success:
                self.remove_strategy(strategy_id)
            return success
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
