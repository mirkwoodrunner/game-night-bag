import os

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import load_config
from .extensions import db, migrate


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.update(load_config())
    if overrides:
        app.config.update(overrides)
    os.makedirs(app.instance_path, exist_ok=True)

    # Render terminates HTTPS at its proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    db.init_app(app)
    migrate.init_app(app, db)
    from . import models  # noqa: F401  register models for migrations

    from .auth import bp as auth_bp, require_login
    from .bag_views import bp as bag_bp
    from .deck_views import bp as decks_bp
    from .game_views import bp as games_bp
    from .import_api import bp as import_bp
    from .sync_views import bp as sync_bp
    from .views import bp as views_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(bag_bp)
    app.register_blueprint(decks_bp)
    app.register_blueprint(games_bp)
    app.register_blueprint(import_bp)
    app.register_blueprint(sync_bp)
    app.before_request(require_login)

    @app.get("/healthz")
    def healthz():
        return "ok", 200

    return app
