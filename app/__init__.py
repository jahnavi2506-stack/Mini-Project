import logging
import os
from pathlib import Path

from flask import Flask, jsonify
from flask_login import LoginManager

from app.config import config_by_name, production_secret_is_usable
from app.extensions import db, migrate, login_manager, limiter
from app.models import User


def _resolve_config_name(config_name: str | None) -> str:
    if config_name:
        return config_name
    selected = os.environ.get("FLASK_ENV")
    if selected:
        return selected
    # Render injects RENDER=true. Without this, a forgotten FLASK_ENV
    # would boot the public site in development mode.
    if os.environ.get("RENDER", "").lower() == "true":
        return "production"
    return "development"


def _env_flag(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _secure_cookies_enabled() -> bool:
    explicit = _env_flag("SESSION_COOKIE_SECURE")
    if explicit is not None:
        return explicit
    # Render terminates TLS. Local Docker Compose is plain HTTP on port 8000,
    # so secure cookies stay off unless that process is actually behind HTTPS.
    return os.environ.get("RENDER", "").lower() == "true"


def _trust_proxy() -> bool:
    explicit = _env_flag("TRUST_PROXY")
    if explicit is not None:
        return explicit
    return os.environ.get("RENDER", "").lower() == "true"


def create_app(config_name: str | None = None) -> Flask:
    config_name = _resolve_config_name(config_name)
    config_class = config_by_name.get(config_name, config_by_name["development"])

    app = Flask(
        __name__,
        template_folder=str(Path(__file__).resolve().parent.parent / "templates"),
        static_folder=str(Path(__file__).resolve().parent.parent / "static"),
    )
    app.config.from_object(config_class)

    if config_name == "production":
        if not production_secret_is_usable(app.config.get("SECRET_KEY")):
            raise RuntimeError(
                "SECRET_KEY must be set to a unique random value of at least 32 characters in production."
            )
        secure_cookies = _secure_cookies_enabled()
        app.config["SESSION_COOKIE_SECURE"] = secure_cookies
        app.config["REMEMBER_COOKIE_SECURE"] = secure_cookies
        app.config["REMEMBER_COOKIE_HTTPONLY"] = True
        if secure_cookies:
            app.config["PREFERRED_URL_SCHEME"] = "https"
        if _trust_proxy():
            from werkzeug.middleware.proxy_fix import ProxyFix

            app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.config["DATA_DIR"], exist_ok=True)
    os.makedirs(app.config["ML_MODELS_DIR"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    limiter.init_app(app)

    login_manager.login_view = "main.login"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        if request_wants_json():
            return jsonify({"ok": False, "error": "Authentication required"}), 401
        from flask import redirect, url_for

        return redirect(url_for("main.login"))

    from app.routes.health import health_bp
    from app.routes.main import main_bp
    from app.routes.api_auth import auth_bp
    from app.routes.api_finance import transactions_bp, budgets_bp, insights_bp, goals_bp, alerts_bp
    from app.routes.api_plaid import plaid_bp
    from app.routes.api_ml import ml_bp
    from app.routes.api_ai import ai_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(insights_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(plaid_bp)
    app.register_blueprint(ml_bp)
    app.register_blueprint(ai_bp)

    import builtins

    app.jinja_env.globals.update(
        abs=builtins.abs,
        isinstance=builtins.isinstance,
        list=builtins.list,
        dict=builtins.dict,
        str=builtins.str,
    )

    configure_logging(app)
    bootstrap_database(app)
    return app


def request_wants_json() -> bool:
    from flask import request

    return request.path.startswith("/api/")


def configure_logging(app: Flask) -> None:
    logging.basicConfig(level=logging.INFO if not app.debug else logging.DEBUG)


def _should_seed_csv() -> bool:
    """Demo CSV import stays on for local and Docker runs.

    Render restarts would otherwise recreate sample users and overwrite
    budget rows in the live database. Set SEED_CSV_ON_STARTUP=true to force it.
    """
    explicit = _env_flag("SEED_CSV_ON_STARTUP")
    if explicit is not None:
        return explicit
    return os.environ.get("RENDER", "").lower() != "true"


def bootstrap_database(app: Flask) -> None:
    with app.app_context():
        db.create_all()
        if app.config.get("TESTING"):
            return
        if not _should_seed_csv():
            app.logger.info("CSV seed import skipped so existing database rows are left unchanged")
            return
        try:
            from app.services.import_service import import_csv_data

            import_csv_data(str(app.config["DATA_DIR"]))
        except Exception as exc:
            app.logger.warning("CSV import skipped: %s", exc)
