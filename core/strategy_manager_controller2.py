# strategy_manager_controller2.py

from threading import Thread
from .controller2 import Controller2
from logzero import logger

class StrategyManagerController2:
    def __init__(self, websocket_client):
        self.websocket_client = websocket_client
        self.strategies = {}

    def create_and_start_strategy(self, strategy_id, user_email, data):
        strategy = Controller2(self.websocket_client, self, strategy_id)
        self.strategies[strategy_id] = {
            'strategy': strategy,
            'user_email': user_email,
            'thread': None
        }
        thread = Thread(target=self._run_strategy, args=(strategy_id, data))
        thread.start()
        self.strategies[strategy_id]['thread'] = thread
        logger.info(f"Controller 2 Strategy {strategy_id} created and started")
        # cycle_started = strategy.cycle_started_event.wait(timeout=15)
        # return cycle_started

    def _run_strategy(self, strategy_id, data):
        strategy = self.strategies[strategy_id]['strategy']
        try:
            strategy.start(data)
        except Exception as e:
            logger.error(f"Error in Controller 2 strategy {strategy_id} execution: {str(e)}")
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

    def close_leg(self, strategy_id):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            return strategy.close_leg()
        return False

    def get_status(self, strategy_id):
        strategy = self.get_strategy(strategy_id)
        if strategy:
            return strategy.get_status()
        return None