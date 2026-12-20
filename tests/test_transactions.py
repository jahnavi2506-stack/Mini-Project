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


def test_add_form_stores_date_and_income(auth_client, app):
    res = auth_client.post(
        "/add_transaction/authuser",
        data={
            "amount": "1500",
            "transaction_date": "2026-11-02",
            "description": "November salary",
            "category": "",
            "merchant": "Employer",
            "kind": "income",
        },
    )
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/dashboard/authuser")
    with app.app_context():
        row = Transaction.query.filter_by(description="November salary").one()
        assert row.amount == 1500
        assert row.transaction_date.strftime("%Y-%m-%d") == "2026-11-02"
        assert row.category == "income"


def test_explicit_category_and_type_are_preserved(auth_client, app):
    res = auth_client.post(
        "/api/transactions",
        json={
            "amount": 900,
            "description": "Monthly salary",
            "category": "food",
            "kind": "expense",
            "date": "2026-10-08",
        },
    )
    assert res.status_code == 201
    body = res.get_json()["transaction"]
    assert body["category"] == "food"
    assert body["is_income"] is False
    assert body["timestamp"].startswith("2026-10-08")


def test_salary_without_explicit_type_is_income(auth_client):
    res = auth_client.post(
        "/api/transactions",
        json={"amount": 2000, "description": "Freelance payment"},
    )
    assert res.status_code == 201
    body = res.get_json()["transaction"]
    assert body["is_income"] is True
    assert body["category"] == "income"


def test_edit_and_delete_update_ledger_for_owner_only(auth_client, app):
    created = auth_client.post(
        "/api/transactions",
        json={"amount": 1000, "description": "Editable rent", "kind": "expense", "category": "bills", "date": "2026-12-01"},
    )
    assert created.status_code == 201
    with app.app_context():
        row = Transaction.query.filter_by(description="Editable rent").one()
        tx_id = row.id
        owner_id = row.user_id

    edited = auth_client.post(
        f"/edit_transaction/authuser/{tx_id}",
        data={
            "amount": "400",
            "transaction_date": "2026-12-03",
            "description": "Editable rent",
            "category": "bills",
            "merchant": "",
            "kind": "expense",
        },
    )
    assert edited.status_code == 302
    me = auth_client.get("/api/auth/me")
    assert me.get_json()["user"]["current_balance"] == -400

    intruder = app.test_client()
    registered = intruder.post(
        "/api/auth/register",
        json={"email": "intruder2@example.com", "username": "intruder2", "password": "Password123!"},
    )
    assert registered.status_code == 201
    blocked = intruder.post(f"/delete_transaction/authuser/{tx_id}")
    assert blocked.status_code == 302
    assert "/dashboard/intruder2" in (blocked.headers.get("Location") or "")
    with app.app_context():
        assert Transaction.query.filter_by(id=tx_id, user_id=owner_id).count() == 1

    # A second test client on this Flask version shares the cookie jar, so sign the owner back in.
    signed_in = auth_client.post(
        "/api/auth/login",
        json={"email": "authuser@example.com", "password": "Password123!"},
    )
    assert signed_in.status_code == 200
    deleted = auth_client.post(f"/delete_transaction/authuser/{tx_id}")
    assert deleted.status_code == 302
    with app.app_context():
        assert Transaction.query.filter_by(id=tx_id).count() == 0
    assert auth_client.get("/api/auth/me").get_json()["user"]["current_balance"] == 0


def test_plaid_sync_keeps_manual_ledger_and_skips_duplicates(auth_client, app):
    from app.models import BankAccount, PlaidItem, User
    from app.services.plaid_service import PlaidService

    created = auth_client.post(
        "/api/transactions",
        json={"amount": 1000, "description": "Manual paycheck", "kind": "income"},
    )
    assert created.status_code == 201

    class FakeClient:
        def transactions_sync(self, request):
            return {
                "added": [
                    {"transaction_id": "sandbox-out", "amount": 25.0, "name": "Cafe", "date": "2026-12-02"},
                    {"transaction_id": "sandbox-in", "amount": -40.0, "name": "Refund", "date": "2026-12-02"},
                ],
                "has_more": False,
                "next_cursor": "cursor-1",
            }

    with app.app_context():
        user = User.query.filter_by(username="authuser").one()
        item = PlaidItem(
            user_id=user.id,
            item_id="item-1",
            access_token="sandbox-access-token",
            status="active",
        )
        db.session.add(item)
        db.session.flush()
        db.session.add(
            BankAccount(
                user_id=user.id,
                plaid_item_id=item.id,
                account_id="acct-1",
                name="Checking",
                current_balance=99999,
            )
        )
        db.session.commit()
        service = PlaidService()
        service._client = FakeClient()
        stored_item = db.session.get(PlaidItem, item.id)
        assert service.sync_transactions(user, stored_item) == 2
        assert service.sync_transactions(user, stored_item) == 0
        amounts = sorted(
            row.amount for row in Transaction.query.filter_by(user_id=user.id, source="plaid").all()
        )
        refreshed = db.session.get(User, user.id)
        bank = BankAccount.query.filter_by(account_id="acct-1").one()
        assert amounts == [-25.0, 40.0]
        assert refreshed.current_balance == 1015
        assert bank.current_balance == 99999


def test_list_transactions_requires_auth(client):
    res = client.get("/api/transactions")
    assert res.status_code == 401
