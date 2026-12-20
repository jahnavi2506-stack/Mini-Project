import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from src.data_models import Transaction


def month_start(d: date) -> date:
    return date(d.year, d.month, 1)


def add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, 1)


def parse_month(month_str: str) -> Optional[date]:
    if not month_str:
        return None
    parts = month_str.strip().split("-")
    if len(parts) != 2:
        return None
    try:
        y, m = int(parts[0]), int(parts[1])
        if 1 <= m <= 12:
            return date(y, m, 1)
    except (ValueError, TypeError):
        return None
    return None


class ChartService:
    @staticmethod
    def tx_date(t: Transaction) -> date:
        try:
            return t.timestamp.date()
        except Exception:
            return datetime.now().date()

    @classmethod
    def chart_data_for_user(
        cls,
        transactions: List[Transaction],
        focus_month: Optional[date] = None,
        scope: str = "6months",
    ) -> dict:
        today = datetime.now().date()
        focus = month_start(focus_month) if focus_month else month_start(today)

        if scope == "this_month":
            n_months = 1
        elif scope == "3months":
            n_months = 3
        elif scope == "all":
            n_months = 12
        else:
            n_months = 6

        end_month = focus
        months = [add_months(end_month, -i) for i in reversed(range(n_months))]
        month_labels = [f"{calendar.month_abbr[m.month]} {m.year}" for m in months]
        monthly_totals = []
        for m in months:
            m_next = add_months(m, 1)
            total = 0.0
            for t in transactions:
                td = cls.tx_date(t)
                if m <= td < m_next and (t.amount or 0) < 0:
                    total += abs(t.amount)
            monthly_totals.append(round(total, 2))

        range_start = months[0] if months else focus
        range_end = add_months(end_month, 1) if scope != "all" else today + timedelta(days=1)
        if scope == "all":
            if transactions:
                range_start = month_start(min(cls.tx_date(t) for t in transactions))
            else:
                range_start = focus

        def in_range(t):
            d = cls.tx_date(t)
            return range_start <= d < range_end

        txs_in_scope = [t for t in transactions if in_range(t)]

        category_order = ["Food", "Transport", "Shopping", "Bills", "Education", "Other"]
        category_keys = {
            "food": "Food",
            "groceries": "Food",
            "transport": "Transport",
            "shopping": "Shopping",
            "bills": "Bills",
            "utilities": "Bills",
            "education": "Education",
        }
        category_totals = defaultdict(float)
        for t in txs_in_scope:
            amt = t.amount or 0
            if amt >= 0:
                continue
            key = (t.category or "").strip().lower()
            mapped = category_keys.get(key, "Other")
            category_totals[mapped] += abs(amt)
        category_data = [round(category_totals.get(k, 0.0), 2) for k in category_order]

        trend_days = 30
        end_day = min(today, range_end - timedelta(days=1)) if range_end else today
        start_day = end_day - timedelta(days=trend_days - 1)
        labels = [(start_day + timedelta(days=i)) for i in range(trend_days)]
        label_strs = [d.strftime("%b %d") for d in labels]
        income_series = []
        expense_series = []
        for d in labels:
            inc = 0.0
            exp = 0.0
            for t in transactions:
                if cls.tx_date(t) != d:
                    continue
                amt = t.amount or 0
                if amt >= 0:
                    inc += amt
                else:
                    exp += abs(amt)
            income_series.append(round(inc, 2))
            expense_series.append(round(exp, 2))

        week_days = 7
        w_end = min(today, range_end - timedelta(days=1)) if range_end else today
        w_start = w_end - timedelta(days=week_days - 1)
        w_labels = [(w_start + timedelta(days=i)) for i in range(week_days)]
        w_label_strs = [d.strftime("%a") for d in w_labels]
        w_spend = []
        for d in w_labels:
            exp = 0.0
            for t in transactions:
                if cls.tx_date(t) == d and (t.amount or 0) < 0:
                    exp += abs(t.amount)
            w_spend.append(round(exp, 2))

        return {
            "monthly_spending": {"labels": month_labels, "data": monthly_totals},
            "expense_distribution": {"labels": category_order, "data": category_data},
            "income_vs_expense": {"labels": label_strs, "income": income_series, "expense": expense_series},
            "weekly_spending": {"labels": w_label_strs, "data": w_spend},
        }

    @classmethod
    def available_months(cls, transactions: List[Transaction], last_n: int = 12) -> List[Tuple[str, str]]:
        months = set()
        for t in transactions:
            try:
                d = cls.tx_date(t)
            except Exception:
                continue
            months.add((d.year, d.month))

        if months:
            sorted_months = sorted(months, key=lambda ym: (ym[0], ym[1]), reverse=True)[:last_n]
            return [(f"{y:04d}-{m:02d}", f"{calendar.month_abbr[m]} {y}") for (y, m) in sorted_months]

        today = datetime.now().date()
        focus = month_start(today)
        out = []
        for i in range(last_n):
            m = add_months(focus, -i)
            out.append((m.strftime("%Y-%m"), f"{calendar.month_abbr[m.month]} {m.year}"))
        return out

    @classmethod
    def latest_transaction_month(cls, transactions: List[Transaction]) -> Optional[date]:
        latest = None
        for t in transactions:
            try:
                d = cls.tx_date(t)
            except Exception:
                continue
            md = date(d.year, d.month, 1)
            if latest is None or md > latest:
                latest = md
        return latest
