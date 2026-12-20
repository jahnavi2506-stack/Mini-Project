from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.extensions import db
from app.models import Alert, User
from src.notifications_engine import NotificationEngine as RuleNotificationEngine
from src.finance_score import FinanceScoreCalculator


class NotificationService:
    COOLDOWN_HOURS = 24

    @classmethod
    def generate_notifications(
        cls,
        user: User,
        transactions,
        monthly_income: Optional[float],
        budgets: Optional[Dict[str, float]],
        anomaly_alerts: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, str]]:
        notifications = RuleNotificationEngine.generate_notifications(
            transactions,
            monthly_income,
            budgets=budgets,
            anomaly_alerts=anomaly_alerts,
        )

        from app.services.transaction_service import TransactionService

        balance = TransactionService.ledger_balance(user)
        threshold = float(user.low_balance_threshold or 0.0)
        if threshold > 0 and balance < threshold:
            notifications.insert(
                0,
                {
                    "type": "critical",
                    "message": f"Low balance alert: ₹{balance:.0f} is below your threshold of ₹{threshold:.0f}.",
                    "timestamp": datetime.now().isoformat(),
                },
            )
            cls._persist_alert(user, "LOW_BALANCE", notifications[0]["message"], "critical", f"low_balance:{user.id}")

        for item in notifications:
            cls._persist_alert(
                user,
                item.get("type", "info").upper(),
                item.get("message", ""),
                item.get("type", "info"),
                cls._cooldown_key(item.get("message", "")),
            )

        return notifications

    @classmethod
    def _cooldown_key(cls, message: str) -> str:
        return message.strip().lower()[:120]

    @classmethod
    def _persist_alert(cls, user: User, alert_type: str, message: str, severity: str, cooldown_key: str) -> None:
        if not message:
            return
        cutoff = datetime.utcnow() - timedelta(hours=cls.COOLDOWN_HOURS)
        existing = Alert.query.filter_by(user_id=user.id, cooldown_key=cooldown_key).filter(Alert.created_at >= cutoff).first()
        if existing:
            return
        db.session.add(
            Alert(
                user_id=user.id,
                alert_type=alert_type,
                message=message,
                severity=severity,
                cooldown_key=cooldown_key,
            )
        )
        db.session.commit()

    @staticmethod
    def list_alerts(user: User, unread_only: bool = False) -> List[Alert]:
        query = Alert.query.filter_by(user_id=user.id).order_by(Alert.created_at.desc())
        if unread_only:
            query = query.filter_by(is_read=False)
        return query.limit(50).all()

    @staticmethod
    def mark_read(user: User, alert_id: int) -> bool:
        alert = Alert.query.filter_by(id=alert_id, user_id=user.id).first()
        if not alert:
            return False
        alert.is_read = True
        db.session.commit()
        return True

    @staticmethod
    def finance_score(transactions, monthly_income, budgets, anomaly_count=0):
        return FinanceScoreCalculator.calculate_score(
            transactions,
            monthly_income,
            budgets,
            anomaly_count=anomaly_count,
        )
