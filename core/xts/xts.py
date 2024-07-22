import os, re, time, requests, logging, logzero, json
from enum import Enum
from urllib.parse import urljoin
from logzero import logger
from core.body.Order import Order
from core.body.Response import OrderBookResponse, ErrorResponse, TradeBookResponse, HoldingResponse, PositionResponse, \
    OrderBookStructure, OrderResponse, TradeBookStructure, HoldingResponseStructure, PositionResponseStructure, \
    OrderStatusResponse
from core.common.decorators import handle_parse_error
from core.xts.xts_scrip_master import get_scrip_id_from_isin, get_scrip_id_from_symbol, get_scrip_id_from_concisename, \
    get_scrip_id_from_fullname, get_symbol_from_id, get_fullname_from_id

log = logging.getLogger(__name__)


class ExchangeSegmentEnum(Enum):
    """
    NSECM, NSEFO, NSECD, BSECM, BSEFO, BSECD, NCDEX, MCXFO
    """
    NSECM = "NSECM"
    NSEFO = "NSEFO"
    NSECD = "NSECD"
    BSECM = "BSECM"
    BSEFO = "BSEFO"
    BSECD = "BSECD"
    NCDEX = "NCDEX"
    MCXFO = "MCXFO"


class ProductTypeEnum(Enum):
    """
    "CNC", "MIS", "NRML", "CO"
    """
    CNC = "CNC"
    MIS = "MIS"
    NRML = "NRML"
    CO = "CO"


class OrderTypeEnum(Enum):
    """
    "LIMIT", "MARKET", "STOPLIMIT", "STOPMARKET"
    """
    LIMIT = "LIMIT"
    MARKET = "MARKET"
    SL = "STOPLIMIT"
    SL_M = "STOPMARKET"


class TransactionTypeEnum(Enum):
    """
    "BUY", "SELL"
    """
    BUY = "BUY"
    SELL = "SELL"


class DurationEnum(Enum):
    """
    "DAY", "IOC"
    """
    DAY = "DAY"
    IOC = "IOC"


CONSTANT_APPLICATION_JSON: str = "application/json"


class XTS:
    _default_timeout = 7  # seconds

    _routes = {
        "api.user.interactive.login": "/interactive/user/session",
        "api.user.market.login": "/apimarketdata/auth/login",
        "api.user.profile": "/interactive/user/profile",
        "api.user.fund": "/interactive/user/balance",

        "api.order.book": "/interactive/orders",
        "api.order.history": "/interactive/orders",
        "api.order.place": "/interactive/orders",

        "api.trade.book": "/interactive/orders/trades",

        "api.holdings": "/interactive/portfolio/holdings",
        "api.positions": "/interactive/portfolio/positions",

        "api.dealer.order.book": "/interactive/orders/dealerorderbook",
        "api.dealer.trade.book": "/interactive/orders/dealertradebook",

        "market.instruments.master": "/apimarketdata/instruments/master",
        "market.search.instrumentsbystring": "/apimarketdata/search/instruments",
        "market.instruments.instrument.equitysymbol": "/apimarketdata/instruments/instrument/symbol",
    }

    _scrip_filename_cm = "xts_scrip_cm.csv"
    _scrip_filename_fo = "xts_scrip_fo.csv"

    def __init__(self, api_key: str, secret_key: str, access_token: str = None, userid: str = None,
                 root_url: str = "http://ctrade.jainam.in:3001", source: str = "WebAPI", debug: bool = False):
        self.api_key = api_key
        self.secret_key = secret_key
        self.source = source
        self.access_token = access_token
        self.user_id = userid

        self.debug = debug
        self.timeout = self._default_timeout

        self.root = root_url
        self.isInvestorClient = False

        # requests.packages.urllib3.disable_warnings()

        # Create a log folder based on the current date
        log_folder = time.strftime("%Y-%m-%d", time.localtime())
        log_folder_path = os.path.join("xts_logs", log_folder)  # Construct the full path to the log folder
        os.makedirs(log_folder_path, exist_ok=True)  # Create the log folder if it doesn't exist
        log_path = os.path.join(log_folder_path, "app.log")  # Construct the full path to the log file
        logzero.logfile(log_path, loglevel=logging.ERROR)  # Output logs to a date-wise log file

    def _request(self, route: str, method: str, parameters: dict = None):
        """
        Make an HTTP request

        :param route: Route to be used for the request. Route should be a member of self._routes
        :param method: HTTP method to be used for the request - GET, POST, PUT, DELETE
        :param parameters: (optional) Parameters to be sent with the request

        :return: Response body
        """
        params = parameters.copy() if parameters else {}

        uri = self._routes[route].format(**params)
        url = urljoin(self.root, uri)

        headers = {}

        if self.access_token:
            # set authorization header
            headers.update(
                {
                    'Content-Type': CONSTANT_APPLICATION_JSON,
                    'Authorization': self.access_token
                }
            )

        if self.debug:
            log.debug("Request: {method} {url} {params} {headers}".format(method=method, url=url, params=params,
                                                                          headers=headers))

        try:
            r = requests.request(method,
                                 url,
                                 data=json.dumps(params) if method in ["POST", "PUT"] else None,
                                 params=params if method in ["GET", "DELETE"] else None,
                                 headers=headers,
                                 timeout=self.timeout)
        except Exception as e:
            logger.error(
                f"Error occurred while making a {method} request to {url}. Headers: {headers}, Request: {params}, "
                f"Response: {e}")
            raise e

        if self.debug:
            log.debug("Response: {code} {content}".format(code=r.status_code, content=r.content))

        try:
            data = json.loads(r.content.decode("utf8"))
        except ValueError:
            raise ("Couldn't parse the JSON response received from the server: {content}".format(content=r.content))

        return data

    def _deleteRequest(self, route, params=None):
        """
        Alias for sending a DELETE request.

        :param route: Route to be used for the request. Route should be a member of self._routes
        :param params: (optional) Parameters to be sent with the request

        :return: Response body
        """
        return self._request(route, "DELETE", params)

    def _putRequest(self, route, params=None):
        """
        Alias for sending a PUT request.

        :param route: Route to be used for the request. Route should be a member of self._routes
        :param params: (optional) Parameters to be sent with the request

        :return: Response body
        """
        return self._request(route, "PUT", params)

    def _postRequest(self, route, params=None):
        """
        Alias for sending a POST request.

        :param route: Route to be used for the request. Route should be a member of self._routes
        :param params: (optional) Parameters to be sent with the request

        :return: Response body
        """
        return self._request(route, "POST", params)

    def _getRequest(self, route, params=None):
        """
        Alias for sending a GET request.

        :param route: Route to be used for the request. Route should be a member of self._routes
        :param params: (optional) Parameters to be sent with the request

        :return: Response body
        """
        return self._request(route, "GET", params)

    @staticmethod
    def _getExchangeSegmentFromOrder(order: Order) -> ExchangeSegmentEnum | None:
        """
        Note: Does not include commmodity

        :return: NSECM, NSEFO, NSECD, BSECM, BSEFO, BSECD, NCDEX, MCXFO or None
        """
        exchange = order.exchange
        segment = order.segment
        if re.match(r'^(NSE)$', exchange, re.IGNORECASE):
            if re.match(r'^(EQUITY|CASH)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.NSECM.value
            elif re.match(r'^(FUT|FUTURE|OPTION|FO|FNO)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.NSEFO.value
            elif re.match(r'^(CD|CURRENCY)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.NSECD.value
            else:
                return ExchangeSegmentEnum.NSECM.value
        elif re.match(r'^(BSE)$', exchange, re.IGNORECASE):
            if re.match(r'^(EQUITY|CASH)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.BSECM.value
            elif re.match(r'^(FUT|FUTURE|OPTION|FO|FNO)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.BSEFO.value
            elif re.match(r'^(CD|CURRENCY)$', segment, re.IGNORECASE):
                return ExchangeSegmentEnum.BSECD.value
            else:
                return ExchangeSegmentEnum.BSECM.value
        elif re.match(r'^(MCX|MCXFO)$', exchange, re.IGNORECASE):
            return ExchangeSegmentEnum.MCXFO.value
        elif re.match(r'^(NCDEX)$', exchange, re.IGNORECASE):
            return ExchangeSegmentEnum.NCDEX.value
        else:
            return None

    @staticmethod
    def _getScripCodeFromOrder(order: Order) -> int:
        """
        Get the instrument ID for equity or futures and options from either name or isin.
        For equity instrument id can be fetched using either isin or symbol and exchange. (handle internally)
        For futures and options instrument id can be fetched using either full name or concise name and exchange.
        (handle internally)

        :return: Instrument ID for successful fetch or 0 for unsuccessful fetch
        """
        segment = order.segment
        if re.match('^(EQUITY|CASH)$', segment, re.IGNORECASE):
            if order.isin is not None:
                return int(get_scrip_id_from_isin(order.isin, order.exchange))
            else:
                return int(get_scrip_id_from_symbol(order.tradingSymbol, order.exchange))
        elif re.match('^(FUT|FUTURE|OPTION|FO|FNO)$', segment, re.IGNORECASE):
            if " " in order.tradingSymbol:
                return int(get_scrip_id_from_fullname(order.tradingSymbol, order.exchange))
            else:
                return int(get_scrip_id_from_concisename(order.tradingSymbol, order.exchange))
        return 0

    @staticmethod
    def _getProductTypeFromOrder(order: Order) -> ProductTypeEnum | None:
        """
        Get the product type from the order object
        "DELIVERY" or "CNC", will output "CNC".
        "INTRADAY" or "MIS", will output "MIS".
        "NRML" or "CARRYFORWARD", will output "NRML".
        "BO", "CO", or "ROBO", will output "CO".
        Any other input that does not match any of the above patterns will result in an empty string "" as the output.

        :return : "CNC", "MIS", "NRML", "CO" or None
        """
        productType = order.productType
        if re.match(r'^(DELIVERY|CNC)$', productType, re.IGNORECASE):
            return ProductTypeEnum.CNC.value
        elif re.match(r'^(INTRADAY|MIS)$', productType, re.IGNORECASE):
            return ProductTypeEnum.MIS.value
        elif re.match(r'^(NRML|CARRYFORWARD)$', productType, re.IGNORECASE):
            return ProductTypeEnum.NRML.value
        elif re.match(r'^(BO|CO|ROBO)$', productType, re.IGNORECASE):
            return ProductTypeEnum.CO.value
        else:
            logger.error(f"Invalid product type: {productType}")
            return None

    @staticmethod
    def _getOrderTypeFromOrder(order: Order) -> OrderTypeEnum | None:
        """
        :return: "LIMIT", "MARKET", "STOPLIMIT", "STOPMARKET" or None
        """
        ordType = order.orderType
        if re.match(r'^(LIMIT|L|LIM)$', ordType, re.IGNORECASE):
            return OrderTypeEnum.LIMIT.value
        elif re.match(r'^(MARKET|M|MKT|MRKT)$', ordType, re.IGNORECASE):
            return OrderTypeEnum.MARKET.value
        elif re.match(r'^(SL|STOPLOSS|STOPLOSS_LIMIT|STOPLOSS_L|STOPLIMIT)$', ordType, re.IGNORECASE):
            return OrderTypeEnum.SL.value
        elif re.match(r'^(SL-M|SL_MARKET|STOPLOSS_MARKET|SL_MKT|SL_M|STOPMARKET)$', ordType, re.IGNORECASE):
            return OrderTypeEnum.SL_M.value
        else:
            logger.error(f"Invalid order type: {ordType}")
            return None

    @staticmethod
    def _getTransactionTypeFromOrder(order: Order) -> TransactionTypeEnum | None:
        tranType = order.transactionType
        if re.match(r'^(BUY|B)$', tranType, re.IGNORECASE):
            return TransactionTypeEnum.BUY.value
        elif re.match(r'^(SELL|S)$', tranType, re.IGNORECASE):
            return TransactionTypeEnum.SELL.value
        else:
            logger.error(f"Invalid transaction type: {tranType}")
            return None

    @staticmethod
    def _getValidityFromOrder(order: Order) -> DurationEnum | None:
        duration = order.duration
        if re.match(r'^(DAY)$', duration, re.IGNORECASE):
            return DurationEnum.DAY.value
        elif re.match(r'^(IOC)$', duration, re.IGNORECASE):
            return DurationEnum.IOC.value
        else:
            logger.error(f"Invalid duration: {duration}")
            return None

    @staticmethod
    def _getVarietyForOrderbook(orderDetails):
        if re.match(r'^(SL|SL-M|STOPLIMIT|STOPMARKET)$', orderDetails["OrderType"], re.IGNORECASE):
            return "STOPLOSS"
        # elif orderDetails["product"] == "CO":
        #     return "ROBO"
        # TODO: Find order varieties by trial
        else:
            return "NORMAL"

    @staticmethod
    def _getOrderTypeForOrderbook(orderDetails):
        orderType = orderDetails["OrderType"]
        if re.match(r'^(LIMIT|L|LIM)$', orderType, re.IGNORECASE):
            return "LIMIT"
        elif re.match(r'^(MARKET|M|MKT|MRKT)$', orderType, re.IGNORECASE):
            return "MARKET"
        elif re.match(r'^(SL|STOPLOSS|STOPLOSS_LIMIT|STOPLOSS_L|STOPLIMIT)$', orderType, re.IGNORECASE):
            return "STOPLOSS_LIMIT"
        elif re.match(r'^(SL-M|SL_MARKET|STOPLOSS_MARKET|SL_MKT|SL_M|STOPMARKET)$', orderType, re.IGNORECASE):
            return "STOPLOSS_MARKET"
        else:
            return ""

    @staticmethod
    def _getProductTypeForOrderbook(orderDetails):
        pdtType = orderDetails["ProductType"]
        if re.match(r'^(MIS|I)$', pdtType, re.IGNORECASE):
            return "INTRADAY"
        elif re.match(r'^(CNC)$', pdtType, re.IGNORECASE):
            return "DELIVERY"
        elif re.match(r'^(CO)$', pdtType, re.IGNORECASE):
            return "CO"
        elif re.match(r'^(NRML|CARRYFORWARD)$', pdtType, re.IGNORECASE):
            return "NRML"
        else:
            return ""

    @staticmethod
    def _getExchangeSegmentForOrderbook(orderDetails):
        exchangeSegment = orderDetails["ExchangeSegment"]
        if re.match(r'^(NSECM|NSEFO|NSECD)$', exchangeSegment, re.IGNORECASE):
            return "NSE"
        elif re.match(r'^(BSECM|BSEFO|BSECD)$', exchangeSegment, re.IGNORECASE):
            return "BSE"
        elif re.match(r'^(NCDEX)$', exchangeSegment, re.IGNORECASE):
            return "NCDEX"
        elif re.match(r'^(MCXFO)$', exchangeSegment, re.IGNORECASE):
            return "MCX"
        else:
            return ""

    @handle_parse_error
    def _parseOrderBookResponse(self, response) -> OrderBookResponse:
        orderBook = []
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")

        if response['result'] is not None:
            for orderDetails in response["result"]:
                variety = self._getVarietyForOrderbook(orderDetails)
                orderType = self._getOrderTypeForOrderbook(orderDetails)
                productType = self._getProductTypeForOrderbook(orderDetails)
                duration = orderDetails["TimeInForce"]
                price = orderDetails["OrderPrice"]
                quantity = orderDetails["OrderQuantity"]
                disclosedQuantity = orderDetails["OrderDisclosedQuantity"]
                symbol = orderDetails["TradingSymbol"]
                transactionType = orderDetails["OrderSide"]
                exchange = self._getExchangeSegmentForOrderbook(orderDetails)
                averagePrice = orderDetails["OrderAverageTradedPrice"]
                filledShares = orderDetails["CumulativeQuantity"]
                unfilledShares = orderDetails["LeavesQuantity"]
                orderId = orderDetails["AppOrderID"]
                orderStatus = orderDetails["OrderStatus"]
                orderStatusMessage = orderDetails["CancelRejectReason"]
                orderUpdateTime = orderDetails["LastUpdateDateTime"]
                lotsize = ""
                optionType = ""
                instrumentType = ""
                uniqueOrderId = orderDetails["OrderUniqueIdentifier"]

                orderBookStructure = OrderBookStructure(variety, orderType, productType, duration, price,
                                                        quantity, disclosedQuantity, symbol, transactionType,
                                                        exchange, averagePrice, filledShares, unfilledShares,
                                                        orderId, orderStatus, orderStatusMessage, orderUpdateTime,
                                                        lotsize, optionType, instrumentType, uniqueOrderId)
                orderBook.append(orderBookStructure)

        orderBookResponse = OrderBookResponse(
            status,
            message,
            orderBook
        )
        return orderBookResponse

    @handle_parse_error
    def _parseErrorResponse(self, response):
        response = ErrorResponse(
            data=response.get("type", ""),
            status=1,
            message=response.get("description", ""),
            errorCode=response.get("errorCode", "")
        )
        return response

    @handle_parse_error
    def _parseOrderResponse(self, response) -> OrderResponse:
        orderId = response.get("result", "").get("AppOrderID", "")
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")
        uniqueId = response.get("OrderUniqueIdentifier", orderId)

        orderResponse = OrderResponse(orderId, "", status, message, uniqueId)
        return orderResponse

    @handle_parse_error
    def _parseTradeBookResponse(self, response):
        tradeBook = []
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")

        if response.get('result') is not None:
            for tradeDetails in response.get("result"):
                exchange = self._getExchangeSegmentForOrderbook(tradeDetails)
                productType = self._getProductTypeForOrderbook(tradeDetails)
                symbol = tradeDetails.get("TradingSymbol")
                multiplier = ""
                transactionType = tradeDetails.get("OrderSide")
                price = tradeDetails.get("OrderAverageTradedPrice"),
                filledShares = tradeDetails.get("CumulativeQuantity"),
                orderId = tradeDetails.get("AppOrderID"),
                quantity = tradeDetails.get("OrderQuantity"),
                unfilledShares = tradeDetails.get("LeavesQuantity")

                tradeBookStructure = TradeBookStructure(
                    exchange, productType, symbol, multiplier, transactionType, price,
                    filledShares, orderId, quantity, unfilledShares
                )
                tradeBook.append(tradeBookStructure)

        tradeBookResponse = TradeBookResponse(
            status,
            message,
            tradeBook
        )

        return tradeBookResponse

    @staticmethod
    def _getSymbolForHolding(holdingDetails):
        # TODO: To test
        sym = ""
        if holdingDetails.get("ExchangeNSEInstrumentId") is not None:
            if (sym := get_symbol_from_id(holdingDetails.get("ExchangeNSEInstrumentId"))) is None:
                sym = get_fullname_from_id(holdingDetails.get("ExchangeNSEInstrumentId"))
        elif holdingDetails.get("ExchangeBSEInstrumentId") is not None:
            if (sym := get_symbol_from_id(holdingDetails.get("ExchangeBSEInstrumentId"))) is None:
                sym = get_fullname_from_id(holdingDetails.get("ExchangeBSEInstrumentId"))
        return sym

    @handle_parse_error
    def _parseHoldingResponse(self, response) -> HoldingResponse:
        # TODO: test
        holding = []
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")

        if response.get('result').get("RMSHoldingList").get("Holdings") is not None:
            for holdingDetails in response.get("result").get("RMSHoldingList").get("Holdings"):
                exchange = ""
                symbol = self._getSymbolForHolding(holdingDetails)
                quantity = holdingDetails.get("HoldingQuantity")
                ltp = ""
                pnl = ""
                avgPrice = holdingDetails.get("BuyAvgPrice")

                holdingStructure = HoldingResponseStructure(
                    symbol, exchange, quantity, ltp, pnl, avgPrice
                )
                holding.append(holdingStructure)

        holdingResponse = HoldingResponse(
            status,
            message,
            holding
        )

        return holdingResponse

    @handle_parse_error
    def _parsePositionResponse(self, response) -> PositionResponse:
        position = []
        # TODO: test
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")

        if response.get("result") is not None:
            for positionDetails in response.get("result"):
                exchange = self._getExchangeSegmentForOrderbook(positionDetails)
                symbol = positionDetails.get("TradingSymbol")
                name = positionDetails.get("TradingSymbol")
                multiplier = positionDetails.get("Multiplier")
                buyQuantity = positionDetails.get("OpenBuyQuantity")
                sellQuantity = positionDetails.get("OpenSellQuantity")
                buyAmount = positionDetails.get("BuyAmount")
                sellAmount = positionDetails.get("SellAmount")
                buyAvgPrice = positionDetails.get("BuyAveragePrice")
                sellAvgPrice = positionDetails.get("SellAveragePrice")
                netQuantity = positionDetails.get("Quantity")

                positionResponseStructure = PositionResponseStructure(
                    exchange, symbol, name, multiplier, buyQuantity, sellQuantity, buyAmount,
                    sellAmount, buyAvgPrice, sellAvgPrice, netQuantity
                )
                position.append(positionResponseStructure)

        positionResponse = PositionResponse(
            status,
            message,
            position
        )

        return positionResponse

    @handle_parse_error
    def _parseFundResponse(self, response):
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")
        data = {}

        limitObject = response.get("result").get("BalanceList")[0].get("limitObject")
        rmsSubLimits = limitObject.get("RMSSubLimits")
        marginAvailable = limitObject.get("marginAvailable")
        marginUtilised = limitObject.get("marginUtilized")

        if limitObject is not None:
            data = {
                "availablecash": str(rmsSubLimits.get("cashAvailable", "0.0000")),
                "availableintradaypayin": str(marginAvailable.get("PayInAmount", "0.0000")),
                "availablelimitmargin": str(rmsSubLimits.get("netMarginAvailable", "0.0000")),
                "collateral": str(rmsSubLimits.get("collateral", "0.0000")),
                "m2mrealized": str(rmsSubLimits.get("RealizedMTM", "0.0000")),
                "m2munrealized": str(rmsSubLimits.get("UnrealizedMTM", "0.0000")),
                "net": str(rmsSubLimits.get("netMarginAvailable", "0.0000")),
                "utiliseddebits": "0.0000",
                "utilisedexposure": str(marginUtilised.get("ExposureMarginPresent", "0.0000")),
                "utilisedholdingsales": None,
                "utilisedoptionpremium": None,
                "utilisedpayout": None,
                "utilisedspan": None,
                "utilisedturnover": None
            }

        resp = {
            "data": data,
            "errorcode": "",
            "message": message,
            "status": status
        }

        return resp

    @handle_parse_error
    def _parseOrderStatusResponse(self, response) -> OrderStatusResponse | ErrorResponse:
        status = 0 if response.get("type") == "success" else 1
        message = response.get("description", "")

        if response.get('result') is not None:
            responseBody = response.get("result")[0]

            price = responseBody.get("OrderPrice", "")
            quantity = responseBody.get("OrderQuantity", "")
            symbol = responseBody.get("TradingSymbol", "")
            exchange = self._getExchangeSegmentForOrderbook(responseBody)
            filledShares = responseBody.get("CumulativeQuantity", "")
            unfilledShares = responseBody.get("LeavesQuantity", "")
            orderId = responseBody.get("AppOrderID", "")
            orderStatus = responseBody.get("OrderStatus", "")
            orderStatusMessage = responseBody.get("CancelRejectReason", "")
            orderUpdateTime = responseBody.get("LastUpdateDateTime", "")
            uniqueOrderId = responseBody.get("OrderUniqueIdentifier", "")
            orderType = self._getOrderTypeForOrderbook(responseBody)
            productType = self._getProductTypeForOrderbook(responseBody)
            duration = responseBody.get("TimeInForce", "")
            disclosedQuantity = responseBody.get("OrderDisclosedQuantity", "")
            transactionType = responseBody.get("OrderSide", "")
            averagePrice = responseBody.get("OrderAverageTradedPrice", "")
            lotsize = ""
            optionType = ""
            instrumentType = ""
            variety = self._getVarietyForOrderbook(responseBody)

            orderStatusResponse = OrderStatusResponse(status, message, price, quantity, symbol, exchange, filledShares,
                                                  unfilledShares, orderId, orderStatus, orderStatusMessage,
                                                  orderUpdateTime, uniqueOrderId, orderType, productType, duration,
                                                  disclosedQuantity, transactionType, averagePrice, lotsize, optionType,
                                                  instrumentType, variety)
            return orderStatusResponse
        else:
            return ErrorResponse(
                data=response.get("type", ""),
                status=status,
                message=message,
                errorCode=response.get("code", "")
            )

    def login(self, market: bool = False):
        data = {
            "appKey": self.api_key,
            "secretKey": self.secret_key,
            "source": self.source
        }
        url_interactive = urljoin(self.root, self._routes["api.user.interactive.login"])
        url_market = urljoin(self.root, self._routes["api.user.market.login"])
        url = url_market if market else url_interactive

        response = requests.post(url, headers={}, data=data)
        response = json.loads(response.content)

        try:
            if "token" in response['result']:
                self.access_token = response.get("result").get("token")
                self.user_id = response.get("result").get("userID")
                self.isInvestorClient = response.get("result").get("isInvestorClient")
        except:
            logger.error(f"Login failed: {response}")
            return response

        return response

    def getCustomerDetails(self, userID: str = None):
        params = {}
        if not self.isInvestorClient:
            params['clientID'] = self.user_id if userID is None else userID

        response = self._getRequest('api.user.profile', params)
        return response

    def getFunds(self, userID: str = None):
        params = {}
        if not self.isInvestorClient:
            params['clientID'] = self.user_id if userID is None else userID
        response = self._getRequest('api.user.fund', params)

        if response["type"] == "success":
            response = self._parseFundResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def getOrderBook(self, userID: str = None) -> OrderBookResponse | ErrorResponse:
        params = {}
        if not self.isInvestorClient:
            params['clientID'] = self.user_id if userID is None else userID
        response = self._getRequest("api.order.book", params)

        if response["type"] == "success":
            response = self._parseOrderBookResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def getOrderStatus(self, orderID: str = None) -> OrderStatusResponse | ErrorResponse:
        params = {}
        if not self.isInvestorClient:
            params['appOrderID'] = orderID
        response = self._getRequest("api.order.history", params)

        if response["type"] == "success":
            response = self._parseOrderStatusResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def getTradeBook(self, userID: str = None) -> TradeBookResponse | ErrorResponse:
        params = {}
        if not self.isInvestorClient:
            params['clientID'] = self.user_id if userID is None else userID
        response = self._getRequest("api.dealer.trade.book", params)

        if response["type"] == "success":
            response = self._parseTradeBookResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def getHolding(self, userID: str = None) -> HoldingResponse | ErrorResponse:
        params = {}
        if not self.isInvestorClient:
            params['clientID'] = self.user_id if userID is None else userID
        response = self._getRequest("api.holdings", params)

        if response["type"] == "success":
            response = self._parseHoldingResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response
        # return response

    def getPosition(self, dayOrNet: str = "DayWise") -> PositionResponse | ErrorResponse:
        """
        :param dayOrNet: "DayWise" or "NetWise" or None | Default: "DayWise"
        """
        params = {
            "dayOrNet": dayOrNet
        }
        response = self._getRequest("api.positions", params)

        if response["type"] == "success":
            response = self._parsePositionResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def _getMasterScrip(self, filename, exchangeSegmentList):
        params = {
            "exchangeSegmentList": exchangeSegmentList
        }
        response = self._postRequest('market.instruments.master', params)
        if response is not None:
            # Open a file in write mode
            with open(os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    filename), "w") as file:
                # Write the response content to the file
                try:
                    file.write(response.get("result"))
                    print("Master Scrip file created for exchange segments: ", exchangeSegmentList)
                except:
                    logger.error(f"Failed to write to file: {filename}")
        else:
            logger.error("Failed to retrieve master scrip data for exchange segments: ", exchangeSegmentList)

    def getMasterCM(self):
        """
        Download the master instrument list for NSE and BSE Cash instruments. (NSECM,BSECM)
        """
        try:
            self._getMasterScrip(self._scrip_filename_cm, ['NSECM', 'BSECM'])
        except:
            logger.error("Failed to retrieve master scrip data for exchange segments: NSECM, BSECM")

        return

    def getMasterFO(self):
        """
        Download the master instrument list for NSE and BSE Futures and Options instruments. (NSEFO,BSEFO)
        """
        try:
            self._getMasterScrip(self._scrip_filename_fo, ['NSEFO', 'BSEFO'])
        except:
            logger.error("Failed to retrieve master scrip data for exchange segments: NSEFO, BSEFO")

        return

    def getMaster(self):
        """
        Download the master instrument list for cash and future and options. (NSECM, NSEFO, BSECM, BSEFO)
        """
        self.getMasterFO()
        self.getMasterCM()
        return

    def searchByScriptName(self, searchString: str):
        params = {
            'searchString': searchString
        }
        response = self._getRequest('market.search.instrumentsbystring', params)
        return response

    def get_equity_symbol(self, exchangeSegment, series: str, symbol: str):
        params = {
            'exchangeSegment': exchangeSegment,
            'series': series,
            'symbol': symbol
        }
        response = self._getRequest('market.instruments.instrument.equitysymbol', params)
        return response

    def placeOrder(self, order: Order, clientID: str = None):
        params = {
            "exchangeSegment": self._getExchangeSegmentFromOrder(order),
            "exchangeInstrumentID": self._getScripCodeFromOrder(order),
            "productType": self._getProductTypeFromOrder(order),
            "orderType": (ordType := self._getOrderTypeFromOrder(order)),
            "orderSide": self._getTransactionTypeFromOrder(order),
            "timeInForce": self._getValidityFromOrder(order),
            "disclosedQuantity": int(order.discQuantity),
            "orderQuantity": int(order.quantity),
            "limitPrice": float(order.price) if ordType != OrderTypeEnum.MARKET.value else 0.0,
            "stopPrice": float(order.stopLossPrice),
            "orderUniqueIdentifier": str(order.uniqueOrderId)
        }
        if not self.isInvestorClient:
            params['clientID'] = clientID if clientID is not None else self.user_id
        response = self._postRequest("api.order.place", params)

        if response.get("type") == "success":
            response = self._parseOrderResponse(response)
            response.symbol = order.tradingSymbol
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def modifyOrder(self, order: Order, orderID: str, clientID: str = None):
        params = {
            'appOrderID': str(orderID),
            'modifiedProductType': self._getProductTypeFromOrder(order),
            'modifiedOrderType': (ordType := self._getOrderTypeFromOrder(order)),
            'modifiedOrderQuantity': int(order.quantity),
            'modifiedDisclosedQuantity': int(order.discQuantity),
            'modifiedLimitPrice': float(order.price) if ordType != OrderTypeEnum.MARKET else 0.0,
            'modifiedStopPrice': float(order.stopLossPrice),
            'modifiedTimeInForce': self._getValidityFromOrder(order),
            'orderUniqueIdentifier': str(order.uniqueOrderId)
        }
        if not self.isInvestorClient:
            params['clientID'] = clientID if clientID is not None else self.user_id
        response = self._putRequest("api.order.place", params)

        if response.get("type") == "success":
            response = self._parseOrderResponse(response)
            response.symbol = order.tradingSymbol
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response

    def cancelOrder(self, orderID: int, orderUniqueIdentifier: str, clientID: str = None):
        params = {
            'appOrderID': int(orderID),
            'orderUniqueIdentifier': orderUniqueIdentifier
        }
        if not self.isInvestorClient:
            params['clientID'] = clientID if clientID is not None else self.user_id
        response = self._deleteRequest("api.order.place", params)

        if response.get("type") == "success":
            response = self._parseOrderResponse(response)
            return response
        else:
            logger.error(f"API request failed: {response}")
            response = self._parseErrorResponse(response)
            return response
