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


def test_ai_service_uses_fixed_model_and_timeout(app):
    from app.services.ai_service import AIService, MODEL_NAME, REQUEST_TIMEOUT_MS

    captured = {}

    class FakeModels:
        def generate_content(self, model, contents):
            captured["model"] = model
            captured["contents"] = contents
            return type("Response", (), {"text": "  Food was the largest expense.  "})()

    class FakeClient:
        def __init__(self, api_key, http_options):
            captured["timeout"] = http_options.timeout
            captured["api_key_passed"] = bool(api_key)
            self.models = FakeModels()

    app.config["GEMINI_API_KEY"] = "test-gemini-key"
    with app.app_context():
        with patch("google.genai.Client", FakeClient):
            result = AIService.answer_question(
                "Where did I spend the most?",
                {"monthly_savings": 1200},
            )

    assert result == {"ok": True, "answer": "Food was the largest expense."}
    assert captured["model"] == MODEL_NAME == "gemini-3.5-flash-lite"
    assert captured["timeout"] == REQUEST_TIMEOUT_MS == 25000
    assert "Where did I spend the most?" in captured["contents"]
    assert "monthly_savings" in captured["contents"]
    assert captured["api_key_passed"] is True


def test_ai_service_hides_api_key_when_gemini_fails(app):
    from app.services.ai_service import AIService

    class FailingClient:
        def __init__(self, api_key, http_options):
            raise RuntimeError(f"request failed for key {api_key}")

    app.config["GEMINI_API_KEY"] = "secret-gemini-key"
    with app.app_context():
        with patch("google.genai.Client", FailingClient):
            result = AIService.answer_question("How much did I save?", {"balance": 10})

    assert result["ok"] is False
    assert result["error"] == "The AI assistant is temporarily unavailable. Please try again."
    assert "secret-gemini-key" not in result["error"]


class _FakeGeminiError(Exception):
    def __init__(self, code, message, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


def test_ai_service_retries_once_after_transient_504(app):
    from app.services.ai_service import AIService

    calls = {"count": 0}

    class FakeModels:
        def generate_content(self, model, contents):
            calls["count"] += 1
            if calls["count"] == 1:
                raise _FakeGeminiError(504, "504 DEADLINE_EXCEEDED", "DEADLINE_EXCEEDED")
            return type("Response", (), {"text": "Food was the largest expense."})()

    class FakeClient:
        def __init__(self, api_key, http_options):
            self.models = FakeModels()

    app.config["GEMINI_API_KEY"] = "test-gemini-key"
    with app.app_context():
        with patch("google.genai.Client", FakeClient), patch("app.services.ai_service.time.sleep") as slept:
            result = AIService.answer_question("Where did I spend the most?", {"balance": 10})

    assert result == {"ok": True, "answer": "Food was the largest expense."}
    assert calls["count"] == 2
    slept.assert_called_once_with(1)


def test_ai_service_returns_friendly_error_after_repeated_504(app):
    from app.services.ai_service import AIService

    calls = {"count": 0}

    class FakeModels:
        def generate_content(self, model, contents):
            calls["count"] += 1
            raise _FakeGeminiError(504, "504 DEADLINE_EXCEEDED", "DEADLINE_EXCEEDED")

    class FakeClient:
        def __init__(self, api_key, http_options):
            self.models = FakeModels()

    app.config["GEMINI_API_KEY"] = "test-gemini-key"
    with app.app_context():
        with patch("google.genai.Client", FakeClient), patch("app.services.ai_service.time.sleep"):
            result = AIService.answer_question("How much did I save?", {"balance": 10})

    assert result == {
        "ok": False,
        "error": "The AI assistant is temporarily unavailable. Please try again.",
    }
    assert calls["count"] == 2


def test_ai_service_does_not_retry_non_retryable_errors(app):
    from app.services.ai_service import AIService

    calls = {"count": 0}

    class FakeModels:
        def generate_content(self, model, contents):
            calls["count"] += 1
            raise _FakeGeminiError(429, "429 RESOURCE_EXHAUSTED", "RESOURCE_EXHAUSTED")

    class FakeClient:
        def __init__(self, api_key, http_options):
            self.models = FakeModels()

    app.config["GEMINI_API_KEY"] = "test-gemini-key"
    with app.app_context():
        with patch("google.genai.Client", FakeClient), patch("app.services.ai_service.time.sleep") as slept:
            result = AIService.answer_question("How much did I save?", {"balance": 10})

    assert result["ok"] is False
    assert result["error"] == "The AI assistant is temporarily unavailable. Please try again."
    assert calls["count"] == 1
    slept.assert_not_called()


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
