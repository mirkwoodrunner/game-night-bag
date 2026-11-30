import os
import secrets

SQLITE_URL = "sqlite:///local.db"  # Flask-SQLAlchemy puts relative SQLite paths in instance/


def normalize_database_url(url):
    """Point Postgres URLs at the psycopg v3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def load_config():
    on_render = bool(os.environ.get("RENDER"))
    url = os.environ.get("DATABASE_URL")
    db_url = normalize_database_url(url) if url else SQLITE_URL

    secret = os.environ.get("SECRET_KEY")
    if not secret:
        if on_render:
            raise RuntimeError("SECRET_KEY must be set in production.")
        secret = secrets.token_urlsafe(32)  # dev only, logins reset on restart

    engine_options = {"pool_pre_ping": True}
    if db_url.startswith("postgresql"):
        # Neon suspends idle computes and its pooler drops idle connections.
        engine_options["pool_recycle"] = 300
        # Skip server-side prepared statements so the transaction-mode pooler never sees them.
        engine_options["connect_args"] = {"prepare_threshold": None}

    return {
        "SECRET_KEY": secret,
        "SQLALCHEMY_DATABASE_URI": db_url,
        "SQLALCHEMY_ENGINE_OPTIONS": engine_options,
        "APP_PASSWORD": os.environ.get("APP_PASSWORD", ""),
        "SCRYFALL_CONTACT": os.environ.get("SCRYFALL_CONTACT", ""),
        "IMPORT_KEY": os.environ.get("IMPORT_KEY", ""),
        "SESSION_COOKIE_SECURE": on_render,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": 60 * 60 * 24 * 30,
    }
