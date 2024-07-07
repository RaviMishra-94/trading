from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import os
import requests
from urllib.parse import urlencode

app = Flask(__name__)
app.secret_key = os.urandom(24)

# Configuration for Google OAuth
GOOGLE_CLIENT_ID = '969586382373-uu92plprqnetpsr4k668u6lbmmtnu59k.apps.googleusercontent.com'
GOOGLE_CLIENT_SECRET = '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'
GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"

# Setup Flask-Login
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Mock database of users (replace with your actual database logic)
class User(UserMixin):
    def __init__(self, id, name, email):
        self.id = id
        self.name = name
        self.email = email

users = {}

@login_manager.user_loader
def load_user(user_id):
    return users.get(user_id)

# Routes
@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        # Simulate login logic (replace with actual authentication)
        if email in users and users[email].email == email:
            user = users[email]
            login_user(user)
            return redirect(url_for('index'))
        else:
            return 'Login failed. Invalid email or password.'
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/login/google')
def login_google():
    # Find out what URL to hit for Google login
    google_provider_cfg = requests.get(GOOGLE_DISCOVERY_URL).json()
    authorization_endpoint = google_provider_cfg["authorization_endpoint"]

    # Use library to construct the request for Google login and provide
    # scopes that let you retrieve user's profile from Google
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

        # Prepare and send a request to get tokens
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

        # Parse the tokens
        tokens = token_response.json()
        
        # Now that you have tokens, let's fetch the user's profile
        userinfo_endpoint = google_provider_cfg["userinfo_endpoint"]
        user_info = requests.get(userinfo_endpoint, headers={'Authorization': f'Bearer {tokens["access_token"]}'}).json()

        # Create a user in your db with the information provided by Google
        user_id = user_info["sub"]
        user = User(user_id, user_info["name"], user_info["email"])
        users[user_id] = user

        # Begin user session by logging the user in
        login_user(user)

        # Send user back to homepage
        return redirect(url_for("index"))
    except Exception as e:
        print(f"Error during Google authorization: {str(e)}")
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
    from base64 import b64encode
    import secrets

    # Prepare the token request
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

if __name__ == '__main__':
    app.run(debug=True)