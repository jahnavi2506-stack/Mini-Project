import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_INSECURE_SECRET_KEYS = {
    "dev-secret-key-change-me",
    "change-me-in-production",
    "changeme",
    "secret",
}


def normalize_postgres_url(url: str) -> str:
    """Make hosted Postgres DSNs usable by SQLAlchemy and psycopg2.

    Render and some Neon strings use postgres://, which SQLAlchemy rejects.
    channel_binding is removed because older libpq builds refuse the option.
    sslmode=require is added only for Neon hosts that omitted it. Local
    Postgres URLs are left without SSL so Docker Compose keeps working.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if not (url.startswith("postgresql://") or url.startswith("postgresql+")):
        return url

    parts = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() != "channel_binding"
    ]
    host = (parts.hostname or "").lower()
    if host.endswith(".neon.tech") and not any(key.lower() == "sslmode" for key, _ in query):
        query.append(("sslmode", "require"))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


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
        return normalize_postgres_url(url)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.as_posix()}"


def sqlalchemy_engine_options(url: str) -> dict:
    """Recycle idle Postgres connections. Neon closes them after a few minutes."""
    if url.startswith("postgresql"):
        return {"pool_pre_ping": True, "pool_recycle": 300}
    return {}


def production_secret_is_usable(secret: str | None) -> bool:
    if not secret:
        return False
    if secret.strip().lower() in _INSECURE_SECRET_KEYS:
        return False
    return len(secret) >= 32


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = resolve_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_ENGINE_OPTIONS = sqlalchemy_engine_options(SQLALCHEMY_DATABASE_URI)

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
    SECRET_KEY = os.environ.get("SECRET_KEY")


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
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
