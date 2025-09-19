from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_socketio import SocketIO
from flasgger import Swagger
from werkzeug.exceptions import HTTPException
import os

db = SQLAlchemy()
socketio = SocketIO(cors_allowed_origins="*", async_mode="eventlet")

def create_app():
    app = Flask(__name__, instance_relative_config=True)

    # Instance folder
    try:
        os.makedirs(app.instance_path, exist_ok=True)
    except Exception:
        pass

    # Basic config
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-me')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(app.instance_path, 'database.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Swagger (with grouped tags)
    swagger_template = {
        "swagger": "2.0",
        "host": "127.0.0.1:5000",
        "basePath": "/",
        "schemes": ["http"],
        "info": {
            "title": "Trading Bot API",
            "description": "Section-wise grouped API documentation",
            "version": "1.0.0"
        },
        "tags": [
            {"name": "Accounts", "description": "Manage exchange accounts"},
            {"name": "Bots", "description": "Create, configure, and control bots"},
            {"name": "Trades", "description": "Trade history and open trades"},
            {"name": "Symbols", "description": "Symbols from Binance Futures"},
            {"name": "Reports", "description": "Live/summary reporting"},
            {"name": "System", "description": "Service health and status"}
        ]
    }
    app.config['SWAGGER'] = {'uiversion': 3, 'title': 'Trading Bot API', 'specs_route': '/apidocs/'}
    Swagger(app, template=swagger_template)

    # Init extensions
    db.init_app(app)
    socketio.init_app(app)

    # Create DB tables
    with app.app_context():
        from . import models  # noqa: F401
        db.create_all()

    # Blueprints (no extra prefixes; route strings already include '/api' or '/app')
    from .accounts.routes import accounts_bp         # /accounts + /accounts/api (legacy)
    from .accounts.api_routes import accounts_api_bp # /accounts/api (new, with balances)
    from .bots.routes import bots_bp                 # /api/bots ...
    from .trades import trades_bp                    # /api/trades ...
    from .web.routes import web_bp                   # /app ...

    app.register_blueprint(accounts_bp, url_prefix='/accounts')
    app.register_blueprint(accounts_api_bp, url_prefix='/accounts/api')
    app.register_blueprint(bots_bp)    # routes already start with /api
    app.register_blueprint(trades_bp)  # routes already start with /api
    app.register_blueprint(web_bp)     # routes already start with /app

    # JSON error handler
    @app.errorhandler(HTTPException)
    def handle_http_error(e: HTTPException):
        return jsonify({"success": False, "message": e.description, "code": e.code}), e.code

    # Root -> redirect to /app (optional, keep API root clean)
    @app.route("/")
    def root():
        from flask import redirect
        return redirect("/app")

    # Start background WS threads (Binance kline + balance broadcaster)
    from .ws_manager import WSManager
    from .trade_engine import TradeEngine
    WSManager(app, socketio, enable_kline=False).maybe_start_threads()

    return app
