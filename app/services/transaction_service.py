from datetime import datetime
from typing import List, Optional

from src.category_predictor import predict_category
from app.extensions import db
from app.models import Transaction, User
from app.services.data_loader import DatabaseDataLoader
from app.services.pipeline_service import PipelineService


class TransactionService:
    @staticmethod
    def list_for_user(user: User, limit: Optional[int] = None) -> List[Transaction]:
        query = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.transaction_date.desc())
        if limit:
            query = query.limit(limit)
        return query.all()

    @staticmethod
    def create(
        user: User,
        amount: float,
        description: str,
        category: str = "",
        merchant: str = "",
        kind: str = "expense",
        transaction_date: Optional[datetime] = None,
        source: str = "manual",
    ) -> Transaction:
        if not description:
            raise ValueError("Description is required")
        if amount <= 0:
            raise ValueError("Amount must be greater than 0")

        if not category:
            category = predict_category(description, merchant)

        signed_amount = abs(amount) if kind == "income" else -abs(amount)
        row = Transaction(
            user_id=user.id,
            amount=signed_amount,
            description=description.strip(),
            category=category or None,
            merchant=merchant or None,
            transaction_date=transaction_date or datetime.now(),
            source=source,
        )
        db.session.add(row)
        if kind == "income":
            user.current_balance = float(user.current_balance or 0.0) + abs(amount)
        else:
            user.current_balance = float(user.current_balance or 0.0) + signed_amount
        db.session.commit()
        PipelineService.invalidate(user.id)
        return row

    @staticmethod
    def to_payload(row: Transaction) -> dict:
        return {
            "id": row.id,
            "timestamp": row.transaction_date.strftime("%Y-%m-%d %H:%M"),
            "description": row.description,
            "amount": round(abs(row.amount or 0.0), 2),
            "is_income": (row.amount or 0) >= 0,
            "category": row.category or "",
            "merchant": row.merchant or "",
            "source": row.source,
        }

    @staticmethod
    def as_dataclass(user: User):
        return DatabaseDataLoader(user).load_transactions()
