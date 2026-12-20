import calendar
import smtplib
from datetime import datetime, date
from email.message import EmailMessage

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models import FinancialGoal, User
from app.services.budget_service import BudgetService
from app.services.chart_service import ChartService, month_start, parse_month
from app.services.financial_data_service import FinancialDataService
from app.services.forecast_service import ForecastService
from app.services.notification_service import NotificationService
from app.services.pipeline_service import PipelineService
from app.services.transaction_service import TransactionService
from app.utils.security import hash_password, verify_password

main_bp = Blueprint("main", __name__)

SCOPE_OPTIONS = [
    ("this_month", "This month only"),
    ("3months", "Last 3 months"),
    ("6months", "Last 6 months"),
    ("all", "All time"),
]


def _send_registration_email(to_email: str, username: str) -> None:
    cfg = current_app.config
    if not all([to_email, cfg.get("SMTP_HOST"), cfg.get("SMTP_USER"), cfg.get("SMTP_PASSWORD"), cfg.get("FROM_EMAIL")]):
        return
    msg = EmailMessage()
    msg["Subject"] = "Registration successful - IntelliBank"
    msg["From"] = cfg["FROM_EMAIL"]
    msg["To"] = to_email
    msg.set_content(f"Hi {username},\n\nYour IntelliBank registration was successful.\n")
    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"]) as server:
            server.starttls()
            server.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            server.send_message(msg)
    except Exception:
        pass


def _get_user_by_username(username: str):
    return User.query.filter_by(username=username).first()


def _require_user(username: str):
    user = _get_user_by_username(username)
    if not user:
        flash("User not found.", "warning")
        return None, redirect(url_for("main.index"))
    if current_user.is_authenticated and current_user.id != user.id:
        flash("You can only access your own dashboard.", "warning")
        return None, redirect(url_for("main.dashboard", username=current_user.username))
    if not current_user.is_authenticated:
        flash("Please log in to continue.", "warning")
        return None, redirect(url_for("main.login", email=user.email))
    return user, None


@main_bp.route("/")
def index():
    return render_template("index.html")


@main_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = (request.form.get("password") or "").strip()
        user = User.query.filter_by(email=email).first()
        if user and verify_password(password, user.password_hash):
            login_user(user)
            flash("Welcome back!", "success")
            return redirect(url_for("main.dashboard", username=user.username))
        flash("Invalid email or password.", "warning")
    return render_template("login.html", prefill_email=request.args.get("email", ""))


@main_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.", "info")
    return redirect(url_for("main.index"))


@main_bp.route("/enter", methods=["GET", "POST"])
def enter():
    if request.method == "GET":
        return render_template("enter_email.html")
    email = (request.form.get("email") or "").strip().lower()
    if not email:
        flash("Please enter your email.", "warning")
        return redirect(url_for("main.enter"))
    user = User.query.filter_by(email=email).first()
    if user:
        flash("Account found. Please log in with your password.", "info")
        return redirect(url_for("main.login", email=email))
    return redirect(url_for("main.register", email=email))


@main_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("user_id") or request.form.get("username") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = (request.form.get("password") or "ChangeMe123!").strip()
        monthly_income = float(request.form.get("monthly_income") or 0.0)
        savings_goal = float(request.form.get("savings_goal") or 0.0)
        if not email or not username:
            flash("Email and user ID are required.", "warning")
            return redirect(url_for("main.register", email=email))
        if len(password) < 8:
            flash("Password must be at least 8 characters.", "warning")
            return redirect(url_for("main.register", email=email))
        if User.query.filter((User.email == email) | (User.username == username)).first():
            user = User.query.filter_by(email=email).first()
            flash("Account already exists. Please log in.", "info")
            return redirect(url_for("main.login", email=user.email))
        user = User(
            email=email,
            username=username,
            password_hash=hash_password(password),
            name=username,
            monthly_income=monthly_income,
            savings_goal=savings_goal,
        )
        db.session.add(user)
        db.session.commit()
        _send_registration_email(email, username)
        login_user(user)
        flash("Registration successful.", "success")
        return redirect(url_for("main.dashboard", username=username))
    return render_template("register.html", prefill_email=request.args.get("email", ""))


def _seed_sample_transactions(user: User, limit: int = 50) -> int:
    if TransactionService.list_for_user(user, limit=1):
        return 0
    sample_path = current_app.config["DATA_DIR"] / "sample_transactions.csv"
    if not sample_path.exists():
        return 0
    import csv

    inserted = 0
    with open(sample_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if inserted >= limit:
                break
            try:
                amount = float(row.get("amount") or 0.0)
            except ValueError:
                amount = 0.0
            ts_raw = (row.get("timestamp") or "").strip()
            try:
                tx_date = datetime.strptime(ts_raw, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                tx_date = datetime.now()
            TransactionService.create(
                user,
                amount=abs(amount),
                description=(row.get("description") or "").strip() or "Sample transaction",
                category=(row.get("category") or "").strip(),
                merchant=(row.get("merchant") or "").strip(),
                kind="income" if amount >= 0 else "expense",
                transaction_date=tx_date,
                source="sample",
            )
            inserted += 1
    return inserted


@main_bp.route("/load_sample_data")
@login_required
def load_sample_data():
    """Load sample transactions for the signed-in user.

    This route must not create the shared demo account or replace the
    current session with that account.
    """
    user = current_user
    try:
        _seed_sample_transactions(user)
        txs = TransactionService.as_dataclass(user)
        if len(txs) >= 2:
            pipeline = PipelineService.get_pipeline(user)
            pipeline.train(user_id=user.username)
        return render_template(
            "sample_data_loaded.html",
            user_id=user.username,
            transaction_count=len(txs),
            user_profile=user,
            import_stats={"transactions": len(txs)},
        )
    except Exception as exc:
        return render_template(
            "error.html",
            message=f"Error loading sample data: {exc}",
            user_id=user.username,
        )


@main_bp.route("/dashboard/<username>")
def dashboard(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp

    month_param = request.args.get("month", "").strip()
    scope_param = request.args.get("scope", "6months").strip().lower()
    if scope_param not in [s[0] for s in SCOPE_OPTIONS]:
        scope_param = "6months"

    txs = TransactionService.as_dataclass(user)
    focus_month = parse_month(month_param) or ChartService.latest_transaction_month(txs) or month_start(datetime.now().date())
    available_months = ChartService.available_months(txs, 12)
    if not month_param and available_months:
        focus_month = parse_month(available_months[0][0]) or focus_month

    budgets = BudgetService.get_user_budgets(user)
    budget_summary = BudgetService.budget_summary(user, txs, focus_month)
    pipeline = PipelineService.get_pipeline(user)
    is_trained = getattr(pipeline, "_is_trained", False)

    insights = None
    if is_trained and txs:
        try:
            insights = pipeline.get_personalized_insights(user_id=user.username)
        except Exception:
            insights = None

    notifications = []
    upcoming_predictions = []
    anomaly_alerts = []
    if is_trained and len(txs) >= 2:
        try:
            if getattr(pipeline.anomaly_detector, "_is_fitted", False):
                anomaly_alerts = [
                    {
                        "amount": a.transaction.amount,
                        "description": a.transaction.description,
                        "score": a.anomaly_score,
                        "reason": a.reason,
                    }
                    for a in pipeline.anomaly_detector.detect_anomalies(txs[-20:])
                ]
            notifications = NotificationService.generate_notifications(
                user,
                txs,
                user.monthly_income,
                budgets=budgets,
                anomaly_alerts=anomaly_alerts,
            )
            upcoming_patterns = pipeline.notification_engine.pattern_miner.find_upcoming_patterns(txs, lookahead_days=30)
            for pattern in upcoming_patterns:
                next_expected = pattern.get("next_expected")
                upcoming_predictions.append(
                    {
                        "category": pattern["category"],
                        "merchant": pattern["merchant"],
                        "amount": pattern["amount"],
                        "next_expected": next_expected.strftime("%Y-%m-%d") if next_expected else "Unknown",
                        "days_until": pattern.get("days_until", 0),
                        "pattern_type": pattern.get("pattern_type", "recurring"),
                    }
                )
        except Exception:
            pass

    finance_score = NotificationService.finance_score(
        txs,
        user.monthly_income,
        budgets,
        anomaly_count=len(anomaly_alerts),
    )
    chart_data = ChartService.chart_data_for_user(txs, focus_month=focus_month, scope=scope_param)
    summary = FinancialDataService.monthly_summary(txs, user.monthly_income)
    forecast = ForecastService.cashflow_forecast(txs, user.monthly_income)
    goals = FinancialDataService.goals_summary(user)
    db_rows = TransactionService.list_for_user(user, limit=current_app.config["TRANSACTIONS_DISPLAY_LIMIT"])

    class RowView:
        def __init__(self, row):
            self.id = row.id
            self.timestamp = row.transaction_date
            self.amount = row.amount
            self.description = row.description
            self.category = row.category
            self.merchant = row.merchant

    transactions_display = [RowView(r) for r in db_rows]

    return render_template(
        "dashboard.html",
        user_id=user.username,
        user=user,
        transactions=txs,
        transactions_display=transactions_display,
        user_profile=user,
        is_trained=is_trained,
        insights=insights,
        notifications=notifications,
        upcoming_predictions=upcoming_predictions,
        transaction_count=len(txs),
        budgets=budgets,
        category_spending=BudgetService.calculate_category_spending(txs, month=focus_month),
        budget_summary=budget_summary,
        finance_score=finance_score,
        available_months=available_months,
        selected_month=focus_month.strftime("%Y-%m"),
        selected_scope=scope_param,
        scope_options=SCOPE_OPTIONS,
        chart_data=chart_data,
        focus_month_label=f"{calendar.month_abbr[focus_month.month]} {focus_month.year}",
        summary=summary,
        forecast=forecast,
        goals=goals,
        ledger_balance=TransactionService.ledger_balance(user),
        config=current_app.config,
    )


@main_bp.route("/add_transaction/<username>", methods=["GET", "POST"])
def add_transaction(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    if request.method == "POST":
        try:
            raw_kind = (request.form.get("kind") or "").strip().lower()
            TransactionService.create(
                user,
                amount=float(request.form.get("amount") or 0),
                description=(request.form.get("description") or "").strip(),
                category=(request.form.get("category") or "").strip(),
                merchant=(request.form.get("merchant") or "").strip(),
                kind=raw_kind or "expense",
                transaction_date=TransactionService.parse_transaction_date(request.form.get("transaction_date")),
                kind_explicit=bool(raw_kind),
            )
        except ValueError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("main.add_transaction", username=username))
        flash("Transaction added.", "success")
        return redirect(url_for("main.dashboard", username=user.username))
    return render_template("add_transaction.html", user_id=user.username, transaction=None)


@main_bp.route("/edit_transaction/<username>/<int:tx_id>", methods=["GET", "POST"])
def edit_transaction(username, tx_id):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    row = TransactionService.get_for_user(user, tx_id)
    if row is None:
        flash("Transaction not found.", "warning")
        return redirect(url_for("main.dashboard", username=user.username))
    if request.method == "POST":
        try:
            raw_kind = (request.form.get("kind") or "").strip().lower()
            TransactionService.update(
                user,
                tx_id,
                amount=float(request.form.get("amount") or 0),
                description=(request.form.get("description") or "").strip(),
                category=(request.form.get("category") or "").strip(),
                merchant=(request.form.get("merchant") or "").strip(),
                kind=raw_kind or "expense",
                transaction_date=TransactionService.parse_transaction_date(request.form.get("transaction_date")),
                kind_explicit=bool(raw_kind),
            )
        except ValueError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("main.edit_transaction", username=username, tx_id=tx_id))
        flash("Transaction updated.", "success")
        return redirect(url_for("main.dashboard", username=user.username))
    return render_template("add_transaction.html", user_id=user.username, transaction=row)


@main_bp.route("/delete_transaction/<username>/<int:tx_id>", methods=["POST"])
def delete_transaction(username, tx_id):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    if not TransactionService.delete(user, tx_id):
        flash("Transaction not found.", "warning")
    else:
        flash("Transaction deleted.", "success")
    return redirect(url_for("main.dashboard", username=user.username))


@main_bp.route("/train/<username>")
def train(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    pipeline = PipelineService.get_pipeline(user)
    txs = TransactionService.as_dataclass(user)
    if not txs:
        return render_template("error.html", message="Need at least 1 transaction to train.", user_id=username)
    try:
        status = pipeline.train(user_id=user.username)
        return render_template("train_success.html", user_id=username, training_status=status)
    except Exception as exc:
        return render_template("error.html", message=f"Training failed: {exc}", user_id=username)


@main_bp.route("/insights/<username>")
def insights(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    pipeline = PipelineService.get_pipeline(user)
    txs = TransactionService.as_dataclass(user)
    if not pipeline._is_trained and len(txs) >= 2:
        pipeline.train(user_id=user.username)
    if not pipeline._is_trained:
        return render_template("error.html", message="Please train models first.", user_id=username)
    try:
        insights_data = pipeline.get_personalized_insights(user_id=user.username)
        return render_template("insights.html", user_id=username, insights=insights_data)
    except Exception as exc:
        return render_template("error.html", message=f"Error generating insights: {exc}", user_id=username)


@main_bp.route("/api/financial_insights/<username>")
def api_financial_insights(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    txs = TransactionService.as_dataclass(user)
    scope = request.args.get("scope", "6months")
    focus_month = parse_month(request.args.get("month", "")) or ChartService.latest_transaction_month(txs)
    charts = ChartService.chart_data_for_user(txs, focus_month=focus_month, scope=scope)
    from flask import jsonify

    return jsonify({"ok": True, "user_id": username, "charts": charts})


@main_bp.route("/api/dashboard_snapshot/<username>")
def api_dashboard_snapshot(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    from flask import jsonify

    txs = TransactionService.as_dataclass(user)
    scope = request.args.get("scope", "6months")
    focus_month = parse_month(request.args.get("month", "")) or ChartService.latest_transaction_month(txs)
    charts = ChartService.chart_data_for_user(txs, focus_month=focus_month, scope=scope)
    pipeline = PipelineService.get_pipeline(user)
    return jsonify(
        {
            "ok": True,
            "user_id": username,
            "transaction_count": len(txs),
            "is_trained": bool(getattr(pipeline, "_is_trained", False)),
            "charts": charts,
            "current_balance": TransactionService.ledger_balance(user),
            "summary": FinancialDataService.monthly_summary(txs, user.monthly_income),
            "recent_transactions": [TransactionService.to_payload(r) for r in TransactionService.list_for_user(user)],
        }
    )


@main_bp.route("/api/transactions/<username>", methods=["POST"])
def api_add_transaction(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    from flask import jsonify

    payload = request.get_json(silent=True) or request.form or {}
    try:
        raw_kind = (payload.get("kind") or "").strip().lower()
        raw_date = payload.get("transaction_date") or payload.get("date")
        TransactionService.create(
            user,
            amount=float(payload.get("amount", 0)),
            description=(payload.get("description") or "").strip(),
            category=(payload.get("category") or "").strip(),
            merchant=(payload.get("merchant") or "").strip(),
            kind=raw_kind or "expense",
            transaction_date=TransactionService.parse_transaction_date(raw_date),
            kind_explicit=bool(raw_kind),
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return api_dashboard_snapshot(username)


@main_bp.route("/api/budgets/<username>", methods=["GET", "POST"])
def api_budgets(username):
    user, redirect_resp = _require_user(username)
    if redirect_resp:
        return redirect_resp
    from flask import jsonify

    if request.method == "GET":
        return jsonify({"ok": True, "user_id": username, "budgets": BudgetService.get_user_budgets(user)})
    payload = request.get_json(silent=True) or {}
    budgets = payload.get("budgets")
    if not isinstance(budgets, dict):
        return jsonify({"ok": False, "error": "Expected budgets object"}), 400
    saved = BudgetService.set_user_budgets(user, budgets)
    return jsonify({"ok": True, "user_id": username, "budgets": saved})


@main_bp.route("/update-budgets", methods=["POST"])
def update_budgets():
    from flask import jsonify

    if not current_user.is_authenticated:
        return jsonify({"ok": False, "error": "Authentication required"}), 401
    payload = request.get_json(silent=True) or {}
    budgets = payload.get("budgets")
    if not isinstance(budgets, dict):
        return jsonify({"ok": False, "error": "Expected budgets object"}), 400
    saved = BudgetService.set_user_budgets(current_user, budgets)
    return jsonify({"ok": True, "user_id": current_user.username, "budgets": saved})
