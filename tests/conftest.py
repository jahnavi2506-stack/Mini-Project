"""Shared pytest fixtures for IntelliBank.

Tests use create_app("testing"), which points SQLAlchemy at an in-memory
SQLite database. That keeps automated tests off instance/finance.db.
Gemini and Plaid keys are blank so tests never call those live APIs.
"""

import pytest

from app import create_app
from app.extensions import db
from app.models import User
from app.services import pipeline_service
from app.utils.security import hash_password


@pytest.fixture
def app():
    application = create_app("testing")
    application.config["GEMINI_API_KEY"] = ""
    application.config["PLAID_CLIENT_ID"] = ""
    application.config["PLAID_SECRET"] = ""
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
        pipeline_service._pipeline_cache.clear()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user(app):
    with app.app_context():
        created = User(
            email="test@example.com",
            username="testuser",
            password_hash=hash_password("Password123!"),
            name="Test User",
            monthly_income=50000,
        )
        db.session.add(created)
        db.session.commit()
        user_id = created.id
    return user_id


@pytest.fixture
def auth_client(client):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "authuser@example.com",
            "username": "authuser",
            "password": "Password123!",
            "monthly_income": 50000,
        },
    )
    assert response.status_code == 201
    return client
