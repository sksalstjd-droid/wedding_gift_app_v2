import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    """Application configuration.

    Local development falls back to SQLite so the project can run immediately.
    Production should set DATABASE_URL to a Postgres connection string, for
    example a Neon URL using the postgresql+psycopg driver.
    """

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-before-deploy")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'wedding_gift_v2_dev.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # If this is set to "1", app startup creates tables for early local work.
    # For production, use a proper migration flow later.
    AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "1") == "1"
