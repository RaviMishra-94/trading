from threading import Thread
from .strategy import Strategy
from logzero import logger

class StrategyManager:
    def __init__(self, websocket_client):
        self.websocket_client = websocket_client
        self.strategy_closed = {}
        self.strategies = {}

    def create_and_start_strategy(self, strategy_id, user_email, data):
        strategy = Strategy(self.websocket_client)
        self.strategies[strategy_id] = {
            'strategy': strategy,
            'user_email': user_email,
            'thread': None
        }
        thread = Thread(target=self._run_strategy, args=(strategy_id, strategy, data))
        thread.start()
        self.strategies[strategy_id]['thread'] = thread
        logger.info(f"Strategy {strategy_id} created and started")
        # cycle_started = strategy.cycle_started_event.wait(timeout=15)
        # return cycle_started


    def _run_strategy(self, strategy_id, strategy, data):
        try:
            strategy.start(data)
        except Exception as e:
            logger.error(f"Error in strategy execution: {str(e)}")
        # finally:
        #     self.cleanup_strategy(strategy_id)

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
                self.strategy_closed[strategy_id] = 1
                self.cleanup_strategy(strategy_id)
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
    
    def cleanup_strategy(self, strategy_id):
        strategy_info = self.strategies.get(strategy_id)
        if strategy_info:
            strategy = strategy_info['strategy']
            try:
                if not self.strategy_closed[strategy_id]:
                    strategy.cleanup()
            except Exception as e:
                logger.error(f"Error during strategy cleanup: {str(e)}")
            finally:
                del self.strategies[strategy_id]
                logger.info(f"Strategy {strategy_id} removed")
    


    