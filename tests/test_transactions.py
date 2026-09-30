from app.extensions import db
from app.models import Transaction


def test_create_transaction_persists_expense(auth_client, app):
    res = auth_client.post(
        "/api/transactions",
        json={"amount": 250, "description": "Lunch", "kind": "expense", "category": "food"},
    )
    assert res.status_code == 201
    payload = res.get_json()
    assert payload["ok"] is True
    assert payload["transaction"]["description"] == "Lunch"
    assert payload["transaction"]["is_income"] is False
    assert payload["transaction"]["amount"] == 250

    listed = auth_client.get("/api/transactions")
    assert listed.status_code == 200
    descriptions = [tx["description"] for tx in listed.get_json()["transactions"]]
    assert "Lunch" in descriptions

    with app.app_context():
        assert Transaction.query.filter_by(description="Lunch").count() == 1


def test_income_transaction_increases_balance(auth_client):
    res = auth_client.post(
        "/api/transactions",
        json={"amount": 50000, "description": "Salary", "kind": "income"},
    )
    assert res.status_code == 201
    assert res.get_json()["transaction"]["is_income"] is True

    me = auth_client.get("/api/auth/me")
    assert me.get_json()["user"]["current_balance"] == 50000


def test_create_transaction_rejects_zero_amount(auth_client):
    res = auth_client.post(
        "/api/transactions",
        json={"amount": 0, "description": "Nothing", "kind": "expense"},
    )
    assert res.status_code == 400
    assert "greater than 0" in res.get_json()["error"]


def test_create_transaction_rejects_missing_description(auth_client):
    res = auth_client.post(
        "/api/transactions",
        json={"amount": 100, "description": "  ", "kind": "expense"},
    )
    assert res.status_code == 400
    assert "description" in res.get_json()["error"].lower()


def test_list_transactions_requires_auth(client):
    res = client.get("/api/transactions")
    assert res.status_code == 401
