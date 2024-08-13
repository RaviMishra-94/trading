# flask_websocket_server.py
from flask import Flask, request, jsonify
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient
import asyncio
from logzero import logger
import threading
from flask_cors import CORS
from collections import defaultdict
from functools import wraps

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})


class WebSocketServer:
    def __init__(self):
        self.login_manager = WebsocketLoginManager()
        self.subscribed_instruments = set()
        self.waiting_for_symbol = None
        self.symbol_data_ready = asyncio.Event()
        self.latest_data = defaultdict(dict)
        self.data_events = defaultdict(asyncio.Event)
        self.ws_client = AngelWebSocketClient(self.login_manager, on_data_callback=self.on_market_data)

    def on_market_data(self, transformed_data):
        logger.debug(f"on_market_data called with: {transformed_data}")
        symbol = transformed_data.get('stockSymbol')
        if symbol:
            self.latest_data[symbol] = transformed_data
            self.data_events[symbol].set()
        else:
            logger.warning(f"Received data without stockSymbol: {transformed_data}")

    async def start_websocket(self):
        self.ws_client.connect()
        await asyncio.sleep(2)

    async def subscribe(self, instruments, exchange):
        missing_instruments = [i for i in instruments if i not in self.subscribed_instruments]
        if missing_instruments:
            success = self.ws_client.subscribe(missing_instruments, exchange, "OPTIONS", 1)
            if success:
                self.subscribed_instruments.update(missing_instruments)
                logger.info(f"Subscribed to {missing_instruments}")
                return True, f"Successfully subscribed to {missing_instruments}"
            else:
                logger.error(f"Failed to subscribe to {missing_instruments}")
                return False, f"Failed to subscribe to {missing_instruments}"
        return True, "Already subscribed to all instruments"

    async def get_ltp(self, instrument, exchange):
        subscribed, message = await self.subscribe([instrument], exchange)
        if not subscribed:
            return f"Failed to subscribe to instrument: {message}"
        
        try:
            # Wait for the data event to be set
            await asyncio.wait_for(self.data_events[instrument].wait(), timeout=5.0)
            
            # Clear the event for the next update
            self.data_events[instrument].clear()
            
            # Get the latest data
            data = self.latest_data.get(instrument, {})
            return data.get('last_traded_price', "No data available")
        except asyncio.TimeoutError:
            return "Timeout waiting for data"
        
    async def get_multiple_ltp(self, instruments, exchange):
        subscribed, message = await self.subscribe(instruments, exchange)
        if not subscribed:
            return f"Failed to subscribe to instruments: {message}"
        
        results = {}
        for instrument in instruments:
            try:
                # Wait for the data event to be set
                await asyncio.wait_for(self.data_events[instrument].wait(), timeout=5.0)
                
                # Clear the event for the next update
                self.data_events[instrument].clear()
                
                # Get the latest data
                data = self.latest_data.get(instrument, {})
                results[instrument] = data.get('last_traded_price', None)
            except asyncio.TimeoutError:
                results[instrument] = "Timeout waiting for data"
        
        return results


websocket_server = WebSocketServer()


def run_websocket():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(websocket_server.start_websocket())
    loop.run_forever()


# Start WebSocket client in a separate thread
websocket_thread = threading.Thread(target=run_websocket)
websocket_thread.start()

def async_route(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        return asyncio.run(f(*args, **kwargs))
    return wrapped

@app.route('/get_ltp', methods=['POST'])
@async_route
async def get_ltp():
    data = request.json
    instrument = data.get('instrument')
    exchange = data.get('exchange')

    if not instrument or not exchange:
        return jsonify({"error": "Both instrument and exchange are required in the JSON payload"}), 400

    result = await websocket_server.get_ltp(instrument, exchange)
    return jsonify({"ltp": result})


@app.route('/get_multiple_ltp', methods=['POST'])
async def get_multiple_ltp():
    data = request.json
    instruments = data.get('instruments')
    exchange = data.get('exchange')

    if not instruments or not exchange:
        return jsonify({"error": "Both instruments (as a list) and exchange are required in the JSON payload"}), 400

    results = await websocket_server.get_multiple_ltp(instruments, exchange)
    return jsonify(results)


@app.route('/subscribe', methods=['POST'])
def subscribe():
    data = request.json
    instruments = data.get('instruments')
    exchange = data.get('exchange')

    if not instruments or not exchange:
        return jsonify({"error": "Both instruments (as a list) and exchange are required in the JSON payload"}), 400

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    success, message = loop.run_until_complete(websocket_server.subscribe(instruments, exchange))

    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 400


if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5001)
