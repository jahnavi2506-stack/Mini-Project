from datetime import datetime

from app.extensions import db
from app.models.user import utcnow


class Transaction(db.Model):
    __tablename__ = "transactions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(50))
    merchant = db.Column(db.String(100))
    transaction_date = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    source = db.Column(db.String(20), default="manual")
    plaid_transaction_id = db.Column(db.String(128), unique=True, nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship("User", back_populates="transactions")

    __table_args__ = (
        db.Index("ix_transactions_user_date", "user_id", "transaction_date"),
    )
