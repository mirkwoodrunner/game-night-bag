import pytest

from app.config import SQLITE_URL, load_config, normalize_database_url


@pytest.mark.parametrize("given, expected", [
    ("postgres://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
    ("postgresql://u:p@h-pooler/db", "postgresql+psycopg://u:p@h-pooler/db"),
    ("postgresql+psycopg://u@h/db", "postgresql+psycopg://u@h/db"),
    ("sqlite:///x.db", "sqlite:///x.db"),
])
def test_normalize_database_url(given, expected):
    assert normalize_database_url(given) == expected


def test_sqlite_when_database_url_unset(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    assert load_config()["SQLALCHEMY_DATABASE_URI"] == SQLITE_URL


def test_postgres_engine_options(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/db")
    opts = load_config()["SQLALCHEMY_ENGINE_OPTIONS"]
    assert opts["pool_pre_ping"] is True
    assert opts["connect_args"] == {"prepare_threshold": None}


def test_secret_key_required_on_render(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        load_config()


def test_secure_cookie_on_render(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("SECRET_KEY", "x")
    assert load_config()["SESSION_COOKIE_SECURE"] is True
