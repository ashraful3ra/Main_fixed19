import time, hmac, hashlib, requests
from urllib.parse import urlencode
from .config import get_config

cfg = get_config()

class BinanceClient:
    def __init__(self, api_key=None, api_secret=None, base_url=None):
        self.api_key = api_key or cfg["API_KEY"]
        self.api_secret = (api_secret or cfg["API_SECRET"] or "").encode()
        self.base_url = base_url or cfg["BINANCE_FAPI_URL"]
        self.session = requests.Session()
        if self.api_key:
            self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    def _sign(self, params):
        qs = urlencode(params, doseq=True)
        sig = hmac.new(self.api_secret, qs.encode(), hashlib.sha256).hexdigest()
        return qs + "&signature=" + sig

    def _get(self, path, params=None, signed=False, timeout=10):
        params = params or {}
        if signed:
            params["timestamp"] = int(time.time() * 1000)
            url = f"{self.base_url}{path}?{self._sign(params)}"
            r = self.session.get(url, timeout=timeout)
        else:
            url = f"{self.base_url}{path}"
            r = self.session.get(url, timeout=timeout, params=params)
        r.raise_for_status()
        return r.json()

    def _post(self, path, params=None, signed=False, timeout=10):
        params = params or {}
        if signed:
            params["timestamp"] = int(time.time() * 1000)
            body = self._sign(params)
        else:
            body = urlencode(params)
        url = f"{self.base_url}{path}"
        r = self.session.post(url, timeout=timeout, data=body if signed else params)
        r.raise_for_status()
        return r.json()

    def _put(self, path, params=None, signed=False, timeout=10):
        params = params or {}
        if signed:
            params["timestamp"] = int(time.time() * 1000)
            body = self._sign(params)
        else:
            body = urlencode(params)
        url = f"{self.base_url}{path}"
        r = self.session.put(url, timeout=timeout, data=body if signed else params)
        r.raise_for_status()
        return r.json()

    # Public
    def exchange_info(self, symbol=None):
        p = {"symbol": symbol} if symbol else None
        return self._get("/fapi/v1/exchangeInfo", p)

    # Account
    def futures_balance(self):
        return self._get("/fapi/v2/balance", signed=True)

    def futures_account(self):
        return self._get("/fapi/v2/account", signed=True)

    def set_leverage(self, symbol, leverage):
        return self._post("/fapi/v1/leverage", {"symbol": symbol, "leverage": leverage}, signed=True)

    def place_order_market(self, symbol, side, quantity, reduce_only=False):
        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "quantity": quantity,
            "reduceOnly": "true" if reduce_only else "false",
            "recvWindow": 5000,
        }
        return self._post("/fapi/v1/order", params, signed=True)
