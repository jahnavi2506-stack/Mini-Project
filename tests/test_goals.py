def test_create_and_list_goal(auth_client):
    res = auth_client.post(
        "/api/goals",
        json={"name": "Emergency fund", "target_amount": 10000, "current_amount": 2500},
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["ok"] is True
    assert body["goal"]["name"] == "Emergency fund"
    assert body["goal"]["target_amount"] == 10000
    assert body["goal"]["remaining_amount"] == 7500
    assert body["goal"]["progress_percent"] == 25.0

    listed = auth_client.get("/api/goals")
    assert listed.status_code == 200
    names = [goal["name"] for goal in listed.get_json()["goals"]]
    assert "Emergency fund" in names


def test_create_goal_requires_name_and_positive_target(auth_client):
    res = auth_client.post("/api/goals", json={"name": "", "target_amount": 0})
    assert res.status_code == 400
    assert "required" in res.get_json()["error"]


def test_update_goal_progress(auth_client):
    created = auth_client.post(
        "/api/goals",
        json={"name": "Laptop", "target_amount": 80000, "current_amount": 10000},
    )
    goal_id = created.get_json()["goal"]["id"]

    res = auth_client.patch(f"/api/goals/{goal_id}", json={"current_amount": 20000})
    assert res.status_code == 200
    goal = res.get_json()["goal"]
    assert goal["current_amount"] == 20000
    assert goal["remaining_amount"] == 60000


def test_update_missing_goal_returns_404(auth_client):
    res = auth_client.patch("/api/goals/999", json={"current_amount": 1})
    assert res.status_code == 404
    assert res.get_json()["ok"] is False


def test_cannot_update_another_users_goal(client):
    client.post(
        "/api/auth/register",
        json={"email": "goalowner@example.com", "username": "goalowner", "password": "Password123!"},
    )
    created = client.post("/api/goals", json={"name": "Trip", "target_amount": 50000})
    goal_id = created.get_json()["goal"]["id"]

    client.post("/api/auth/logout")
    client.post(
        "/api/auth/register",
        json={"email": "intruder@example.com", "username": "intruder", "password": "Password123!"},
    )
    res = client.patch(f"/api/goals/{goal_id}", json={"current_amount": 1})
    assert res.status_code == 404


def test_goals_require_authentication(client):
    assert client.get("/api/goals").status_code == 401
    assert client.post("/api/goals", json={"name": "X", "target_amount": 100}).status_code == 401
