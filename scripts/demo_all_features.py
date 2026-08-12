#!/usr/bin/env python
"""
IntelliBank — Complete Feature Demo
===================================

Run (server must be running):
    cd Mini-Project
    .venv\\Scripts\\activate
    python app.py

In another terminal:
    python scripts/demo_all_features.py

Or run self-contained (uses Flask test client, no server needed):
    python scripts/demo_all_features.py --local

Demo accounts
-------------
Primary demo (recommended):
    Email:    user123@gmail.com
    Password: demo1234
    Username: user123

Imported CSV users (default password for all):
    Password: ChangeMe123!

    Email                              | Username
    -----------------------------------|------------
    user123@gmail.com                  | user123
    johndoe@gmail.com                  | john_doe
    deepu12@gmail.com                  | Deepika
    sankeerthanareddy127@gmail.com     | Sankeerthana
    ayinjahnavi@gmail.com              | jahnavi
    rakeshnandhan1@gmail.com           | Rakesh
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# ---------------------------------------------------------------------------
# Demo credentials (edit here if you register a custom demo account)
# ---------------------------------------------------------------------------
DEMO_EMAIL = "user123@gmail.com"
DEMO_PASSWORD = "demo1234"
DEMO_USERNAME = "user123"
BASE_URL = "http://127.0.0.1:5000"


def _pretty(data) -> str:
    if data is None:
        return ""
    if isinstance(data, (dict, list)):
        return json.dumps(data, indent=2, default=str)
    return str(data)


class DemoRunner:
    def __init__(self, client, label: str = "HTTP", base_url: str = BASE_URL):
        self.client = client
        self.label = label
        self.base_url = base_url
        self.passed = 0
        self.failed = 0

    def step(self, title: str, method: str, path: str, *, json_body=None, expect=(200, 201)):
        print(f"\n{'=' * 72}")
        print(f"[{self.label}] {title}")
        print(f"{method} {path}")
        if json_body is not None:
            print(f"Body: {_pretty(json_body)}")

        fn = getattr(self.client, method.lower())
        kwargs = {}
        if json_body is not None:
            kwargs["json"] = json_body

        if self.label == "LOCAL":
            response = fn(path, **kwargs)
        else:
            response = fn(f"{self.base_url}{path}", **kwargs)

        status = getattr(response, "status_code", None)
        try:
            payload = response.get_json(silent=True)
        except Exception:
            payload = None

        ok = status in expect if isinstance(expect, tuple) else status == expect
        marker = "OK" if ok else "FAIL"
        print(f"Status: {status} [{marker}]")
        if payload is not None:
            print(_pretty(payload))
        elif hasattr(response, "get_data"):
            text = response.get_data(as_text=True)
            if text and len(text) < 400:
                print(text)

        if ok:
            self.passed += 1
        else:
            self.failed += 1
        return response, payload

    def summary(self):
        print(f"\n{'=' * 72}")
        print(f"DEMO SUMMARY — passed: {self.passed}, failed: {self.failed}")
        print(f"{'=' * 72}")


def ensure_demo_user(app):
    with app.app_context():
        from app.extensions import db
        from app.services.import_service import import_csv_data, seed_demo_user
        from app.models import User
        from app.services.transaction_service import TransactionService
        from app.utils.security import hash_password

        import_csv_data(str(app.config["DATA_DIR"]))
        user = User.query.filter_by(email=DEMO_EMAIL).first()
        if user:
            user.password_hash = hash_password(DEMO_PASSWORD)
            user.username = DEMO_USERNAME
            db.session.commit()
        else:
            user = seed_demo_user(DEMO_USERNAME, DEMO_EMAIL)
        if TransactionService.list_for_user(user, limit=1):
            return
        sample = app.config["DATA_DIR"] / "sample_transactions.csv"
        if not sample.exists():
            return
        import csv
        from datetime import datetime

        from app.services.transaction_service import TransactionService as TS

        count = 0
        with open(sample, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if count >= 30:
                    break
                amount = float(row.get("amount") or 0)
                ts_raw = (row.get("timestamp") or "").strip()
                try:
                    tx_date = datetime.strptime(ts_raw, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    tx_date = datetime.now()
                TS.create(
                    user,
                    amount=abs(amount),
                    description=(row.get("description") or "Sample").strip(),
                    category=(row.get("category") or "").strip(),
                    merchant=(row.get("merchant") or "").strip(),
                    kind="income" if amount >= 0 else "expense",
                    transaction_date=tx_date,
                    source="demo",
                )
                count += 1
        db.session.commit()


def run_demo(client, label: str, base_url: str = BASE_URL):
    demo = DemoRunner(client, label=label, base_url=base_url)

    print("\nIntelliBank — FULL FEATURE DEMO")
    print(f"Using account: {DEMO_EMAIL} / {DEMO_PASSWORD} (username: {DEMO_USERNAME})")

    # --- Health ---
    demo.step("Health check", "GET", "/health")
    demo.step("Readiness check", "GET", "/health/ready", expect=(200, 503))

    # --- Auth ---
    demo.step(
        "Login",
        "POST",
        "/api/auth/login",
        json_body={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        expect=(200,),
    )
    demo.step("Current user profile", "GET", "/api/auth/me")

    # --- Transactions ---
    demo.step(
        "Create expense transaction",
        "POST",
        "/api/transactions",
        json_body={
            "amount": 450,
            "description": "Demo Domino's Pizza",
            "merchant": "Dominos",
            "kind": "expense",
        },
    )
    demo.step(
        "Create income transaction",
        "POST",
        "/api/transactions",
        json_body={
            "amount": 50000,
            "description": "Demo monthly salary",
            "kind": "income",
        },
    )
    demo.step("List transactions", "GET", "/api/transactions")

    # --- Budgets ---
    demo.step("Get budgets", "GET", "/api/budgets")
    demo.step(
        "Set budgets",
        "PUT",
        "/api/budgets",
        json_body={
            "budgets": {
                "food": 8000,
                "transport": 3000,
                "shopping": 5000,
                "education": 5000,
            }
        },
    )

    # --- Insights / Dashboard APIs ---
    demo.step("Dashboard snapshot", "GET", "/api/insights/dashboard?scope=6months")
    demo.step("Financial chart data", "GET", "/api/insights/financial?scope=3months")

    # --- ML ---
    demo.step(
        "ML categorization",
        "POST",
        "/api/ml/categorize",
        json_body={"description": "Uber ride to office", "merchant": "Uber"},
    )
    demo.step("ML anomaly detection", "GET", "/api/ml/anomalies")
    demo.step("ML spending & cash-flow forecast", "GET", "/api/ml/forecast")
    demo.step("ML model metrics", "GET", "/api/ml/metrics")

    # --- Savings goals ---
    demo.step("List savings goals", "GET", "/api/goals")
    _, goal_payload = demo.step(
        "Create savings goal",
        "POST",
        "/api/goals",
        json_body={
            "name": "Demo Laptop Goal",
            "target_amount": 80000,
            "current_amount": 42000,
            "target_date": "2026-12-31",
        },
    )
    goal_id = None
    if isinstance(goal_payload, dict) and goal_payload.get("goal"):
        goal_id = goal_payload["goal"].get("id")
    if goal_id:
        demo.step(
            "Update savings goal progress",
            "PATCH",
            f"/api/goals/{goal_id}",
            json_body={"current_amount": 45000},
        )

    # --- Alerts ---
    demo.step("List alerts", "GET", "/api/alerts")

    # --- AI assistant ---
    demo.step(
        "Gemini financial assistant",
        "POST",
        "/api/ai/assistant",
        json_body={"question": "How much did I save this month and where did I spend the most?"},
        expect=(200, 502),
    )

    # --- Plaid (sandbox; requires PLAID_* in .env) ---
    demo.step(
        "Plaid link token",
        "POST",
        "/api/plaid/link-token",
        expect=(200, 502),
    )
    demo.step("Plaid linked accounts", "GET", "/api/plaid/accounts", expect=(200, 502))
    demo.step("Plaid balances", "GET", "/api/plaid/balances", expect=(200, 502))

    # --- Web UI pages (manual browser demo) ---
    print(f"\n{'=' * 72}")
    print("WEB UI — open these in your browser while logged in")
    print(f"{'=' * 72}")
    pages = [
        ("Home", "/"),
        ("Login", "/login"),
        ("Register", "/register"),
        ("Load sample data", "/load_sample_data"),
        ("Dashboard", f"/dashboard/{DEMO_USERNAME}"),
        ("Add transaction", f"/add_transaction/{DEMO_USERNAME}"),
        ("Train ML models", f"/train/{DEMO_USERNAME}"),
        ("Insights page", f"/insights/{DEMO_USERNAME}"),
    ]
    for name, path in pages:
        url = f"{base_url}{path}" if label == "HTTP" else path
        print(f"  {name:20} {url}")

    print("\nDashboard features to show live:")
    print("  - Chart.js: monthly spending, expense pie, income vs expense, weekly activity")
    print("  - Quick Add transaction (AJAX)")
    print("  - Manage Budgets modal")
    print("  - Finance Health Score")
    print("  - Smart notifications + EmailJS alerts")
    print("  - Recurring payment predictions")
    print("  - Spending forecast card")
    print("  - Savings goals card")

    demo.step("Logout", "POST", "/api/auth/logout")
    demo.summary()
    return demo.failed == 0


def main():
    parser = argparse.ArgumentParser(description="Run IntelliBank full feature demo")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Use Flask test client (no running server required)",
    )
    parser.add_argument(
        "--url",
        default=BASE_URL,
        help=f"Base URL when using live server (default: {BASE_URL})",
    )
    args = parser.parse_args()
    base_url = args.url.rstrip("/")

    if args.local:
        from app import create_app

        app = create_app()
        ensure_demo_user(app)
        with app.app_context():
            ok = run_demo(app.test_client(), label="LOCAL", base_url=base_url)
    else:
        try:
            import requests
        except ImportError:
            print("Install requests or use --local mode.")
            sys.exit(1)

        session = requests.Session()

        class RequestsClient:
            def get(self, path, **kwargs):
                return session.get(path, timeout=30, **kwargs)

            def post(self, path, **kwargs):
                return session.post(path, timeout=30, **kwargs)

            def put(self, path, **kwargs):
                return session.put(path, timeout=30, **kwargs)

            def patch(self, path, **kwargs):
                return session.patch(path, timeout=30, **kwargs)

        try:
            requests.get(f"{base_url}/health", timeout=5)
        except Exception as exc:
            print(f"Cannot reach {base_url} — start the app first (`python app.py`) or use --local.")
            print(f"Error: {exc}")
            sys.exit(1)

        ok = run_demo(RequestsClient(), label="HTTP", base_url=base_url)

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
