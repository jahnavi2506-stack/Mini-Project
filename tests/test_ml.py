def test_predict_category_from_keywords():
    from src.category_predictor import predict_category

    assert predict_category("Uber ride", "Uber") == "transport"
    assert predict_category("Zomato dinner", "") == "food"
    assert predict_category("Netflix subscription", "") == "entertainment"
    assert predict_category("", "") == "other"
    assert predict_category("unknown merchant xyz", "") == "other"


def test_categorize_api_uses_rule_based_fallback(auth_client):
    res = auth_client.post(
        "/api/ml/categorize",
        json={"description": "Uber ride", "merchant": "Uber"},
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["ok"] is True
    assert body["category"] == "transport"
    assert "method" in body


def test_categorize_requires_description(auth_client):
    res = auth_client.post("/api/ml/categorize", json={"description": "  "})
    assert res.status_code == 400
    assert res.get_json()["ok"] is False


def test_ml_endpoints_require_authentication(client):
    assert client.post("/api/ml/categorize", json={"description": "Uber"}).status_code == 401
    assert client.get("/api/ml/anomalies").status_code == 401
    assert client.get("/api/ml/forecast").status_code == 401


def test_anomalies_and_forecast_return_json_without_crashing(auth_client):
    anomalies = auth_client.get("/api/ml/anomalies")
    assert anomalies.status_code == 200
    assert isinstance(anomalies.get_json()["alerts"], list)

    forecast = auth_client.get("/api/ml/forecast")
    assert forecast.status_code == 200
    body = forecast.get_json()
    assert "spending" in body
    assert "cashflow" in body
