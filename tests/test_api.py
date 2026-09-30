from unittest.mock import patch

from app.extensions import db
from app.models import Alert, User


def test_dashboard_snapshot_requires_auth(client):
    assert client.get("/api/insights/dashboard").status_code == 401
    assert client.get("/api/insights/financial").status_code == 401


def test_dashboard_snapshot_returns_expected_keys(auth_client):
    auth_client.post(
        "/api/transactions",
        json={"amount": 1200, "description": "Groceries", "kind": "expense", "category": "food"},
    )
    res = auth_client.get("/api/insights/dashboard")
    assert res.status_code == 200
    body = res.get_json()
    assert body["ok"] is True
    assert "charts" in body
    assert "summary" in body
    assert "forecast" in body
    assert body["transaction_count"] >= 1


def test_financial_insights_returns_charts(auth_client):
    res = auth_client.get("/api/insights/financial")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True
    assert "charts" in res.get_json()


def test_alerts_list_and_missing_mark_read(auth_client, app):
    empty = auth_client.get("/api/alerts")
    assert empty.status_code == 200
    assert empty.get_json()["alerts"] == []

    with app.app_context():
        user = User.query.filter_by(email="authuser@example.com").one()
        db.session.add(
            Alert(
                user_id=user.id,
                alert_type="INFO",
                message="Budget reminder",
                severity="info",
            )
        )
        db.session.commit()
        alert_id = Alert.query.filter_by(user_id=user.id).one().id

    listed = auth_client.get("/api/alerts")
    assert listed.status_code == 200
    assert listed.get_json()["alerts"][0]["message"] == "Budget reminder"

    read = auth_client.patch(f"/api/alerts/{alert_id}/read")
    assert read.status_code == 200
    assert read.get_json()["ok"] is True

    missing = auth_client.patch("/api/alerts/999/read")
    assert missing.status_code == 404


def test_health_ready_checks_database(client):
    res = client.get("/health/ready")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] is True


def test_ai_assistant_fails_without_api_key(auth_client):
    res = auth_client.post(
        "/api/ai/assistant",
        json={"question": "Where did I spend the most this month?"},
    )
    assert res.status_code == 502
    body = res.get_json()
    assert body["ok"] is False
    assert "GEMINI_API_KEY" in body["error"]


def test_ai_assistant_uses_mocked_response(auth_client):
    with patch(
        "app.routes.api_ai.AIService.answer_question",
        return_value={"ok": True, "answer": "Most spending was on food."},
    ) as mocked:
        res = auth_client.post(
            "/api/ai/assistant",
            json={"question": "Where did I spend the most this month?"},
        )
    assert res.status_code == 200
    assert res.get_json()["answer"] == "Most spending was on food."
    mocked.assert_called_once()


def test_ai_assistant_requires_authentication(client):
    res = client.post("/api/ai/assistant", json={"question": "How much did I save?"})
    assert res.status_code == 401


def test_plaid_link_token_fails_without_credentials(auth_client):
    res = auth_client.post("/api/plaid/link-token")
    assert res.status_code == 502
    assert res.get_json()["ok"] is False


def test_plaid_exchange_requires_public_token(auth_client):
    res = auth_client.post("/api/plaid/exchange", json={"public_token": ""})
    assert res.status_code == 400
    assert "public_token" in res.get_json()["error"]


def test_plaid_accounts_and_sync_without_linked_bank(auth_client):
    accounts = auth_client.get("/api/plaid/accounts")
    assert accounts.status_code == 200
    assert accounts.get_json()["accounts"] == []

    sync = auth_client.post("/api/plaid/sync")
    assert sync.status_code == 404
    assert sync.get_json()["ok"] is False
