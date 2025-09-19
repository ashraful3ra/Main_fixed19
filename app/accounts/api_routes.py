from flask import Blueprint, request, jsonify
from ..models import Account
from .. import db
from ..binance_client import BinanceClient

accounts_api_bp = Blueprint('accounts_api', __name__)

def _base_url_for(testnet: bool) -> str:
    return "https://testnet.binancefuture.com" if testnet else "https://fapi.binance.com"

def _balance_for(acc: Account):
    try:
        cli = BinanceClient(api_key=acc.api_key, api_secret=acc.api_secret, base_url=_base_url_for(acc.is_testnet))
        arr = cli.futures_balance()  # list of {'asset': 'USDT', 'balance': '...', 'availableBalance': '...'}
        usdt = next((b for b in arr if b.get('asset') in ('USDT','BUSD')), None)
        if not usdt: return None
        # Prefer availableBalance if present
        val = usdt.get('availableBalance') or usdt.get('balance') or usdt.get('crossWalletBalance')
        return float(val)
    except Exception as e:
        return None

@accounts_api_bp.get('/')
def list_accounts():
    items = []
    for acc in Account.query.order_by(Account.id.asc()).all():
        items.append({
            "id": acc.id,
            "name": acc.name,
            "is_testnet": bool(acc.is_testnet),
            "balance": _balance_for(acc)
        })
    return jsonify({"accounts": items})

@accounts_api_bp.post('/')
def create_account():
    data = request.get_json(force=True) or {}
    name = (data.get('name') or '').strip()
    api_key = data.get('api_key') or ''
    api_secret = data.get('api_secret') or ''
    is_testnet = bool(data.get('is_testnet'))
    if not name or not api_key or not api_secret:
        return jsonify({"success": False, "message": "name, api_key, api_secret required"}), 400
    if Account.query.filter_by(name=name).first():
        return jsonify({"success": False, "message": "Account name already exists"}), 400
    acc = Account(name=name, api_key=api_key, api_secret=api_secret, is_testnet=is_testnet)
    db.session.add(acc)
    db.session.commit()
    return jsonify({"success": True, "id": acc.id})

@accounts_api_bp.delete('/<int:acc_id>')
def delete_account(acc_id: int):
    acc = Account.query.get_or_404(acc_id)
    db.session.delete(acc)
    db.session.commit()
    return jsonify({"success": True})

@accounts_api_bp.get('/<int:acc_id>/balance')
def balance_one(acc_id: int):
    acc = Account.query.get_or_404(acc_id)
    bal = _balance_for(acc)
    return jsonify({"asset":"USDT","balance": bal})


@accounts_api_bp.get('/balance')
def balance_query():
    """Get balance by account_id (query) or return first account's balance.
    Example: /accounts/api/balance?account_id=1
    """
    acc_id = request.args.get('account_id', type=int)
    acc = Account.query.get(acc_id) if acc_id else Account.query.first()
    if not acc:
        return jsonify({'asset': 'USDT', 'balance': None})
    return jsonify({'asset': 'USDT', 'balance': _balance_for(acc)})
