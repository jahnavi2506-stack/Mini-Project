def test_set_and_get_budgets(auth_client):
    res = auth_client.put("/api/budgets", json={"budgets": {"food": 8000, "transport": 3000}})
    assert res.status_code == 200
    saved = res.get_json()
    assert saved["ok"] is True
    assert saved["budgets"]["food"] == 8000
    assert saved["budgets"]["transport"] == 3000

    listed = auth_client.get("/api/budgets")
    assert listed.status_code == 200
    assert listed.get_json()["budgets"]["food"] == 8000


def test_set_budgets_rejects_invalid_payload(auth_client):
    res = auth_client.put("/api/budgets", json={"budgets": "not-an-object"})
    assert res.status_code == 400
    assert res.get_json()["ok"] is False


def test_set_budgets_ignores_non_positive_limits(auth_client):
    res = auth_client.put("/api/budgets", json={"budgets": {"food": 5000, "travel": 0, "": 100}})
    assert res.status_code == 200
    budgets = res.get_json()["budgets"]
    assert budgets == {"food": 5000.0}


def test_budgets_require_authentication(client):
    assert client.get("/api/budgets").status_code == 401
    assert client.put("/api/budgets", json={"budgets": {"food": 1000}}).status_code == 401


def test_budget_isolation_between_users(client):
    client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "username": "owner", "password": "Password123!"},
    )
    client.put("/api/budgets", json={"budgets": {"food": 8000}})

    client.post("/api/auth/logout")
    client.post(
        "/api/auth/register",
        json={"email": "viewer@example.com", "username": "viewer", "password": "Password123!"},
    )
    res = client.get("/api/budgets")
    assert res.status_code == 200
    assert res.get_json()["budgets"] == {}
