from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_pymongo import PyMongo
from bson.objectid import ObjectId
import os, requests
from urllib.parse import urlencode
from datetime import timedelta
from core.common.decorators import extract_keys
from core.xts.xts import XTS, Order
from core.strategy import Strategy
from threading import Thread


app = Flask(__name__)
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

################# Jainam ####################

@app.route('/jainam/login', methods=['POST'])
@extract_keys('apiKey', 'secretKey')
def login_jainam(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'])
        result = jainam_instance.login()
        return jsonify(result)          
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/customer-details', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken', 'userId')
def get_customer_details(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getCustomerDetails(userID=request_data['userId'])
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/funds', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken', 'userId')
def get_funds(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getFunds(userID = request_data['userId']) ## actual user id
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/order-book', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken')
def get_order_book(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getOrderBook(userID = "*****")
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/trade-book', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken')
def get_trade_book(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getTradeBook(userID = "*****")
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/single-order-status', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'uniqueOrderId', 'accessToken')
def get_single_order_status(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        orderID = request_data['uniqueOrderId']
        result = jainam_instance.getOrderStatus(orderID)
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/holdings', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken') # don't use as of now no mapping
def get_holdings(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getHolding(userID = "*****")
        if result is None:
            return jsonify({'error@route': 'No holdings found', "status": 1}), 500
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/position', methods=['POST'])  
@extract_keys('apiKey', 'secretKey', 'accessToken')
def get_position(request_data):
    try:
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.getPosition()
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/order-place', methods=['POST'])
@extract_keys('apiKey', 'secretKey','order', 'accessToken')
def place_order(request_data):
    try:
        order_data = request_data['order']
        order = Order(**order_data)
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.placeOrder(order = order, clientID = "*****")
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500


@app.route('/jainam/order-modify', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'order', 'uniqueOrderId', 'accessToken')
def modify_order(request_data):
    try:
        orderID = request_data['uniqueOrderId']
        order_data = request_data['order']
        order = Order(**order_data) # translate orderunique identifier to unique order id
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.modifyOrder(order=order, orderID=orderID, clientID = "*****")
        result = result.to_dict()
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500
    

@app.route('/jainam/order-cancel', methods=['POST'])
@extract_keys('apiKey', 'secretKey', 'accessToken')
def cancel_order(request_data):
    try:
        orderID = request_data['orderID']
        orderUniqueIdentifier = request_data['orderUniqueIdentifier']
        jainam_instance = XTS(api_key=request_data['apiKey'], secret_key=request_data['secretKey'], access_token=request_data['accessToken'])
        result = jainam_instance.cancelOrder(orderID=orderID, orderUniqueIdentifier=orderUniqueIdentifier, clientID = "*****")
        return jsonify(result)
    except Exception as error:
        return jsonify({'error@route': str(error), "status": 1}), 500
    
## above routes not to be used

# def run_strategy_in_thread(data):
#     strategy = Strategy(data)
#     strategy.run_strategy()

# @app.route('/jainam/start-strategy', methods=['POST'])
# def start_strategy():
#     data = request.json
#     print(data)
#     # thread = Thread(target=run_strategy_in_thread, args=(data,))
#     # thread.start()
#     return jsonify({'status': 'Strategy started successfully'})

def run_strategy_in_thread(data):
    try:
        strategy = Strategy()  

        strategy.get_order_from_frontend(data, user_email=data.get('useremail', 'test@gmail.com'))
        strategy.start(data)
    except Exception as e:
        print(f"Error in strategy execution: {str(e)}")

@app.route('/jainam/start-strategy', methods=['POST'])
def start_strategy():
    data = request.json
    print("Received data:", data)

    required_fields = ['entryTime', 'exitTime', 'adjustment', 'adjustmentCycle', 'maxLoss', 'target', 'leg1', 'leg2']
    for field in required_fields:
        if field not in data:
            return jsonify({'status': 'error', 'message': f'Missing required field: {field}'}), 400

    # thread = Thread(target=run_strategy_in_thread, args=(data,))
    # thread.start()

    return jsonify({'status': 'Strategy started successfully'})

if __name__ == '__main__':
    app.run(debug=True)