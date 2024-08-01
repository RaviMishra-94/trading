from flask import Flask, jsonify, render_template
from flask_socketio import SocketIO
import threading
import time
import random
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_pymongo import PyMongo
from bson.objectid import ObjectId
import os, requests
from urllib.parse import urlencode
from datetime import timedelta
from core.strategy import Strategy
from threading import Thread
import threading, time
from flask_socketio import SocketIO, emit

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")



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

dummy_strategy_data = {
    'leg1_status': {
        'instrument': 'BANKNIFTY23AUG44000CE',
        'ltp': 100.0
    },
    'leg2_status': {
        'instrument': 'BANKNIFTY23AUG44500PE',
        'ltp': 150.0
    },
    'order_data': {
        'lotsL1': 1,
        'lotsL2': 1,
        'entryPriceL1': 95.0,
        'entryPriceL2': 145.0,
        'maxLoss': {'value': 1000, 'type': 'MTM'},
        'target': {'value': 5, 'type': 'Percentage'}
    },
    'total_pnl': 100.0
}

@app.route('/jainam/start-strategy', methods=['POST'])
def start_strategy():
    return jsonify({'status': 'Strategy started successfully'})

@app.route('/jainam/stop-strategy', methods=['POST'])
def stop_strategy():
    print('Strategy stopped')
    return jsonify({'success': True})

@app.route('/jainam/close-l1', methods=['POST'])
def close_l1():
    print('Leg 1 closed')
    return jsonify({'status': 'Leg 1 closed successfully', 'closingL1': True})

@app.route('/jainam/close-l2', methods=['POST'])
def close_l2():
    print('Leg 2 closed')
    return jsonify({'status': 'Leg 2 closed successfully', 'closingL2': True})

def emit_dummy_strategy_data():
    while True:
        dummy_strategy_data['leg1_status']['ltp'] += random.uniform(-1, 1)
        dummy_strategy_data['leg2_status']['ltp'] += random.uniform(-1, 1)
        socketio.emit('strategy_update', {
            'leg1': dummy_strategy_data['leg1_status'],
            'leg2': dummy_strategy_data['leg2_status'],
            'order_data': dummy_strategy_data['order_data'],
            'total_pnl': dummy_strategy_data['total_pnl']
        })
        time.sleep(5)

if __name__ == '__main__':
    strategy_thread = threading.Thread(target=emit_dummy_strategy_data)
    strategy_thread.daemon = True
    strategy_thread.start()
    socketio.run(app, debug=True)