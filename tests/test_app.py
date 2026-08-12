import pytest

from app import create_app
from app.extensions import db
from app.models import User
from app.utils.security import hash_password


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user(app):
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
        return user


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
        from app.services.transaction_service import TransactionService
        from app.services.notification_service import NotificationService
        from app.services.budget_service import BudgetService

        txs = TransactionService.as_dataclass(user)
        score = NotificationService.finance_score(txs, user.monthly_income, BudgetService.get_user_budgets(user))
        assert 0 <= score["score"] <= 100
