import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def normalize_database_url(database_url: str | None) -> str:
    if not database_url:
        return f"sqlite:///{BASE_DIR / 'wedding_gift_v2_dev.db'}"
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


class Config:
    """Application configuration.

    Local development falls back to SQLite so the project can run immediately.
    Production should set DATABASE_URL to a Postgres connection string, for
    example a Neon URL using the postgresql+psycopg driver.
    """

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-before-deploy")
    SQLALCHEMY_DATABASE_URI = normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Legacy helper for early local work. Prefer `flask --app app db upgrade`.
    AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "0") == "1"
