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

@app.route('/jainam/close-l1', methods=['POST'])
def close_l1():
    strategy_id = request.json.get('strategy_id')
    if strategy_id in dummy_strategies:
        dummy_strategies[strategy_id]['strategy'].close_leg1()
        return jsonify({'status': 'Leg 1 closed successfully', 'closing_l1': True})
    return jsonify({'status': 'error', 'message': 'Strategy not found'}), 404

@app.route('/jainam/close-l2', methods=['POST'])
def close_l2():
    strategy_id = request.json.get('strategy_id')
    if strategy_id in dummy_strategies:
        dummy_strategies[strategy_id]['strategy'].close_leg2()
        return jsonify({'status': 'Leg 2 closed successfully', 'closing_l2': True})
    return jsonify({'status': 'error', 'message': 'Strategy not found'}), 404

@app.route('/jainam/stop-strategy', methods=['POST'])
def stop_strategy():
    strategy_id = request.json.get('strategy_id')
    if strategy_id in dummy_strategies:
        dummy_strategies[strategy_id]['strategy'].close_position()
        return jsonify({'success': True})
    return jsonify({'status': 'error', 'message': 'Strategy not found'}), 404

import random
class DummyStrategy:
    def __init__(self):
        self.leg1_status = 'open'
        self.leg2_status = 'open'
        self.total_pnl = random.uniform(-1000, 1000)

    def get_status(self):
        return {
            'leg1_status': self.leg1_status,
            'leg2_status': self.leg2_status,
            'leg1_data': {
                'instrument': 'NIFTY23JUN19000CE',
                'orderType': 'MARKET',
                'productType': 'NRML',
                'quantity': 50
            },
            'leg2_data': {
                'instrument': 'NIFTY23JUN19100PE',
                'orderType': 'MARKET',
                'productType': 'NRML',
                'quantity': 50
            },
            'order_data': {
                'entryTime': (datetime.now() - timedelta(hours=2)).isoformat(),
                'adjustment': 1.5,
                'adjustmentCycle': 'Cycle 1',
                'maxLoss': {'type': 'MTM', 'value': 5000},
                'target': {'type': 'MTM', 'value': 10000},
                'exitTime': (datetime.now() + timedelta(hours=4)).isoformat(),
                'entryPriceL1': 150.25,
                'entryPriceL2': 140.75,
                'lotsL1': 1,
                'lotsL2': 1
            },
            'total_pnl': self.total_pnl
        }
    
    def close_leg1(self):
        self.leg1_status = 'closed'

    def close_leg2(self):
        self.leg2_status = 'closed'

    def close_position(self):
        self.leg1_status = 'closed'
        self.leg2_status = 'closed'

def dummy_run_strategy():
    while True:
        time.sleep(1)

# Dummy strategies dictionary
dummy_strategies = {
    'strategy1': {
        'strategy': DummyStrategy(),
        'user_email': 'user1@example.com',
        'thread': Thread(target=dummy_run_strategy)
    },
    'strategy2': {
        'strategy': DummyStrategy(),
        'user_email': 'user2@example.com',
        'thread': Thread(target=dummy_run_strategy)
    }
}

# Start the dummy threads
for strategy_info in dummy_strategies.values():
    strategy_info['thread'].start()

# Function to update dummy data (to simulate changes)
def update_dummy_data():
    for strategy_info in dummy_strategies.values():
        strategy = strategy_info['strategy']
        strategy.total_pnl += random.uniform(-100, 100)
        strategy.leg1_status = random.choice(['open', 'closed'])
        strategy.leg2_status = random.choice(['open', 'closed'])

def emit_strategy_status():
    # print("emit_strategy_status function started")
    while True:
        try:
            update_dummy_data()  # Simulate changes in the data
            for strategy_id, strategy_info in dummy_strategies.items():
                status = strategy_info['strategy'].get_status()
                print(f"Emitting update for strategy {strategy_id}")
                socketio.emit('strategy_update', {
                    'strategy_id': strategy_id,
                    'status': status
                })
            # print("Finished processing all strategies")
        except Exception as e:
            print(f"Error in emit_strategy_status: {str(e)}")
        time.sleep(1)

# def emit_strategy_status():
#     while True:
#         try:
#             for strategy_id, strategy in strategy_manager.strategies.items():
#                 status = strategy.get_status() 
#                 socketio.emit('strategy_update', {
#                     'strategy_id': strategy_id,
#                     'status': status
#                 })
#         except Exception as e:
#             print(f"Error in emit_strategy_status: {str(e)}")
#         time.sleep(1)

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

    print("Starting emit_strategy_status background task")  # Add this line
    socketio.start_background_task(emit_strategy_status)
    print("emit_strategy_status background task started") 
    
    try:
        while True:
            pass
    except KeyboardInterrupt:
        websocket_manager.stop()
        # for strategy_id in list(strategy_manager.strategies.keys()):
        #     strategy_manager.cleanup_strategy(strategy_id)
        print("Shutting down...")


