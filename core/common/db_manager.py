from pymongo import MongoClient
from datetime import datetime

class DbManager:
    client = MongoClient('mongodb://localhost:27017/')
    db = client['prateek_legs']
    forntend_collection = db['frontend_orders']
    controller2_frontend = db['frontend_controller2']
    controller2_placed_orders = db['controller2_placed_orders']
    placed_orders_collection = db['placed_orders']
    pnl_collection = db['pnl']

    @classmethod
    def save_frontend_order(cls, strategy_id, order_data, leg1_data, leg2_data, user_email):
        order_document = {
            "_id": {
                "strategy_id": strategy_id,
                "email": user_email,
                "date_time": datetime.now()
            },
            "order_data": order_data,
            "leg1_data": leg1_data,
            "leg2_data": leg2_data,
            "user_email": user_email
        }
        try:
            result = cls.forntend_collection.insert_one(order_document)
            return True,  str(result.inserted_id)
        except Exception as e:
            return False, f"Error while saving order: {str(e)}"

    @classmethod
    def save_frontend_order_controller2(cls, strategy_id, leg_data, user_email):
        order_document = {
            "_id": {
                "strategy_id": strategy_id,
                "email": user_email,
                "date_time": datetime.now()
            },
            "leg_data": leg_data,
            "user_email": user_email
        }
        try:
            result = cls.controller2_frontend.insert_one(order_document)
            return True, str(result.inserted_id)
        except Exception as e:
            return False, f"Error while saving order: {str(e)}"

    @classmethod
    def save_leg_controller2(cls, strategy_id, user_email, leg_data, open_close, leg_price, order_id):
        leg_document = {
            "_id": {
                "strategy_id": strategy_id,
                "email": user_email,
                "date_time": datetime.now()
            },
            "leg_data": leg_data,
            "open_close": open_close,
            'order_id': order_id
        }
        if open_close == 'open':
            leg_document['entry_price'] = leg_price
        elif open_close == 'close':
            leg_document['exit_price'] = leg_price
        else:
            leg_document['entry_or_exit_price'] = leg_price
        try:
            result = cls.controller2_placed_orders.insert_one(leg_document)
            return True, str(result.inserted_id)
        except Exception as e:
            return False, f"Error saving leg: {str(e)}"
        
    @classmethod
    def save_leg(cls, strategy_id, user_email, leg_number, leg_data, open_close, leg_price, order_id):
        leg_document = {
            "_id": {
                "strategy_id": strategy_id,
                "email": user_email,
                "date_time": datetime.now()
            },
            "leg_number": leg_number,
            "leg_data": leg_data,
            "open_close": open_close,
            'order_id': order_id
        }
        if open_close == 'open':
            leg_document['entry_price'] = leg_price
        elif open_close == 'close':
            leg_document['exit_price'] = leg_price
        else:
            leg_document['entry_or_exit_price'] = leg_price
        try:
            result = cls.placed_orders_collection.insert_one(leg_document)
            return True, str(result.inserted_id)
        except Exception as e:
            return False, f"Error saving leg: {str(e)}"

    @classmethod
    def save_pnl(cls, strategy_id, total, unrealized, realized, adjustment, user_email):
        leg_document = {
            "_id": {
                "strategy_id": strategy_id,
                "email": user_email,
                "date_time": datetime.now()
            },
            "total": total,
            "unrealized": unrealized,
            "realized": realized,
            "adjustment": adjustment
        }
        try:
            result = cls.pnl_collection.insert_one(leg_document)
            return True, str(result.inserted_id)
        except Exception as e:
            return False, f"Error saving leg: {str(e)}"