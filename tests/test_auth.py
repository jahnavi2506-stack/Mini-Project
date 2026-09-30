from app.utils.security import hash_password, verify_password


def test_register_rejects_missing_fields(client):
    res = client.post("/api/auth/register", json={"email": "a@example.com"})
    assert res.status_code == 400
    body = res.get_json()
    assert body["ok"] is False
    assert "required" in body["error"].lower()


def test_register_rejects_short_password(client):
    res = client.post(
        "/api/auth/register",
        json={
            "email": "short@example.com",
            "username": "shortpass",
            "password": "1234567",
        },
    )
    assert res.status_code == 400
    assert "8" in res.get_json()["error"]


def test_register_rejects_duplicate_user(client):
    payload = {
        "email": "dup@example.com",
        "username": "dupuser",
        "password": "Password123!",
    }
    assert client.post("/api/auth/register", json=payload).status_code == 201
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 409
    assert res.get_json()["ok"] is False


def test_login_rejects_invalid_credentials(client):
    client.post(
        "/api/auth/register",
        json={
            "email": "real@example.com",
            "username": "realuser",
            "password": "Password123!",
        },
    )
    res = client.post("/api/auth/login", json={"email": "real@example.com", "password": "WrongPass1"})
    assert res.status_code == 401
    assert res.get_json()["ok"] is False


def test_me_requires_authentication(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    assert res.get_json()["error"] == "Authentication required"


def test_me_returns_current_user(auth_client):
    res = auth_client.get("/api/auth/me")
    assert res.status_code == 200
    user = res.get_json()["user"]
    assert user["email"] == "authuser@example.com"
    assert user["username"] == "authuser"
    assert user["monthly_income"] == 50000


def test_logout_clears_session(auth_client):
    res = auth_client.post("/api/auth/logout")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True
    res = auth_client.get("/api/auth/me")
    assert res.status_code == 401


def test_password_hash_is_not_stored_in_plain_text():
    raw = "Password123!"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("not-the-password", hashed) is False
