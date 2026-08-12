import csv
import os
from datetime import datetime

from app.extensions import db
from app.models import Budget, Transaction, User
from app.utils.security import hash_password


def import_csv_data(data_dir: str) -> dict:
    users_file = os.path.join(data_dir, "users.csv")
    tx_file = os.path.join(data_dir, "transactions.csv")
    budgets_file = os.path.join(data_dir, "budgets.csv")
    stats = {"users": 0, "transactions": 0, "budgets": 0}

    if os.path.exists(users_file):
        with open(users_file, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                email = (row.get("email") or "").strip().lower()
                username = (row.get("user_id") or "").strip()
                if not email or not username:
                    continue
                user = User.query.filter((User.email == email) | (User.username == username)).first()
                if not user:
                    user = User(
                        email=email,
                        username=username,
                        password_hash=hash_password("ChangeMe123!"),
                        name=username,
                        monthly_income=float(row.get("monthly_income") or 0.0),
                        savings_goal=float(row.get("savings_goal") or 0.0),
                    )
                    db.session.add(user)
                    db.session.flush()
                    stats["users"] += 1

    db.session.commit()

    if os.path.exists(tx_file):
        with open(tx_file, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                username = (row.get("user_id") or "").strip()
                user = User.query.filter_by(username=username).first()
                if not user:
                    continue
                desc = (row.get("description") or "").strip()
                ts_raw = (row.get("timestamp") or "").strip()
                try:
                    tx_date = datetime.strptime(ts_raw, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    tx_date = datetime.now()
                amount = float(row.get("amount") or 0.0)
                exists = Transaction.query.filter_by(
                    user_id=user.id,
                    description=desc,
                    transaction_date=tx_date,
                    amount=amount,
                ).first()
                if exists:
                    continue
                db.session.add(
                    Transaction(
                        user_id=user.id,
                        amount=amount,
                        description=desc,
                        category=(row.get("category") or "").strip() or None,
                        merchant=(row.get("merchant") or "").strip() or None,
                        transaction_date=tx_date,
                        source="import",
                    )
                )
                stats["transactions"] += 1

    if os.path.exists(budgets_file):
        with open(budgets_file, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                username = (row.get("user_id") or "").strip()
                user = User.query.filter_by(username=username).first()
                if not user:
                    continue
                cat = (row.get("category") or "").strip().lower()
                limit = float(row.get("budget_limit") or 0.0)
                if not cat or limit <= 0:
                    continue
                existing = Budget.query.filter_by(user_id=user.id, category=cat).first()
                if existing:
                    existing.limit_amount = limit
                else:
                    db.session.add(Budget(user_id=user.id, category=cat, limit_amount=limit))
                stats["budgets"] += 1

    db.session.commit()
    return stats


def seed_demo_user(username: str = "user123", email: str = "user123@gmail.com") -> User:
    user = User.query.filter_by(username=username).first()
    if user:
        user.password_hash = hash_password("demo1234")
        user.email = email
        db.session.commit()
        return user
    user = User(
        email=email,
        username=username,
        password_hash=hash_password("demo1234"),
        name=username,
        monthly_income=50000.0,
        savings_goal=10000.0,
        is_demo=True,
        current_balance=0.0,
    )
    db.session.add(user)
    db.session.commit()
    return user
