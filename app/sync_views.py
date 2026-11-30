from urllib.parse import quote

from flask import Blueprint, current_app, render_template, request
from sqlalchemy import func

from .importers.moxfield import USERNAME
from .models import Deck

bp = Blueprint("sync", __name__)


def bookmarklet_code(app_origin, import_key):
    js = render_template("sync/bookmarklet.js", app_origin=app_origin, import_key=import_key, username=USERNAME)
    return "javascript:" + quote(js, safe="")


@bp.get("/sync")
def index():
    key = current_app.config["IMPORT_KEY"]
    origin = request.host_url.rstrip("/")
    href = bookmarklet_code(origin, key) if key else None
    synced = Deck.query.filter(Deck.moxfield_id.is_not(None)).order_by(Deck.last_synced_at.desc()).all()
    missing = [d for d in synced if d.moxfield_missing_at]
    all_decks = [{"id": d.id, "name": d.name} for d in Deck.query.order_by(func.lower(Deck.name))]
    return render_template("sync/index.html", href=href, synced=synced, missing=missing, username=USERNAME,
                           all_decks=all_decks)
