"""Endpoints the Moxfield bookmarklet posts to. Protected by IMPORT_KEY, not the login session."""
import hmac
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func

from .decks import relookup, replace_cards
from .extensions import db
from .importers.moxfield import MoxfieldFormatError, decklist_text, parse_deck, parse_search_items
from .models import Deck
from .scryfall import ScryfallError

bp = Blueprint("import_api", __name__, url_prefix="/api/import/moxfield")
ALLOWED_ORIGINS = {"https://moxfield.com", "https://www.moxfield.com"}


@bp.after_request
def cors(response):
    origin = request.headers.get("Origin")
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Import-Key"
        response.headers["Access-Control-Max-Age"] = "600"
    response.headers["Vary"] = "Origin"
    return response


@bp.before_request
def check_key():
    if request.method == "OPTIONS":
        return "", 204
    expected = current_app.config["IMPORT_KEY"]
    if not expected:
        return jsonify(error="Import is turned off. Set IMPORT_KEY on the server."), 503
    given = request.headers.get("X-Import-Key", "")
    if not hmac.compare_digest(given.encode(), expected.encode()):
        return jsonify(error="Wrong import key. Get a fresh bookmarklet from the Sync page."), 401
    if request.get_json(silent=True) is None:
        return jsonify(error="Expected a JSON body."), 400
    return None


def _as_utc(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite drops the timezone


@bp.post("/ping")
def ping():
    return jsonify(ok=True)


@bp.post("/check")
def check():
    """Given the deck list pages, say which Commander decks need fetching."""
    try:
        summaries = parse_search_items(request.get_json().get("items"))
    except MoxfieldFormatError as e:
        return jsonify(error=str(e)), 422
    by_id = {d.moxfield_id: d for d in Deck.query.filter(Deck.moxfield_id.is_not(None))}
    fetch, unchanged = [], []
    for s in summaries:
        deck = by_id.get(s.public_id)
        if deck and _as_utc(deck.moxfield_updated_at) == s.updated_at:
            unchanged.append(s.public_id)
        else:
            fetch.append(s.public_id)
    return jsonify(all=[s.public_id for s in summaries], fetch=fetch, unchanged=unchanged)


@bp.post("/deck")
def import_deck():
    """Upsert one deck from /v3/decks/all/{publicId}."""
    try:
        mox = parse_deck(request.get_json())
    except MoxfieldFormatError as e:
        return jsonify(error=str(e)), 422

    deck = Deck.query.filter_by(moxfield_id=mox.public_id).first()
    status = "updated"
    if deck is None:
        # Link a deck that was pasted before syncing, instead of making a duplicate.
        deck = Deck.query.filter(Deck.moxfield_id.is_(None), func.lower(Deck.name) == mox.name.lower()).first()
        status = "linked" if deck else "added"
    if deck is None:
        deck = Deck(name=mox.name)
        db.session.add(deck)

    now = datetime.now(timezone.utc)
    deck.name = mox.name
    deck.moxfield_id = mox.public_id
    deck.moxfield_url = mox.url
    deck.moxfield_updated_at = mox.updated_at
    deck.moxfield_missing_at = None
    deck.last_synced_at = now
    deck.decklist_text = decklist_text(mox.parsed)
    db.session.flush()
    replace_cards(deck, mox.parsed)

    warning = None
    unresolved = []
    try:
        unresolved = relookup(deck)
    except ScryfallError as e:
        warning = f"Cards saved, token lookup failed. {e}"
    db.session.commit()
    return jsonify(status=status, deck_id=deck.id, name=deck.name, unresolved=unresolved, warning=warning)


@bp.post("/finish")
def finish():
    """Flag synced decks that are no longer public Commander decks. Never deletes."""
    seen = request.get_json().get("seen")
    if not isinstance(seen, list) or not seen:
        return jsonify(error="No decks were seen, so nothing was flagged. Check the Moxfield username."), 400
    seen = set(seen)
    now = datetime.now(timezone.utc)
    missing = []
    for deck in Deck.query.filter(Deck.moxfield_id.is_not(None)):
        if deck.moxfield_id in seen:
            deck.moxfield_missing_at = None
        else:
            deck.moxfield_missing_at = deck.moxfield_missing_at or now
            missing.append(deck.name)
    db.session.commit()
    return jsonify(missing=sorted(missing))
