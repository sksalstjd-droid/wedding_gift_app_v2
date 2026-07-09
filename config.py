import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_SECRET_KEY = "dev-secret-key-change-before-deploy"
APP_ENV = os.getenv("APP_ENV", "development")
IS_PRODUCTION = APP_ENV.lower() in {"production", "prod"}


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def normalize_database_url(database_url: str | None) -> str:
    if not database_url:
        return f"sqlite:///{BASE_DIR / 'wedding_gift_v2_dev.db'}"
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def validate_production_config(secret_key: str, database_url: str | None) -> None:
    if not IS_PRODUCTION:
        return
    if not secret_key or secret_key == DEFAULT_SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be set in production.")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set in production.")


SECRET_KEY = os.getenv("SECRET_KEY", DEFAULT_SECRET_KEY)
RAW_DATABASE_URL = os.getenv("DATABASE_URL")
validate_production_config(SECRET_KEY, RAW_DATABASE_URL)


class Config:
    """Application configuration.

    Local development falls back to SQLite so the project can run immediately.
    Production should set DATABASE_URL to a Postgres connection string, for
    example a Neon URL using the postgresql+psycopg driver.
    """

    APP_ENV = APP_ENV
    IS_PRODUCTION = IS_PRODUCTION
    SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = normalize_database_url(RAW_DATABASE_URL)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Render/Neon can close idle DB connections while SQLAlchemy still has them
    # in the pool. Pre-ping replaces stale connections before reuse, and recycle
    # reduces how long old connections are kept around.
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", default=IS_PRODUCTION)

    ENABLE_PROXY_FIX = env_bool("ENABLE_PROXY_FIX", default=False)
    PROXY_FIX_X_FOR = int(os.getenv("PROXY_FIX_X_FOR", "1"))
    PROXY_FIX_X_PROTO = int(os.getenv("PROXY_FIX_X_PROTO", "1"))
    PROXY_FIX_X_HOST = int(os.getenv("PROXY_FIX_X_HOST", "1"))

    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = env_bool("RATELIMIT_HEADERS_ENABLED", default=True)

    # Legacy helper for early local work. Prefer `flask --app app db upgrade`.
    AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "0") == "1"
