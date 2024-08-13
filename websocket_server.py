# flask_websocket_server.py
from flask import Flask, request, jsonify
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient
import asyncio
from logzero import logger
import threading
from flask_cors import CORS

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})


class WebSocketServer:
    def __init__(self):
        self.login_manager = WebsocketLoginManager()
        self.subscribed_instruments = set()
        self.waiting_for_symbol = None
        self.symbol_data_ready = asyncio.Event()
        self.latest_data = None
        self.ws_client = AngelWebSocketClient(self.login_manager, on_data_callback=self.on_market_data)

    def on_market_data(self, transformed_data):
        logger.debug(f"on_market_data called with: {transformed_data}")
        logger.info(f"Received data: {transformed_data}")
        if self.waiting_for_symbol and transformed_data['stockSymbol'] == self.waiting_for_symbol:
            logger.debug(f"Data matches waiting symbol: {self.waiting_for_symbol}")
            self.latest_data = transformed_data
            self.symbol_data_ready.set()
        else:
            logger.debug(f"Data does not match waiting symbol. Waiting for: {self.waiting_for_symbol}, Received: {transformed_data.get('stockSymbol')}")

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
        self.waiting_for_symbol = instrument
        subscribed, message = await self.subscribe([instrument], exchange)
        if not subscribed:
            return f"Failed to subscribe to instrument: {message}"
        self.symbol_data_ready.clear()
        await self.symbol_data_ready.wait()
        self.waiting_for_symbol = None
        result = self.latest_data[
            'last_traded_price'] if self.latest_data and 'last_traded_price' in self.latest_data else "No data available"
        self.latest_data = None
        return result


websocket_server = WebSocketServer()


def run_websocket():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(websocket_server.start_websocket())
    loop.run_forever()


# Start WebSocket client in a separate thread
websocket_thread = threading.Thread(target=run_websocket)
websocket_thread.start()


@app.route('/get_ltp', methods=['POST'])
def get_ltp():
    data = request.json
    instrument = data.get('instrument')
    exchange = data.get('exchange')

    if not instrument or not exchange:
        return jsonify({"error": "Both instrument and exchange are required in the JSON payload"}), 400

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    result = loop.run_until_complete(websocket_server.get_ltp(instrument, exchange))

    return jsonify({"ltp": result})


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
