from datetime import datetime, timezone

from flask_login import UserMixin

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    username = db.Column(db.String(100), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100))
    monthly_income = db.Column(db.Float, default=0.0)
    savings_goal = db.Column(db.Float, default=0.0)
    low_balance_threshold = db.Column(db.Float, default=5000.0)
    current_balance = db.Column(db.Float, default=0.0)
    is_demo = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    transactions = db.relationship("Transaction", back_populates="user", lazy="dynamic")
    budgets = db.relationship("Budget", back_populates="user", lazy="dynamic")
    goals = db.relationship("FinancialGoal", back_populates="user", lazy="dynamic")
    alerts = db.relationship("Alert", back_populates="user", lazy="dynamic")
    plaid_items = db.relationship("PlaidItem", back_populates="user", lazy="dynamic")

    def get_id(self):
        return str(self.id)

    @property
    def is_active(self):
        return True

    @property
    def user_id(self):
        return self.username
