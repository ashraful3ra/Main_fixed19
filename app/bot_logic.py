
import threading
import time
from datetime import datetime
from typing import Dict, Any, Optional

from . import db, create_app, socketio
from .models import Bot, Account, Trade
from binance.client import Client
from binance.exceptions import BinanceAPIException

# Runtime registry for running bots
# 
def _start_futures_kline(twm, symbol, interval, callback):
    # Try multiple method names across python-binance versions
    try:
        return _start_futures_kline(twm, symbol, tf, on_kline)
    except Exception:
        try:
            return twm.start_kline_futures_socket(callback=callback, symbol=symbol, interval=interval)
        except Exception:
            try:
                # fallback to spot method; kline payload shape is compatible for o/c
                return twm.start_kline_socket(callback, symbol, interval=interval)
            except Exception as e:
                print("Unable to start kline websocket:", e)
                raise

running_bots: Dict[int, Dict[str, Any]] = {}

# --- Trade logging helpers ----------------------------------------------------
def log_open_trade(bot_id: int, symbol: str, entry_price: float, side: str, margin: Optional[float]):
    try:
        t = Trade(bot_id=bot_id,
                  symbol=symbol,
                  entry_price=entry_price,
                  side=('long' if side == 'BUY' else 'short'),
                  margin_used=margin)
        db.session.add(t)
        db.session.commit()
        return t.id
    except Exception as e:
        print("open trade log error:", e)
        db.session.rollback()
        return None

def log_close_trade(bot_id: int, symbol: str, exit_price: float, reason: str = 'candle_close'):
    try:
        t = (Trade.query
                    .filter_by(bot_id=bot_id, symbol=symbol, exit_time=None)
                    .order_by(Trade.id.desc())
                    .first())
        if not t:
            return None
        t.exit_price = exit_price
        t.exit_time = datetime.utcnow()
        # approximate ROI / PnL if margin is known
        try:
            side_sign = 1 if t.side == 'long' else -1
            if t.entry_price:
                roi = ((exit_price - t.entry_price) / max(t.entry_price, 1e-9)) * side_sign * 100.0
                t.roi_percent = roi
                if t.margin_used is not None:
                    t.pnl = (roi/100.0) * t.margin_used
        except Exception:
            pass
        t.close_reason = reason
        db.session.commit()
        return t.id
    except Exception as e:
        print("close trade log error:", e)
        db.session.rollback()
        return None

# --- Helpers ------------------------------------------------------------------
def _client_for_account(acc: Account) -> Client:
    return Client(acc.api_key, acc.api_secret, testnet=acc.is_testnet)

def _qty_for(bot: Bot, price: float) -> float:
    # qty from margin * leverage / price (USDT-M)
    lev = float(bot.leverage or 1)
    margin = float(bot.margin_usd or 0)
    if price <= 0 or lev <= 0 or margin <= 0:
        return 0.0
    qty = (margin * lev) / price
    # crude precision
    return max(round(qty, 3), 0.001)

def _interval_to_binance(interval: str) -> str:
    return (interval or '1m').lower()

# --- Core worker --------------------------------------------------------------

def symbol_trader(bot_id: int, symbol: str, stop_event: Optional[threading.Event] = None):
    app = create_app()
    with app.app_context():
        bot = Bot.query.get(bot_id)
        if not bot or not bot.account:
            print(f"[{bot_id}] Bot or Account missing; exiting symbol_trader for {symbol}")
            return
        acc = bot.account
        client = _client_for_account(acc)
        mode_raw = str(bot.trade_mode or '').lower()
        is_follow = False if 'opp' in mode_raw else True
        try:

            from binance.streams import ThreadedWebsocketManager

        except Exception:

            try:

                from binance import ThreadedWebsocketManager

            except Exception:

                ThreadedWebsocketManager = None
        twm = ThreadedWebsocketManager(api_key=acc.api_key, api_secret=acc.api_secret, testnet=acc.is_testnet, )
        twm.start()
        last_open_time = None
        def on_kline(msg):
            nonlocal last_open_time, is_follow
            try:
                if stop_event and stop_event.is_set():
                    return
                k = (msg.get('k') or {})
                if not k.get('x'):  # only closed candles
                    return
                open_time = k.get('t')
                if open_time is None or open_time == last_open_time:
                    return
                last_open_time = open_time
                o = float(k.get('o') or 0)
                c = float(k.get('c') or 0)
                print(f"WS {symbol} closed candle: O:{o} C:{c}")
                # Close existing position
                try:
                    pos = client.futures_position_information(symbol=symbol)
                    if pos and float(pos[0].get('positionAmt') or 0) != 0.0:
                        amt = abs(float(pos[0]['positionAmt']))
                        side_to_close = Client.SIDE_SELL if float(pos[0]['positionAmt']) > 0 else Client.SIDE_BUY
                        client.futures_create_order(symbol=symbol, side=side_to_close,
                                                    type=Client.ORDER_TYPE_MARKET, quantity=round(amt, 3), reduceOnly=True)
                        try:
                            mark = float(client.futures_mark_price(symbol=symbol)['markPrice'])
                        except Exception:
                            mark = c
                        reason = 'manual_close' if (running_bots.get(bot_id) or {}).get('push') else 'candle_close'
                        log_close_trade(bot.id, symbol, mark, reason=reason)
                        try:
                            socketio.emit('trade_update', {'bot_id': bot.id})
                        except Exception:
                            pass
                except Exception as e:
                    print('close existing pos error:', e)
                # Decide side by rule
                if is_follow:
                    side = Client.SIDE_BUY if c > o else (Client.SIDE_SELL if c < o else None)
                else:
                    side = Client.SIDE_SELL if c > o else (Client.SIDE_BUY if c < o else None)
                if (running_bots.get(bot_id) or {}).get('push'):
                    return
                if side:
                    qty = _qty_for(bot, c)
                    if qty > 0:
                        try:
                            client.futures_create_order(symbol=symbol, side=side, type=Client.ORDER_TYPE_MARKET, quantity=qty)
                            log_open_trade(bot.id, symbol, c, 'BUY' if side == Client.SIDE_BUY else 'SELL', bot.margin_usd)
                            try:
                                socketio.emit('trade_update', {'bot_id': bot.id})
                            except Exception:
                                pass
                        except Exception as e:
                            print('order error:', e)
            except Exception as err:
                print('kline handler error:', err)
        tf = _interval_to_binance(bot.timeframe)
        _start_futures_kline(twm, symbol, tf, on_kline)
        try:
            while True:
                if stop_event and stop_event.is_set():
                    break
                time.sleep(0.5)
        finally:
            try:
                twm.stop()
            except Exception:
                pass
            print(f"Bot '{bot.name}' ({symbol}): Stopped.")
