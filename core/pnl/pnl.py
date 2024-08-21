from pymongo import MongoClient
from datetime import datetime
from collections import defaultdict

class Pnl:
    def __init__(self):
        self.client = MongoClient('mongodb://localhost:27017/')
        self.db = self.client['prateek_legs']
        self.frontend_collection = self.db['frontend_orders']
        self.placed_orders_collection = self.db['placed_orders']
        self.pnl_collection = self.db['pnl']
        self.pnl_chart_data = self.db['pnl_chart_data']

    def calculate_realized_pnl(self):
        orders = list(self.placed_orders_collection.find())
        open_positions = {}
        daily_pnl = defaultdict(float)

        for order in orders:
            try:
                email = order.get('_id', {}).get('email', 'unknown')
                leg_data = order.get('leg_data', {})
                instrument = leg_data.get('instrument', 'unknown')
                quantity = leg_data.get('quantity', 0)
                open_close = order.get('open_close', 'unknown')
                price = float(order.get('entry_price') or order.get("entry_exit_price") or 0)
                date = order.get('_id', {}).get('date_time', datetime.now()).date()

                key = (email, instrument)

                if open_close == 'open':
                    if key in open_positions:
                        open_positions[key]['quantity'] += quantity
                        open_positions[key]['total_cost'] += quantity * price
                    else:
                        open_positions[key] = {'quantity': quantity, 'total_cost': quantity * price}
                elif open_close == 'close':
                    if key in open_positions:
                        open_qty = open_positions[key]['quantity']
                        open_cost = open_positions[key]['total_cost']

                        if quantity <= open_qty:
                            avg_open_price = open_cost / open_qty if open_qty else 0
                            pnl = (price - avg_open_price) * quantity
                            daily_pnl[date] += pnl

                            open_positions[key]['quantity'] -= quantity
                            open_positions[key]['total_cost'] -= quantity * avg_open_price

                            if open_positions[key]['quantity'] <= 0:
                                del open_positions[key]
                        else:
                            print(f"Warning: Trying to close more positions than open for {key}")
            except Exception as e:
                print(f"Error processing order: {order}. Error: {e}")

        return daily_pnl

    def update_pnl(self):
        daily_pnl = self.calculate_realized_pnl()

        for date, pnl in daily_pnl.items():
            # Convert date to string format
            date_str = date.isoformat()

            # Update the PnL collection
            self.pnl_collection.update_one(
                {'_id': date_str},
                {'$set': {'realized_pnl': pnl, 'timestamp': datetime.now()}},
                upsert=True
            )

            # Update the PnL chart collection
            self.pnl_chart_data.insert_one({
                'date': date_str,
                'realized_pnl': pnl,
                'timestamp': datetime.now()
            })

            print(f"Updated realized PnL for {date_str}: {pnl}")

        return daily_pnl


if __name__=="__main__":
    pnl_calculator = Pnl()
    daily_pnl = pnl_calculator.update_pnl()

    # Print daily PnL
    for date, pnl in daily_pnl.items():
        print(f"Date: {date}, PnL: {pnl}")