from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
# render_as_batch lets Alembic alter columns on SQLite, which can't ALTER in place.
migrate = Migrate(render_as_batch=True)
