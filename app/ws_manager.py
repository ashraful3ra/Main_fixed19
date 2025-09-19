import json, threading, time
from websocket import WebSocketApp
from .config import get_config
from .binance_client import BinanceClient
from .models import Account

cfg = get_config()

class WSManager:
    def __init__(self, app, socketio, trade_engine=None, enable_kline=False):
        self.app = app
        self.socketio = socketio
        self.trade_engine = trade_engine
        self.enable_kline = enable_kline
        self._kline_thread = None
        self._balance_thread = None
        self._stop = False

    def maybe_start_threads(self):
        if not self._balance_thread:
            self._balance_thread = threading.Thread(target=self._balance_loop, daemon=True)
            self._balance_thread.start()
        if self.enable_kline and not self._kline_thread and self.trade_engine is not None:
            self._kline_thread = threading.Thread(target=self._run_kline_ws, daemon=True)
            self._kline_thread.start()

    def _run_kline_ws(self):
        symbol = cfg["SYMBOL"].lower()
        interval = cfg["INTERVAL"]
        url = f"{cfg['BINANCE_FWS_URL']}?streams={symbol}@kline_{interval}"
        print("Connecting Kline WS:", url)

        def on_message(ws, message):
            try:
                data = json.loads(message)
                k = data.get("data", {}).get("k", {})
                if not k: return
                o = float(k.get("o"))
                c = float(k.get("c"))
                x = bool(k.get("x"))
                payload = {"open": o, "close": c, "isFinal": x, "t": int(k.get("T", 0)), "s": k.get("s")}
                self.socketio.emit("kline", payload)
                if x:
                    res = self.trade_engine.on_closed_candle(o, c)
                    self.socketio.emit("trade_event", res)
            except Exception as e:
                print("on_message error:", e)

        def on_error(ws, err):
            print("WS error:", err)

        def on_close(ws, code, msg):
            print("WS closed:", code, msg)
            time.sleep(3)
            if not self._stop:
                self._run_kline_ws()

        def on_open(ws):
            print("WS opened")

        ws = WebSocketApp(url, on_message=on_message, on_error=on_error, on_close=on_close, on_open=on_open)
        ws.run_forever(ping_interval=20, ping_timeout=10)

    def _balance_loop(self):
        # Run inside Flask app context for DB access
        with self.app.app_context():
            from .models import Account
            while not self._stop:
                try:
                    acc = Account.query.first()
                    if acc:
                        base = "https://testnet.binancefuture.com" if getattr(acc, "is_testnet", False) else "https://fapi.binance.com"
                        client = BinanceClient(api_key=acc.api_key, api_secret=acc.api_secret, base_url=base)
                        balances = client.futures_balance()
                        usdt = next((b for b in balances if b.get("asset") in ("USDT","BUSD")), None)
                        asset = (usdt or {}).get("asset", "USDT")
                        bal = (usdt or {}).get("availableBalance") or (usdt or {}).get("balance") or (usdt or {}).get("crossWalletBalance")
                        payload = {"asset": asset, "balance": bal}
                    else:
                        payload = {"asset": "USDT", "balance": None}
                    self.socketio.emit("balance", payload)
                except Exception as e:
                    print("Balance fetch error:", e)
                time.sleep(cfg["BALANCE_POLL_SEC"])
