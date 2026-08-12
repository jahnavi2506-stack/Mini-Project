from app.extensions import db
from app.models.user import utcnow


class PlaidItem(db.Model):
    __tablename__ = "plaid_items"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = db.Column(db.String(128), unique=True, nullable=False)
    access_token = db.Column(db.String(512), nullable=False)
    institution_name = db.Column(db.String(255))
    status = db.Column(db.String(50), default="active")
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="plaid_items")
    accounts = db.relationship("BankAccount", back_populates="plaid_item", lazy="dynamic")


class BankAccount(db.Model):
    __tablename__ = "bank_accounts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plaid_item_id = db.Column(db.Integer, db.ForeignKey("plaid_items.id", ondelete="CASCADE"), nullable=False)
    account_id = db.Column(db.String(128), unique=True, nullable=False)
    name = db.Column(db.String(255))
    account_type = db.Column(db.String(50))
    current_balance = db.Column(db.Float, default=0.0)
    available_balance = db.Column(db.Float, default=0.0)
    currency = db.Column(db.String(10), default="INR")
    last_synced_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow)

    plaid_item = db.relationship("PlaidItem", back_populates="accounts")
