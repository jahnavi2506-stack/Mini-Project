from flask import Blueprint, jsonify, request
from flask_login import login_required, login_user, logout_user, current_user

from app.extensions import db, limiter
from app.models import User
from app.services.transaction_service import TransactionService
from app.utils.security import hash_password, verify_password

auth_bp = Blueprint("auth_api", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
@limiter.limit("10 per minute")
def register():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    username = (payload.get("username") or payload.get("user_id") or "").strip()
    password = (payload.get("password") or "").strip()
    monthly_income = float(payload.get("monthly_income") or 0.0)
    savings_goal = float(payload.get("savings_goal") or 0.0)

    if not email or not username or not password:
        return jsonify({"ok": False, "error": "email, username, and password are required"}), 400
    if len(password) < 8:
        return jsonify({"ok": False, "error": "Password must be at least 8 characters"}), 400
    if User.query.filter((User.email == email) | (User.username == username)).first():
        return jsonify({"ok": False, "error": "User already exists"}), 409

    user = User(
        email=email,
        username=username,
        password_hash=hash_password(password),
        name=username,
        monthly_income=monthly_income,
        savings_goal=savings_goal,
    )
    db.session.add(user)
    db.session.commit()
    login_user(user)
    return jsonify({"ok": True, "user": {"id": user.id, "username": user.username, "email": user.email}}), 201


@auth_bp.post("/login")
@limiter.limit("20 per minute")
def login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = (payload.get("password") or "").strip()
    user = User.query.filter_by(email=email).first()
    if not user or not verify_password(password, user.password_hash):
        return jsonify({"ok": False, "error": "Invalid credentials"}), 401
    login_user(user)
    return jsonify({"ok": True, "user": {"id": user.id, "username": user.username, "email": user.email}})


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    return jsonify({"ok": True})


@auth_bp.get("/me")
@login_required
def me():
    return jsonify(
        {
            "ok": True,
            "user": {
                "id": current_user.id,
                "username": current_user.username,
                "email": current_user.email,
                "monthly_income": current_user.monthly_income,
                "savings_goal": current_user.savings_goal,
                "current_balance": TransactionService.ledger_balance(current_user),
                "low_balance_threshold": current_user.low_balance_threshold,
            },
        }
    )
