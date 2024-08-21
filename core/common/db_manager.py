from pymongo import MongoClient
from datetime import datetime

class DbManager:
    client = MongoClient('mongodb://localhost:27017/')
    db = client['prateek_legs']
    forntend_collection = db['frontend_orders']
    placed_orders_collection = db['placed_orders']
    pnl_collection = db['pnl']

    @classmethod
    def save_frontend_order(cls, order_data, leg1_data, leg2_data, user_email):

        order_document = {
            "_id": {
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
    def save_leg(cls, user_email, leg_number, leg_data, open_close, entryPrice, orderId):

        leg_document = {
            "_id": {
                "email": user_email,
                "date_time": datetime.now()
            },
            "leg_number": leg_number,
            "leg_data": leg_data,
            "entry_price": entryPrice,
            "open_close": open_close,
            "entry_exit_price": entryPrice,
            'order_id': orderId
        }

        try:
            result = cls.placed_orders_collection.insert_one(leg_document)
            return True, str(result.inserted_id)
        except Exception as e:
            return False, f"Error saving leg: {str(e)}"

    @classmethod
    def save_pnl(cls, strategy_id, total, unrealized, realized, adjustment):
        leg_document = {
            "_id": {
                "strategy_id": strategy_id,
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