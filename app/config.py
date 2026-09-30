import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def resolve_database_url(url: str | None, base_dir: Path = BASE_DIR) -> str:
    """Normalize SQLite URLs so relative paths always resolve from the project root."""
    if not url:
        db_path = (base_dir / "instance" / "finance.db").resolve()
    elif url.startswith("sqlite:///:memory:"):
        return url
    elif url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///") :]
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = base_dir / db_path
        db_path = db_path.resolve()
    else:
        return url

    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.as_posix()}"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = resolve_database_url(os.environ.get("DATABASE_URL"))

    PLAID_CLIENT_ID = os.environ.get("PLAID_CLIENT_ID", "")
    PLAID_SECRET = os.environ.get("PLAID_SECRET", "")
    PLAID_ENV = os.environ.get("PLAID_ENV", "sandbox")

    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

    SMTP_HOST = os.environ.get("SMTP_HOST")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD")
    FROM_EMAIL = os.environ.get("FROM_EMAIL") or os.environ.get("SMTP_USER")

    EMAILJS_PUBLIC_KEY = os.environ.get("EMAILJS_PUBLIC_KEY", "")
    EMAILJS_SERVICE_ID = os.environ.get("EMAILJS_SERVICE_ID", "")
    EMAILJS_TEMPLATE_ID = os.environ.get("EMAILJS_TEMPLATE_ID", "")

    ML_MODELS_DIR = BASE_DIR / "ml" / "models"
    DATA_DIR = BASE_DIR / "data"
    TRANSACTIONS_DISPLAY_LIMIT = 50

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    GEMINI_API_KEY = ""
    PLAID_CLIENT_ID = ""
    PLAID_SECRET = ""


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
