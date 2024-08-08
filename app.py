from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_pymongo import PyMongo
from bson.objectid import ObjectId
import os, requests
from urllib.parse import urlencode
from datetime import timedelta
from core.strategy import Strategy
from core.strategy_manager import StrategyManager  
from threading import Thread
import threading, time
from flask_socketio import SocketIO, emit
import uuid  
from core.ws_manager import websocket_manager
import json
from datetime import datetime

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")
app.secret_key = os.urandom(24)
app.config["MONGO_URI"] = "mongodb://localhost:27017/prateek_legs"
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=24)

mongo = PyMongo(app)

# Configuration for Google OAuth
GOOGLE_CLIENT_ID = '969586382373-uu92plprqnetpsr4k668u6lbmmtnu59k.apps.googleusercontent.com'
GOOGLE_CLIENT_SECRET = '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'
GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"

# Setup Flask-Login
login_manager = LoginManager(app)
login_manager.login_view = 'login'

class User(UserMixin):
    def __init__(self, user_doc):
        self.id = str(user_doc['_id'])
        self.name = user_doc['name']
        self.email = user_doc['email']

@login_manager.user_loader
def load_user(user_id):
    user_doc = mongo.db.users.find_one({"_id": ObjectId(user_id)})
    return User(user_doc) if user_doc else None

def is_allowed_user(email):
    allowed_users_doc = mongo.db.allowed_users.find_one({"_id": "legs123456"})
    return allowed_users_doc and email in allowed_users_doc.get('users', [])

# Routes
@app.route('/')
@login_required
def index():
    return render_template('index.html', current_user=current_user)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        if not is_allowed_user(email):
            flash('You are not allowed to access this application. Please contact the admin.', 'error')
            return render_template('login.html')
        
        user_doc = mongo.db.users.find_one({"email": email})
        if user_doc and user_doc['password'] == password:  # In production, use proper password hashing
            user = User(user_doc)
            login_user(user)
            session.permanent = True
            return redirect(url_for('index'))
        else:
            flash('Login failed. Invalid email or password.', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/login/google')
def login_google():
    google_provider_cfg = requests.get(GOOGLE_DISCOVERY_URL).json()
    authorization_endpoint = google_provider_cfg["authorization_endpoint"]

    request_uri = authorization_endpoint + "?" + urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "response_type": "code",
        "scope": "openid email profile",
        "redirect_uri": url_for("authorize_google", _external=True),
    })

    return redirect(request_uri)

@app.route('/authorize/google')
def authorize_google():
    try:
        code = request.args.get("code")
        google_provider_cfg = requests.get(GOOGLE_DISCOVERY_URL).json()
        token_endpoint = google_provider_cfg["token_endpoint"]

        token_url, headers, body = prepare_token_request(
            token_endpoint,
            authorization_response=request.url,
            redirect_url=url_for("authorize_google", _external=True),
            code=code
        )
        token_response = requests.post(
            token_url,
            headers=headers,
            data=body,
            auth=(GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET),
        )

        tokens = token_response.json()
        
        userinfo_endpoint = google_provider_cfg["userinfo_endpoint"]
        user_info = requests.get(userinfo_endpoint, headers={'Authorization': f'Bearer {tokens["access_token"]}'}).json()

        if not is_allowed_user(user_info["email"]):
            flash('You are not allowed to access this application. Please contact the admin.', 'error')
            return redirect(url_for('login'))

        user_doc = mongo.db.users.find_one_and_update(
            {"email": user_info["email"]},
            {"$set": {
                "name": user_info["name"],
                "email": user_info["email"],
                "google_id": user_info["sub"]
            }},
            upsert=True,
            return_document=True
        )

        user = User(user_doc)
        login_user(user)
        session.permanent = True

        return redirect(url_for("index"))
    except Exception as e:
        print(f"Error during Google authorization: {str(e)}")
        flash('An error occurred during login. Please try again.', 'error')
        return redirect(url_for('login'))

@app.route('/get_content/<page>')
@login_required
def get_content(page):
    return render_template(f'{page}.html')

@app.route('/api/check-auth')
@login_required
def check_auth():
    return jsonify({
        'authenticated': current_user.is_authenticated,
        'user': {
            'name': current_user.name,
            'email': current_user.email
        } if current_user.is_authenticated else None
    })

@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

def prepare_token_request(url, code=None, **kwargs):
    from urllib.parse import urlparse, urlencode
    
    client_id = GOOGLE_CLIENT_ID
    client_secret = GOOGLE_CLIENT_SECRET
    redirect_uri = kwargs.get('redirect_url', '')

    params = {
        'client_id': client_id,
        'client_secret': client_secret,
        'code': code,
        'grant_type': 'authorization_code',
        'redirect_uri': redirect_uri,
    }

    headers = {'Content-Type': 'application/x-www-form-urlencoded'}
    body = urlencode(params)
    return url, headers, body

########## above is the code for login and authentication ##########
########## below is the code for strategy execution and emiting data to frontend ##########

strategy_manager = StrategyManager()


@app.route('/jainam/start-strategy', methods=['POST'])
def start_strategy():
    data = request.json
    print("Received data:", data)

    required_fields = ['entryTime', 'exitTime', 'adjustment', 'adjustmentCycle', 'maxLoss', 'target', 'leg1', 'leg2']
    for field in required_fields:
        if field not in data:
            return jsonify({'status': 'error', 'message': f'Missing required field: {field}'}), 400

    strategy_id = str(uuid.uuid4())
    strategy_manager.create_and_start_strategy(strategy_id, data.get('useremail', 'test@gmail.com'), data)

    return jsonify({'status': 'Strategy created and started successfully', 'strategy_id': strategy_id})

@app.route('/jainam/stop-strategy', methods=['POST'])
def stop_strategy():
    strategy_id = request.json.get('strategy_id')
    if not strategy_id:
        return jsonify({'status': 'error', 'message': 'Missing strategy_id'}), 400

    print(f'Request to stop strategy {strategy_id}')
    success = strategy_manager.stop_strategy(strategy_id)
    return jsonify({'success': success})

@app.route('/jainam/close-l1', methods=['POST'])
def close_l1():
    strategy_id = request.json.get('strategy_id')
    if not strategy_id:
        return jsonify({'status': 'error', 'message': 'Missing strategy_id'}), 400

    print(f'Request to close leg 1 for strategy {strategy_id}')
    closing_l1 = strategy_manager.close_leg(strategy_id, 1)
    return jsonify({'status': 'Leg 1 closed successfully', 'closing_l1': closing_l1})

@app.route('/jainam/close-l2', methods=['POST'])
def close_l2():
    strategy_id = request.json.get('strategy_id')
    if not strategy_id:
        return jsonify({'status': 'error', 'message': 'Missing strategy_id'}), 400

    print(f'Request to close leg 2 for strategy {strategy_id}')
    closing_l2 = strategy_manager.close_leg(strategy_id, 2)
    return jsonify({'status': 'Leg 2 closed successfully', 'closing_l2': closing_l2})

# class CustomJSONEncoder(json.JSONEncoder):
#     def default(self, obj):
#         if isinstance(obj, datetime):
#             return obj.isoformat()
#         elif hasattr(obj, '__dict__'):
#             return obj.__dict__
#         else:
#             return str(obj)

# def json_serializable(data):
#     return json.loads(json.dumps(data, cls=CustomJSONEncoder))

def emit_strategy_status():
    while True:
        try:
            # print(f"Number of strategies: {len(strategy_manager.strategies)}")
            # print(strategy_manager.strategies)
            for strategy_id, strategy in strategy_manager.strategies.items():
                status = strategy['strategy'].get_status()
                # status = strategy.get_status() 
                socketio.emit('strategy_update', {
                    'strategy_id': strategy_id,
                    'status': status
                })
        except Exception as e:
            print(f"Error in emit_strategy_status: {str(e)}")
        time.sleep(1)

@socketio.on('connect')
def handle_connect():
    print("Client connected")

@socketio.on('disconnect')
def handle_disconnect():
    print("Client disconnected")

websocket_manager.start()

if __name__ == '__main__':
    flask_thread = threading.Thread(target=app.run, kwargs={'port': 5000})
    flask_thread.start()

    socketio.start_background_task(emit_strategy_status)
    
    try:
        while True:
            pass
    except KeyboardInterrupt:
        websocket_manager.stop()
        # for strategy_id in list(strategy_manager.strategies.keys()):
        #     strategy_manager.cleanup_strategy(strategy_id)
        print("Shutting down...")


####################################to be used when logic is implemented####################################
# to test websocket externally
# @app.route('/subscribe', methods=['POST'])
# def subscribe():
#     strategy_id = request.json.get('strategy_id')
#     if not strategy_id:
#         return jsonify({"error": "Missing strategy_id"}), 400

#     strategy = strategy_manager.get_strategy(strategy_id)
#     if not strategy or not strategy.ws_client:
#         return jsonify({"error": "Strategy or WebSocket client not found"}), 500

#     data = request.json
#     symbol = data.get('symbol')
#     exchange = data.get('exchange')
#     segment = data.get('segment')
#     mode = data.get('mode', 1)

#     if not all([symbol, exchange, segment]):
#         return jsonify({"error": "Missing required parameters"}), 400

#     if strategy.ws_client.subscribe(symbol, exchange, segment, mode):
#         return jsonify({"message": f"Subscribed to {symbol} on {exchange} ({segment})"}), 200
#     else:
#         return jsonify({"error": "Subscription failed"}), 500

# to test websocket externally
# @app.route('/unsubscribe', methods=['POST'])
# def unsubscribe():
#     strategy_id = request.json.get('strategy_id')
#     if not strategy_id:
#         return jsonify({"error": "Missing strategy_id"}), 400

#     strategy = strategy_manager.get_strategy(strategy_id)
#     if not strategy or not strategy.ws_client:
#         return jsonify({"error": "Strategy or WebSocket client not found"}), 500

#     data = request.json
#     symbol = data.get('symbol')
#     exchange = data.get('exchange')
#     segment = data.get('segment')
#     mode = data.get('mode', 1)

#     if not all([symbol, exchange, segment]):
#         return jsonify({"error": "Missing required parameters"}), 400

#     if strategy.ws_client.unsubscribe(symbol, exchange, segment, mode):
#         return jsonify({"message": f"Unsubscribed from {symbol} on {exchange} ({segment})"}), 200
#     else:
#         return jsonify({"error": "Unsubscription failed"}), 500

# to test get_ltp in strategy
# @app.route('/get-ltp', methods=['POST'])  
# def get_ltp():
#     strategy_id = request.json.get('strategy_id')
#     if not strategy_id:
#         return jsonify({"error": "Missing strategy_id"}), 400

#     strategy = strategy_manager.get_strategy(strategy_id)
#     if not strategy:
#         return jsonify({"error": "Strategy not found"}), 500

#     data = request.json
#     symbol = data.get('symbol')
   
#     ltp = strategy.get_ltp(symbol)
#     return jsonify({"ltp": ltp})