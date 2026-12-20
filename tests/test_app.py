from app.extensions import db
from app.models import User
from app.utils.security import hash_password


def test_html_register_starts_with_no_transactions(client, app):
    res = client.post(
        "/register",
        data={
            "user_id": "newstudent",
            "email": "newstudent@example.com",
            "password": "Password123!",
            "monthly_income": "40000",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"No transactions yet" in res.data
    assert b"No activity this month" in res.data
    with app.app_context():
        from app.models import Transaction

        user = User.query.filter_by(username="newstudent").one()
        assert Transaction.query.filter_by(user_id=user.id).count() == 0
        assert User.query.filter_by(username="user123").first() is None


def test_load_sample_data_requires_login(client, app):
    res = client.get("/load_sample_data")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]
    assert client.get("/api/auth/me").status_code == 401
    with app.app_context():
        assert User.query.filter_by(username="user123").first() is None
        assert User.query.count() == 0


def test_load_sample_data_keeps_the_signed_in_user(auth_client, app):
    me = auth_client.get("/api/auth/me")
    assert me.status_code == 200
    username = me.get_json()["user"]["username"]

    res = auth_client.get("/load_sample_data")
    assert res.status_code == 200
    assert b"Sample Data Loaded" in res.data

    me_after = auth_client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.get_json()["user"]["username"] == username
    assert username != "user123"

    demo_login = auth_client.post(
        "/api/auth/login",
        json={"email": "user123@gmail.com", "password": "demo1234"},
    )
    assert demo_login.status_code == 401
    with app.app_context():
        assert User.query.filter_by(username="user123").first() is None


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_register_and_login(client):
    res = client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "username": "alice",
            "password": "Password123!",
            "monthly_income": 60000,
        },
    )
    assert res.status_code == 201
    res = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Password123!"})
    assert res.status_code == 200
    assert res.get_json()["ok"] is True


def test_create_transaction_requires_auth(client):
    res = client.post("/api/transactions", json={"amount": 100, "description": "Coffee"})
    assert res.status_code == 401


def test_user_isolation(client, app):
    with app.app_context():
        user = User(
            email="test@example.com",
            username="testuser",
            password_hash=hash_password("Password123!"),
            name="Test User",
            monthly_income=50000,
        )
        db.session.add(user)
        db.session.commit()

    client.post("/api/auth/login", json={"email": "test@example.com", "password": "Password123!"})
    res = client.post("/api/transactions", json={"amount": 250, "description": "Lunch", "kind": "expense"})
    assert res.status_code == 201

    with app.app_context():
        other = User(
            email="other@example.com",
            username="other",
            password_hash=hash_password("Password123!"),
            name="Other",
        )
        db.session.add(other)
        db.session.commit()

    client.post("/api/auth/login", json={"email": "other@example.com", "password": "Password123!"})
    res = client.get("/api/transactions")
    data = res.get_json()
    assert all(tx["description"] != "Lunch" for tx in data["transactions"])


def test_finance_score(client, app):
    with app.app_context():
        user = User(
            email="test@example.com",
            username="testuser",
            password_hash=hash_password("Password123!"),
            name="Test User",
            monthly_income=50000,
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client.post("/api/auth/login", json={"email": "test@example.com", "password": "Password123!"})
    client.post("/api/transactions", json={"amount": 50000, "description": "Salary", "kind": "income"})
    client.post("/api/transactions", json={"amount": 1000, "description": "Food", "kind": "expense", "category": "food"})
    with app.app_context():
        user = db.session.get(User, user_id)
        from app.services.budget_service import BudgetService
        from app.services.notification_service import NotificationService
        from app.services.transaction_service import TransactionService

        txs = TransactionService.as_dataclass(user)
        score = NotificationService.finance_score(txs, user.monthly_income, BudgetService.get_user_budgets(user))
        assert 0 <= score["score"] <= 100
