import pytest

from app import create_app
from app.auth import reset_failures
from app.extensions import db


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test",
        "APP_PASSWORD": "hunter2",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
    })
    with app.app_context():
        db.create_all()
    reset_failures()
    yield app
    reset_failures()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in(client):
    client.post("/login", data={"password": "hunter2"})
    return client
