from core.angelone.angelOne_scrip_master import get_token_id_from_symbol, get_token_and_exchange_from_symbol
from core.body.Order import Order
from urllib.parse import urljoin
from logzero import logger
import requests as req
import logzero
import logging
import socket
import uuid
import time
import json
import ssl
import re
import os


log = logging.getLogger(__name__)


class AngelOne(object):
    _rootUrl = "https://apiconnect.angelbroking.com"
    _login_url = "https://smartapi.angelbroking.com/publisher-login"
    _default_timeout = 7  # seconds

    _routes = {
        "api.login": "/rest/auth/angelbroking/user/v1/loginByPassword",
        "api.logout": "/rest/secure/angelbroking/user/v1/logout",
        "api.token": "/rest/auth/angelbroking/jwt/v1/generateTokens",
        "api.refresh": "/rest/auth/angelbroking/jwt/v1/generateTokens",
        "api.user.profile": "/rest/secure/angelbroking/user/v1/getProfile",

        "api.order.place": "/rest/secure/angelbroking/order/v1/placeOrder",
        "api.order.modify": "/rest/secure/angelbroking/order/v1/modifyOrder",
        "api.order.cancel": "/rest/secure/angelbroking/order/v1/cancelOrder",
        "api.order.book": "/rest/secure/angelbroking/order/v1/getOrderBook",

        "api.trade.book": "/rest/secure/angelbroking/order/v1/getTradeBook",
        "api.holding": "/rest/secure/angelbroking/portfolio/v1/getHolding",
        "api.allholding": "/rest/secure/angelbroking/portfolio/v1/getAllHolding",
        "api.position": "/rest/secure/angelbroking/order/v1/getPosition",
        "api.funds": "/rest/secure/angelbroking/user/v1/getRMS",
        "api.order.status": "/rest/secure/angelbroking/order/v1/details/{uniqueorderid}",
        "api.market.data": "rest/secure/angelbroking/market/v1/quote/",

        "api.option.greek": "/rest/secure/angelbroking/marketData/v1/optionGreek",
    }

    # Fetching local and public IP addresses and MAC address of the device
    try:
        clientPublicIp = " " + req.get('https://api.ipify.org').text
        if " " in clientPublicIp:
            clientPublicIp = clientPublicIp.replace(" ", "")
        hostname = socket.gethostname()
        clientLocalIp = socket.gethostbyname(hostname)
    except Exception as e:
        print(e)
    finally:
        clientPublicIp = "106.193.147.98"
        clientLocalIp = "127.0.0.1"
    clientMacAddress = ':'.join(re.findall('..', '%012x' % uuid.getnode()))
    accept = "application/json"
    userType = "USER"
    sourceID = "WEB"

    def __init__(self, api_key=None, access_token=None, refresh_token=None, feed_token=None, userId=None, root=None,
                 debug=False, timeout=None, proxies=None, pool=None, disable_ssl=False, privateKey=None):
        self.debug = debug
        self.api_key = api_key
        self.session_expiry_hook = None
        self.disable_ssl = disable_ssl
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.feed_token = feed_token
        self.userId = userId
        self.proxies = proxies if proxies else {}
        self.root = root or self._rootUrl
        self.timeout = timeout or self._default_timeout
        self.Authorization = None
        self.clientLocalIP = self.clientLocalIp
        self.clientPublicIP = self.clientPublicIp
        self.clientMacAddress = self.clientMacAddress
        self.privateKey = api_key
        self.accept = self.accept
        self.userType = self.userType
        self.sourceID = self.sourceID

        # SSL Context creation
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.options |= ssl.OP_NO_TLSv1  # Disable TLS 1.0
        self.ssl_context.options |= ssl.OP_NO_TLSv1_1  # Disable TLS 1.1

        # Configure minimum TLS version to TLS 1.2
        self.ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2

        if not disable_ssl:
            self.reqsession = req.Session()
            if pool is not None:
                reqadapter = req.adapters.HTTPAdapter(**pool)
                self.reqsession.mount("https://", reqadapter)
            else:
                reqadapter = req.adapters.HTTPAdapter()
                self.reqsession.mount("https://", reqadapter)
            logger.info(f"in pool")
        else:
            # SSL disabled then use default ssl context
            self.reqsession = req

        # Create a log folder based on the current date
        log_folder = time.strftime("%Y-%m-%d", time.localtime())
        log_folder_path = os.path.join("ccxt_logs/angelOne_logs",
                                       log_folder)  # Construct the full path to the log folder
        os.makedirs(log_folder_path, exist_ok=True)  # Create the log folder if it doesn't exist
        log_path = os.path.join(log_folder_path, "app.log")  # Construct the full path to the log file
        logzero.logfile(log_path, loglevel=logging.ERROR)  # Output logs to a date-wise log file

        if pool:
            self.reqsession = req.Session()
            reqadapter = req.adapters.HTTPAdapter(**pool)
            self.reqsession.mount("https://", reqadapter)
            logger.info(f"in pool")
        else:
            self.reqsession = req

        # disable requests ssl warning
        req.packages.urllib3.disable_warnings()

    def requestHeaders(self):
        return {
            "Content-type": self.accept,
            "X-ClientLocalIP": self.clientLocalIp,
            "X-ClientPublicIP": self.clientPublicIp,
            "X-MACAddress": self.clientMacAddress,
            "Accept": self.accept,
            "X-PrivateKey": self.privateKey,
            "X-UserType": self.userType,
            "X-SourceID": self.sourceID
        }

    def setSessionExpiryHook(self, method):
        if not callable(method):
            raise ValueError("Invalid input type. Only functions are accepted")
        self.session_expiry_hook = method

    def login_url(self):
        """Get the remote login url to which a user should be redirected to initiate the login flow."""
        return "%s?api_key=%s" % (self._login_url, self.api_key)

    def _request(self, route, method, parameters=None):
        """Make an HTTP request"""
        params = parameters.copy() if parameters else {}

        uri = self._routes[route].format(**params)
        url = urljoin(self.root, uri)

        # Custom Headers
        headers = self.requestHeaders()

        # if self.access_token:
        #     #set authorisation header
        #     auth_header = self.access_token
        #     headers["Authorization"] = "Bearer {}".format(auth_header)

        if self.access_token:
            # set authorisation header
            if not self.access_token.startswith("Bearer "):
                self.access_token = "Bearer " + self.access_token
            headers["Authorization"] = self.access_token

        if self.debug:
            log.debug("Request: {method} {url} {params} {headers}".format(method=method, url=url, params=params,
                                                                          headers=headers))

        try:
            # print(json.dumps(params))
            # print(url)
            # print(headers)
            r = req.request(method,
                            url,
                            data=json.dumps(params) if method in ["POST", "PUT"] else None,
                            params=json.dumps(params) if method in ["GET", "DELETE"] else None,
                            headers=headers,
                            verify=not self.disable_ssl,
                            allow_redirects=True,
                            timeout=self.timeout,
                            proxies=self.proxies)

        except Exception as e:
            logger.error(
                f"Error occurred while making a {method} request to {url}. Headers: {headers}, Request: {params}, Response: {e}")
            raise e

        if self.debug:
            log.debug("Response: {code} {content}".format(code=r.status_code, content=r.content))

        # Validate content type
        if "json" in headers["Content-type"]:
            try:
                data = json.loads(r.content.decode("utf8"))

            except ValueError:
                raise ("Couldn't parse the JSON response received from the server: {content}".format(
                    content=r.content))

            return data

        elif "csv" in headers["Content-type"]:
            return r.content
        else:
            raise ("Unknown Content-type ({content_type}) with response: ({content})".format(
                content_type=headers["Content-type"],
                content=r.content))

    def _deleteRequest(self, route, params=None):
        """Alias for sending a DELETE request."""
        return self._request(route, "DELETE", params)

    def _putRequest(self, route, params=None):
        """Alias for sending a PUT request."""
        return self._request(route, "PUT", params)

    def _postRequest(self, route, params=None):
        """Alias for sending a POST request."""
        return self._request(route, "POST", params)

    def _getRequest(self, route, params=None):
        """Alias for sending a GET request."""
        return self._request(route, "GET", params)

    @staticmethod
    def _getTransactionType(order: Order) -> str:
        """Get transaction type for angel one
            :returns 'BUY' or 'SELL'"""
        transactionType = order.transactionType
        if re.match(r"^(BUY|SELL)$", transactionType, re.IGNORECASE):
            return transactionType.upper()
        else:
            logger.error(f"Invalid transaction type: {transactionType}")
            return ""

    @staticmethod
    def _getOrderType(order: Order) -> str:
        """Get order type for angel one
            :returns MARKET|LIMIT|STOPLOSS_LIMIT|STOPLOSS_MARKET"""
        orderType = order.orderType
        if re.match(r"^(MARKET|LIMIT|STOPLOSS_LIMIT|STOPLOSS_MARKET)$", orderType, re.IGNORECASE):
            return orderType.upper()
        else:
            logger.error(f"Invalid order type: {orderType}")
            return "LIMIT"

    @staticmethod
    def _getProductType(order: Order) -> str:
        """Get product type for angel one
            :returns INTRADAY|DELIVERY|CARRYFORWARD|MARGIN|BO"""
        productType = order.productType
        if re.match(r"^(INTRADAY|DELIVERY|CARRYFORWARD|MARGIN|BO)$", productType, re.IGNORECASE):
            return productType.upper()
        else:
            logger.error(f"Invalid product type: {productType}")
            return "DELIVERY"

    @staticmethod
    def _getDuration(order: Order) -> str:
        """Get duration for angel one
            :returns 'DAY' or 'IOC'"""
        duration = order.duration
        if re.match(r"^(DAY|IOC)$", duration, re.IGNORECASE):
            return duration.upper()
        else:
            logger.error(f"Invalid duration: {duration}")
            return "DAY"

    @staticmethod
    def _getExchange(order: Order) -> str | None:
        """Get exchange for angel one
            :returns 'NSE' or 'BSE' or 'MCX - MCX Commodity' or 'NFO - NSE Future and Options' or
            'CDS - Currency Derivative Segment' or 'BFO - BSE Future or Options' or None"""
        exch = order.exchange
        if re.match(r"^(NSE|BSE|MCX|NFO|CDS|BFO)$", exch, re.IGNORECASE):
            return exch.upper()
        else:
            logger.error(f"Invalid exchange: {exch}")
            return None

    def _getSymbolToken(self, order):
        """Get symbol token for angel one"""
        formatted_symbol = self._getTradingSymbolFromOrder(order)
        token = get_token_id_from_symbol(formatted_symbol, order.exchange)
        return str(token)

    @staticmethod
    def _getTradingSymbolFromOrder(order: Order) -> str:
        return order.tradingSymbol

    def generateSession(self, clientCode, password, totp):

        params = {
            "clientcode": clientCode,
            "password": password,  # actually the pin
            "totp": totp
        }
        loginResponse = self._postRequest("api.login", params)

        if loginResponse['status'] == True:
            jwtToken = loginResponse['data']['jwtToken']
            self.access_token = jwtToken
            refreshToken = loginResponse['data']['refreshToken']
            feedToken = loginResponse['data']['feedToken']
            self.refresh_token = refreshToken
            self.feed_token = feedToken
            user = self.getProfile(refreshToken)

            id = user['data']['clientcode']
            self.userId = id
            user['data']['jwtToken'] = "Bearer " + jwtToken
            user['data']['refreshToken'] = refreshToken
            user['data']['feedToken'] = feedToken

            return user
        else:
            return loginResponse

    def terminateSession(self, clientCode):
        logoutResponse = self._postRequest("api.logout", {"clientcode": clientCode})
        return logoutResponse

    def generateToken(self, refreshToken):
        response = self._postRequest('api.token', {
            "refreshToken": refreshToken
        })
        if response.get('status'):
            jwtToken = response['data']['jwtToken']
            feedToken = response['data']['feedToken']
            self.access_token = jwtToken
            self.feed_token = feedToken
            return response
        else:
            '''when there is some issue in respone, 'status' key goes missing, codes gives keyError 
               and hence the below code is written to handle it.'''
            return response

    def renewAccessToken(self):
        response = self._postRequest('api.refresh', {
            "jwtToken": self.access_token,
            "refreshToken": self.refresh_token
        })

        tokenSet = {}

        if "jwtToken" in response:
            tokenSet['jwtToken'] = response['data']['jwtToken']
        else:
            return response

        tokenSet['clientcode'] = self.userId
        tokenSet['refreshToken'] = response['data']['refreshToken']

        return tokenSet

    def getProfile(self, refreshToken):
        user = self._getRequest("api.user.profile", {"refreshToken": refreshToken})
        return user

    @staticmethod
    def _getOrderVarietyFromOrder(order: Order):
        variety = order.orderVariety
        if re.match(r"NORMAL|AMO|ROBO|STOPLOSS", variety, re.IGNORECASE):
            return variety.upper()
        else:
            logger.error(f"Invalid order variety: {variety}")
            return "NORMAL"

    def getMarketData(self, orders):
        token_list = []
        for order in orders:
            token = self._getSymbolToken(order)
            token_list.append(token)
        params = {
            "mode": "LTP",
            "exchangeTokens": {
                order.exchange: token_list
            }
        }
        response = self._postRequest("api.market.data", params)
        return response

    def getMarketDataNew(self, symbol):
        token, exchange = self._getTokenExchnageSymbol(symbol)
        params = {
            "mode": "LTP",
            "exchangeTokens": {
                exchange: [token]
            }
        }
        response = self._postRequest("api.market.data", params)
        if response is not None and response.get('status', False):
            fetched_data = response['data'].get('fetched', [])
            if fetched_data:
                return fetched_data[0].get('ltp')
            else:
                return 'No data fetched'
        elif response is not None:
            return response.get('errorcode', 'Unknown error')
        else:
            return None

    def _getTokenExchnageSymbol(self, symbol):
        """Get symbol token for angel one"""
        result = get_token_and_exchange_from_symbol(symbol)
        if result == (None, None):
            return None, None
        token, segment = result
        return str(token), segment
