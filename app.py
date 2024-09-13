# app.py
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, flash
from core.websocket_angelone_FnO.websocket_angelone_FnO import WebsocketLoginManager, AngelWebSocketClient
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from core.strategy_manager_controller2 import StrategyManagerController2
from core.master_scripmaster import update_database
from datetime import datetime, timedelta, timezone
from core.strategy_manager import StrategyManager
from flask_socketio import SocketIO
from bson.objectid import ObjectId
from urllib.parse import urlencode
from flask_pymongo import PyMongo
from threading import Thread
from core.pnl.pnl import Pnl
from typing import Set
import requests
import sqlite3
import time
import uuid
import os


db_filename = os.path.join(os.path.dirname(__file__), 'core', 'scrip_master.db')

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
    return render_template('index.html', current_user=current_user, initial_content='home')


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
        user_info = requests.get(userinfo_endpoint,
                                 headers={'Authorization': f'Bearer {tokens["access_token"]}'}).json()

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


@app.route('/all-instruments', methods=['POST']) # give all symbols mathced to word that is passed, minimum 3 characters, used for options
def get_symbol_name():
    try:
        data = request.json
        symbols = data.get('symbols')
        if not symbols:
            return jsonify({'match': "No symbols provided", 'status': 1})
        results = set()
        for symbol in symbols:
            result = get_matching_names(symbol.upper())
            results.update(result)
        return jsonify({'match': list(results), 'status': 0})
    except Exception as error:
        return jsonify({"error@route": str(error), "status": 1}), 500


def get_matching_names(symbol: str) -> Set[str]:
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT DISTINCT Symbol FROM angelOne_scrip_data WHERE Symbol LIKE ? OR Name LIKE ?", (f'{symbol}%', f'% {symbol}%'))
        results = set(row[0] for row in cursor.fetchall())
        return results
    finally:
        conn.close()


########## above is the code for login and authentication ##########
########## below is the code for strategy execution and emiting data to frontend ##########

login_manager = WebsocketLoginManager()
websocket_client = AngelWebSocketClient(login_manager)
strategy_manager = StrategyManager(websocket_client)
strategy_manager_controller2 = StrategyManagerController2(websocket_client)

@app.route('/jainam/start-strategy', methods=['POST'])
def start_strategy():
    data = request.json
    print("Received data:", data)

    required_fields = ['entryTime', 'exitTime', 'adjustment', 'adjustmentCycle', 'maxLoss', 'target', 'leg1', 'leg2']
    for field in required_fields:
        if field not in data:
            return jsonify({'status': 'error', 'message': f'Missing required field: {field}'}), 400

    try:
        entry_time = datetime.strptime(data['entryTime'], "%Y-%m-%dT%H:%M:%S")
        exit_time = datetime.strptime(data['exitTime'], "%Y-%m-%dT%H:%M:%S")
        if exit_time <= entry_time:
            return jsonify({'status': 'error', 'message': 'Exit Time must be greater than Entry Time'}), 400
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid time format. Use %Y-%m-%dT%H:%M:%S '}), 400

    leg1 = data['leg1']['instrument']
    leg2 = data['leg2']['instrument']

    if ('PE' in leg1 and 'PE' in leg2) or ('CE' in leg1 and 'CE' in leg2):
        return jsonify(
            {'status': 'error', 'message': 'Both legs cannot be puts or calls. One must be PE and the other CE'}), 400

    strategy_id = str(uuid.uuid4())

    cycle_started = strategy_manager.create_and_start_strategy(strategy_id, data.get('useremail', 'test@gmail.com'), data)
    if cycle_started:
        return jsonify({'status': 'Strategy created and cycle started successfully', 'strategy_id': strategy_id})
    else:
        return jsonify({'status': 'Strategy created but cycle failed to start', 'strategy_id': strategy_id})

@app.route('/jainam/stop-strategy', methods=['POST'])
def stop_strategy():
    strategy_id = request.json.get('strategy_id')
    if not strategy_id:
        return jsonify({'status': 'error', 'message': 'Missing strategy_id'}), 400
    print(f'Request to stop strategy {strategy_id}')
    success = strategy_manager.stop_strategy(strategy_id)
    return jsonify({'success': success})

@app.route('/jainam/start-controller2', methods=['POST'])
def start_strategy_controller2():
    data = request.json
    print("Received data for Controller 2:", data)

    required_fields = ['entryTime', 'exitTime', 'maxLoss', 'target', 'leg']
    for field in required_fields:
        if field not in data:
            return jsonify({'status': 'error', 'message': f'Missing required field: {field}'}), 400

    try:
        entry_time = datetime.strptime(data['entryTime'], "%Y-%m-%dT%H:%M:%S")
        exit_time = datetime.strptime(data['exitTime'], "%Y-%m-%dT%H:%M:%S")
        if exit_time <= entry_time:
            return jsonify({'status': 'error', 'message': 'Exit Time must be greater than Entry Time'}), 400
    except ValueError:
        return jsonify({'status': 'error', 'message': 'Invalid time format. Use %Y-%m-%dT%H:%M:%S '}), 400

    strategy_id = str(uuid.uuid4())

    cycle_started = strategy_manager_controller2.create_and_start_strategy(strategy_id, data.get('useremail', 'test@gmail.com'), data)
    if cycle_started:
        return jsonify({'status': 'Strategy created and cycle started successfully', 'strategy_id': strategy_id})
    else:
        return jsonify({'status': 'Strategy created but cycle failed to start', 'strategy_id': strategy_id})

@app.route('/jainam/stop-controller2', methods=['POST'])
def stop_strategy_controller2():
    strategy_id = request.json.get('strategy_id')
    if not strategy_id:
        return jsonify({'status': 'error', 'message': 'Missing strategy_id'}), 400
    print(f'Request to stop Controller 2 strategy {strategy_id}')
    success = strategy_manager_controller2.stop_strategy(strategy_id)
    return jsonify({'success': success})

def emit_strategy_status():
    while True:
        try:
            # print("emiting controller 111111")
            for strategy_id, strategy in strategy_manager.strategies.items():
                status = strategy['strategy'].get_status()
                socketio.emit('strategy_update', {
                    'strategy_id': strategy_id,
                    'status': status
                })
        except Exception as e:
            print(f"Error in emit_strategy_status: {str(e)}")
        time.sleep(1)

def emit_strategy_status_controller2():
    while True:
        try:
            # print("emiting contorller 22222222")
            for strategy_id, strategy in strategy_manager_controller2.strategies.items():
                status = strategy['strategy'].get_status()
                socketio.emit('strategy_update_controller2', {
                    'strategy_id': strategy_id,
                    'status': status
                })
        except Exception as e:
            print(f"Error in emit_strategy_status_controller2: {str(e)}")
        time.sleep(1)

def schedule_database_updates():
    while True:
        now = datetime.now()
        current_time = now.time()
        update_windows = [
            (datetime.strptime("09:00", "%H:%M").time(), datetime.strptime("09:20", "%H:%M").time()),
            (datetime.strptime("15:00", "%H:%M").time(), datetime.strptime("15:20", "%H:%M").time())
        ]
        for start, end in update_windows:
            if start <= current_time <= end:
                print(f"Running database update at {now}")
                update_database()
                time.sleep(21 * 60)
                break
        else:
            time.sleep(300)

@app.route('/api/pnl-data')
@login_required
def get_pnl_data():
    Pnl().update_pnl()
    pnl_data = list(mongo.db.pnl_chart_data.find({},
                                                 {'_id': 0, 'strategy_date': 1, 'realized_pnl': 1,
                                                  'strategy_id': 1}).sort('strategy_date', -1))
    for item in pnl_data:
        item['strategy_date'] = item['strategy_date'].replace(tzinfo=timezone.utc).isoformat()
    return jsonify(pnl_data)

@socketio.on('connect')
def handle_connect():
    print("Client connected")

@socketio.on('disconnect')
def handle_disconnect():
    print("Client disconnected")

def start_websocket_client():
    websocket_client.connect()

def update_db():
    try:
        print("strarting updating jainam and angelone token db")
        update_database()
        print("finished updating jainam and angelone token db")
    except Exception as e:
        print(f"db not updated{e}")


if __name__ == '__main__':
    flask_thread = Thread(target=app.run, kwargs={'port': 5000})
    flask_thread.start()

    socketio.start_background_task(emit_strategy_status)
    socketio.start_background_task(emit_strategy_status_controller2)

    websocket_thread = Thread(target=start_websocket_client)
    websocket_thread.start()

    update_db()

    # db_update_thread = Thread(target=schedule_database_updates)
    # db_update_thread.start()

    try:
        while True:
            pass
    except KeyboardInterrupt:
        print("Shutting down...")
        websocket_thread.join()
        flask_thread.join()
        # db_update_thread.join()

