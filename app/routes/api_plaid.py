from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user

from app.services.plaid_service import PlaidService
from app.services.pipeline_service import PipelineService

plaid_bp = Blueprint("plaid_api", __name__, url_prefix="/api/plaid")
plaid_service = PlaidService()


@plaid_bp.post("/link-token")
@login_required
def link_token():
    try:
        token = plaid_service.create_link_token(current_user)
        return jsonify({"ok": True, "link_token": token})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@plaid_bp.post("/exchange")
@login_required
def exchange_token():
    payload = request.get_json(silent=True) or {}
    public_token = (payload.get("public_token") or "").strip()
    if not public_token:
        return jsonify({"ok": False, "error": "public_token is required"}), 400
    try:
        item = plaid_service.exchange_public_token(current_user, public_token)
        return jsonify({"ok": True, "item_id": item.item_id, "status": item.status})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502


@plaid_bp.get("/accounts")
@login_required
def accounts():
    rows = plaid_service.list_accounts(current_user)
    return jsonify(
        {
            "ok": True,
            "accounts": [
                {
                    "id": r.id,
                    "account_id": r.account_id,
                    "name": r.name,
                    "type": r.account_type,
                    "current_balance": r.current_balance,
                    "available_balance": r.available_balance,
                    "currency": r.currency,
                }
                for r in rows
            ],
        }
    )


@plaid_bp.get("/balances")
@login_required
def balances():
    accounts = plaid_service.list_accounts(current_user)
    bank_total = round(sum(float(a.current_balance or 0.0) for a in accounts), 2)
    return jsonify(
        {
            "ok": True,
            "current_balance": bank_total,
            "accounts": [
                {"name": a.name, "current_balance": a.current_balance, "available_balance": a.available_balance}
                for a in accounts
            ],
        }
    )


@plaid_bp.post("/sync")
@login_required
def sync_transactions():
    items = plaid_service.list_items(current_user)
    if not items:
        return jsonify({"ok": False, "error": "No linked bank items found"}), 404
    inserted = 0
    for item in items:
        inserted += plaid_service.sync_transactions(current_user, item)
    PipelineService.invalidate(current_user.id)
    return jsonify({"ok": True, "inserted": inserted})
