from pymongo import MongoClient
from datetime import datetime
from collections import defaultdict


class Pnl:
    def __init__(self):
        self.client = MongoClient('mongodb://localhost:27017/')
        self.db = self.client['prateek_legs']
        self.frontend_collection = self.db['frontend_orders']
        self.placed_orders_collection = self.db['placed_orders']
        self.pnl_chart_data = self.db['pnl_chart_data']

    def calculate_realized_pnl(self):
        orders = list(self.placed_orders_collection.find())
        open_positions = {}
        strategy_pnl = defaultdict(lambda: {'pnl': 0, 'date': None})

        for order in orders:
            try:
                if 'strategy_id' not in order.get('_id', {}):
                    continue  # Skip this order if strategy_id is not present

                strategy_id = order['_id']['strategy_id']
                email = order.get('email', 'unknown')  # Use 'unknown' if email is missing
                leg_data = order.get('leg_data', {})
                instrument = leg_data.get('instrument', 'unknown')
                quantity = leg_data.get('quantity', 0)
                open_close = order.get('open_close', 'unknown')
                price = float(order.get('entry_price') or order.get("exit_price") or 0)
                strategy_date = order['_id']['date_time'].date()  # Extract only the date part

                key = (strategy_id, email, instrument)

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
                            pnl = (avg_open_price - price) * quantity
                            strategy_pnl[strategy_id]['pnl'] += pnl
                            if not strategy_pnl[strategy_id]['date'] or strategy_date > strategy_pnl[strategy_id][
                                'date']:
                                strategy_pnl[strategy_id]['date'] = strategy_date

                            open_positions[key]['quantity'] -= quantity
                            open_positions[key]['total_cost'] -= quantity * avg_open_price

                            if open_positions[key]['quantity'] <= 0:
                                del open_positions[key]
                        else:
                            print(f"Warning: Trying to close more positions than open for {key}")
            except Exception as e:
                print(f"Error processing order: {order}. Error: {e}")

        return strategy_pnl

    def update_pnl(self):
        strategy_pnl = self.calculate_realized_pnl()

        for strategy_id, data in strategy_pnl.items():
            # Convert date to datetime for MongoDB storage
            strategy_date = datetime.combine(data['date'], datetime.min.time())

            # Create a composite _id using strategy_id and strategy_date
            composite_id = f"{strategy_id}:{strategy_date.date().isoformat()}"

            self.pnl_chart_data.update_one(
                {'_id': composite_id},
                {
                    '$set': {
                        'strategy_id': strategy_id,
                        'strategy_date': strategy_date,
                        'realized_pnl': data['pnl'],
                        'last_updated': datetime.now()
                    }
                },
                upsert=True
            )

            print(f"Updated realized PnL for strategy {strategy_id} on {strategy_date.date()}: {data['pnl']}")

        return strategy_pnl


if __name__ == "__main__":
    pnl_calculator = Pnl()
    strategy_pnl = pnl_calculator.update_pnl()

    # Print strategy PnL
    for strategy_id, data in strategy_pnl.items():
        print(f"Strategy: {strategy_id}, PnL: {data['pnl']}, Date: {data['date']}")