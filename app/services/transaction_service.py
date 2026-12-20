from datetime import datetime
from typing import List, Optional

from src.category_predictor import predict_category
from app.extensions import db
from app.models import Transaction, User
from app.services.data_loader import DatabaseDataLoader
from app.services.pipeline_service import PipelineService


class TransactionService:
    @staticmethod
    def parse_transaction_date(value) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        text = str(value).strip()
        if not text:
            return None
        try:
            if len(text) == 10:
                return datetime.strptime(text, "%Y-%m-%d")
            return datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError("Invalid date") from exc

    @staticmethod
    def resolve_category_and_kind(
        description: str,
        merchant: str,
        category: str,
        kind: str,
        kind_explicit: bool,
    ) -> tuple:
        selected_kind = (kind or "expense").strip().lower()
        if selected_kind not in ("income", "expense"):
            selected_kind = "expense"
        chosen = (category or "").strip()
        if chosen:
            return chosen, selected_kind

        predicted = predict_category(description, merchant)
        if predicted == "income":
            if kind_explicit and selected_kind != "income":
                return "other", selected_kind
            return "income", "income"
        return predicted, selected_kind

    @staticmethod
    def ledger_balance(user: User) -> float:
        total = (
            db.session.query(db.func.coalesce(db.func.sum(Transaction.amount), 0.0))
            .filter(Transaction.user_id == user.id)
            .scalar()
        )
        return round(float(total or 0.0), 2)

    @staticmethod
    def sync_stored_balance(user: User) -> float:
        db.session.flush()
        user.current_balance = TransactionService.ledger_balance(user)
        return user.current_balance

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
        kind_explicit: bool = False,
    ) -> Transaction:
        if not description:
            raise ValueError("Description is required")
        if amount <= 0:
            raise ValueError("Amount must be greater than 0")

        category, kind = TransactionService.resolve_category_and_kind(
            description, merchant, category, kind, kind_explicit
        )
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
        TransactionService.sync_stored_balance(user)
        db.session.commit()
        PipelineService.invalidate(user.id)
        return row

    @staticmethod
    def get_for_user(user: User, transaction_id: int) -> Optional[Transaction]:
        return Transaction.query.filter_by(id=transaction_id, user_id=user.id).first()

    @staticmethod
    def update(
        user: User,
        transaction_id: int,
        amount: float,
        description: str,
        category: str = "",
        merchant: str = "",
        kind: str = "expense",
        transaction_date: Optional[datetime] = None,
        kind_explicit: bool = False,
    ) -> Transaction:
        row = TransactionService.get_for_user(user, transaction_id)
        if row is None:
            raise ValueError("Transaction not found")
        if not description:
            raise ValueError("Description is required")
        if amount <= 0:
            raise ValueError("Amount must be greater than 0")

        category, kind = TransactionService.resolve_category_and_kind(
            description, merchant, category, kind, kind_explicit
        )
        row.amount = abs(amount) if kind == "income" else -abs(amount)
        row.description = description.strip()
        row.category = category or None
        row.merchant = merchant or None
        if transaction_date is not None:
            row.transaction_date = transaction_date
        TransactionService.sync_stored_balance(user)
        db.session.commit()
        PipelineService.invalidate(user.id)
        return row

    @staticmethod
    def delete(user: User, transaction_id: int) -> bool:
        row = TransactionService.get_for_user(user, transaction_id)
        if row is None:
            return False
        db.session.delete(row)
        TransactionService.sync_stored_balance(user)
        db.session.commit()
        PipelineService.invalidate(user.id)
        return True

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
