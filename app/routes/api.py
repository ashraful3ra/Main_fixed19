from flask import Blueprint, jsonify, request
from flasgger import swag_from
from ..binance_client import BinanceClient
from ..config import get_config
from ..trade_engine import TradeEngine

api_bp = Blueprint("api", __name__)
cfg = get_config()
client = BinanceClient()
engine = TradeEngine()

@api_bp.get("/balance")
@swag_from({
  "tags": ["Account"],
  "summary": "Get futures balance (USDT)",
  "responses": {"200": {"description": "Array of balance objects"}}
})
def get_balance():
    return jsonify(client.futures_balance())

@api_bp.post("/simulate-candle")
@swag_from({
  "tags": ["Trading"],
  "summary": "Simulate a closed candle (o,c) to trigger LONG/SHORT",
  "requestBody": {"required": True, "content": {"application/json": {"schema": {"type":"object","properties":{"open":{"type":"number"},"close":{"type":"number"}},"required":["open","close"]}}}},
  "responses": {"200": {"description": "Trade result or dry-run info"}}
})
def simulate():
    data = request.get_json(force=True)
    o, c = float(data["open"]), float(data["close"])
    res = engine.on_closed_candle(o, c)
    return jsonify(res)

@api_bp.get("/status")
@swag_from({
  "tags": ["System"],
  "summary": "Service status/config",
})
def status():
    return jsonify({
        "symbol": cfg["SYMBOL"],
        "interval": cfg["INTERVAL"],
        "dry_run": cfg["DRY_RUN"],
        "risk_notional": cfg["RISK_NOTIONAL"],
        "leverage": cfg["LEVERAGE"]
    })
