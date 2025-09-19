import os
from dotenv import load_dotenv
load_dotenv()

def get_config():
    return {
        "BINANCE_FAPI_URL": os.getenv("BINANCE_FAPI_URL", "https://fapi.binance.com"),
        "BINANCE_FWS_URL": os.getenv("BINANCE_FWS_URL", "wss://fstream.binance.com/stream"),
        "SYMBOL": os.getenv("SYMBOL", "BTCUSDT"),
        "INTERVAL": os.getenv("INTERVAL", "1m"),
        "QUOTE": os.getenv("QUOTE", "USDT"),
        "DRY_RUN": os.getenv("DRY_RUN", "1") == "1",
        "USE_USER_STREAM": os.getenv("USE_USER_STREAM", "0") == "1",
        "BALANCE_POLL_SEC": int(os.getenv("BALANCE_POLL_SEC", "20")),
        "RISK_NOTIONAL": float(os.getenv("RISK_NOTIONAL", "20")),
        "LEVERAGE": int(os.getenv("LEVERAGE", "10")),
        "API_KEY": os.getenv("API_KEY"),
        "API_SECRET": os.getenv("API_SECRET"),
        "SECRET_KEY": os.getenv("SECRET_KEY", "dev-secret"),
    }
