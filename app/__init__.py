import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_login import LoginManager

from app.config import config_by_name
from app.extensions import db, migrate, login_manager, limiter
from app.models import User

load_dotenv()


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.environ.get("FLASK_ENV", "development")
    config_class = config_by_name.get(config_name, config_by_name["development"])

    app = Flask(
        __name__,
        template_folder=str(Path(__file__).resolve().parent.parent / "templates"),
        static_folder=str(Path(__file__).resolve().parent.parent / "static"),
    )
    app.config.from_object(config_class)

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


def bootstrap_database(app: Flask) -> None:
    with app.app_context():
        db.create_all()
        if app.config.get("TESTING"):
            return
        try:
            from app.services.import_service import import_csv_data

            import_csv_data(str(app.config["DATA_DIR"]))
        except Exception as exc:
            app.logger.warning("CSV import skipped: %s", exc)
