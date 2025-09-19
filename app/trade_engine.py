import threading
from .config import get_config
from .binance_client import BinanceClient

cfg = get_config()

class TradeEngine:
    def __init__(self):
        self.client = BinanceClient()
        self.symbol = cfg["SYMBOL"]
        self.risk_notional = cfg["RISK_NOTIONAL"]
        self.leverage = cfg["LEVERAGE"]
        self.dry = cfg["DRY_RUN"]
        self._leverage_set = False
        self._lock = threading.Lock()

    def _ensure_leverage(self):
        if self._leverage_set or cfg["DRY_RUN"]:
            return
        try:
            self.client.set_leverage(self.symbol, self.leverage)
            self._leverage_set = True
        except Exception as e:
            print("Failed to set leverage:", e)

    def _qty_from_price(self, price: float):
        qty = self.risk_notional / max(price, 1e-9)
        return max(round(qty, 3), 0.001)

    def on_closed_candle(self, o: float, c: float):
        side = "BUY" if c > o else "SELL"
        with self._lock:
            self._ensure_leverage()
            price = c
            qty = self._qty_from_price(price)
            if self.dry:
                print(f"[DRY] Would place {side} {self.symbol} qty={qty} @~{price}")
                return {"dry": True, "side": side, "symbol": self.symbol, "qty": qty, "price": price}
            try:
                opp_side = "SELL" if side == "BUY" else "BUY"
                try:
                    self.client.place_order_market(self.symbol, opp_side, qty, reduce_only=True)
                except Exception as _:
                    pass
                res = self.client.place_order_market(self.symbol, side, qty, reduce_only=False)
                return res
            except Exception as e:
                return {"error": str(e)}
