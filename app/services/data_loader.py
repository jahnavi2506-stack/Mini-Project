from typing import List, Optional

from src.data_models import Transaction, UserProfile, DataLoader
from app.models import User, Transaction as DBTransaction


class DatabaseDataLoader(DataLoader):
    """Load financial data from SQLAlchemy models for the ML pipeline."""

    def __init__(self, user: User):
        self.user = user

    def load_transactions(self, user_id: Optional[str] = None) -> List[Transaction]:
        query = DBTransaction.query.filter_by(user_id=self.user.id).order_by(DBTransaction.transaction_date.desc())
        rows = query.all()
        return [self._to_dataclass(row) for row in rows]

    def load_user_profile(self, user_id: str) -> Optional[UserProfile]:
        if user_id and user_id != self.user.username:
            return None
        return UserProfile(
            user_id=self.user.username,
            monthly_income=self.user.monthly_income,
            savings_goal=self.user.savings_goal,
            preferences={"email": self.user.email},
        )

    @staticmethod
    def _to_dataclass(row: DBTransaction) -> Transaction:
        return Transaction(
            amount=float(row.amount),
            description=row.description,
            timestamp=row.transaction_date,
            category=row.category,
            merchant=row.merchant,
            user_id=str(row.user_id),
            metadata={"id": row.id, "source": row.source},
        )
