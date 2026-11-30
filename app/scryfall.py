"""Scryfall lookups, cached in Card and Token. Rules are in CLAUDE.md and docs/DECISIONS.md."""
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from flask import current_app

from .extensions import db
from .models import Card, Token
from .names import front_face, lookup_key

BASE_URL = "https://api.scryfall.com"
BATCH_SIZE = 75
MIN_INTERVAL = 0.1
CACHE_DAYS = 30
MAX_TOKEN_DEPTH = 3  # how many levels of "token makes token" to follow
HELPER_NAMES = {"The Monarch", "Day // Night", "Experience"}
COLOR_WORDS = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}

_last_request = 0.0


class ScryfallError(Exception):
    pass


class ScryfallClient:
    def __init__(self, contact, session=None, sleep=time.sleep, clock=time.monotonic):
        self.headers = {"User-Agent": f"GameNightBag/0.1 ({contact})", "Accept": "application/json"}
        self.session = session or requests.Session()
        self.sleep = sleep
        self.clock = clock

    def _throttle(self):
        global _last_request
        wait = MIN_INTERVAL - (self.clock() - _last_request)
        if wait > 0:
            self.sleep(wait)
        _last_request = self.clock()

    def collection(self, identifiers):
        """POST /cards/collection in batches of 75. Returns (cards, not_found)."""
        cards, not_found = [], []
        for i in range(0, len(identifiers), BATCH_SIZE):
            self._throttle()
            try:
                r = self.session.post(f"{BASE_URL}/cards/collection", headers=self.headers,
                                      json={"identifiers": identifiers[i:i + BATCH_SIZE]}, timeout=30)
            except requests.RequestException as e:
                raise ScryfallError(f"Could not reach Scryfall: {e}") from e
            if r.status_code != 200:
                raise ScryfallError(f"Scryfall returned {r.status_code} for a card lookup.")
            body = r.json()
            cards.extend(body.get("data", []))
            not_found.extend(body.get("not_found", []))
        return cards, not_found

    def search_tokens(self, name):
        """Every token, emblem or helper card with exactly this name."""
        self._throttle()
        try:
            r = self.session.get(f"{BASE_URL}/cards/search", headers=self.headers, timeout=30,
                                 params={"q": f'!"{name}" include:extras', "unique": "cards"})
        except requests.RequestException as e:
            raise ScryfallError(f"Could not reach Scryfall: {e}") from e
        if r.status_code == 404:
            return []
        if r.status_code != 200:
            raise ScryfallError(f"Scryfall returned {r.status_code} for a token search.")
        return [c for c in r.json().get("data", []) if is_token_like(c)]


def default_client():
    return ScryfallClient(current_app.config["SCRYFALL_CONTACT"] or "no contact set")


# ---- token rules ----

def part_is_token(part):
    """Which all_parts entries count as tokens. Checked against fixtures in tests/fixtures/scryfall."""
    if part.get("component") == "token":
        return True
    type_line = part.get("type_line", "")
    return "Emblem" in type_line or "Dungeon" in type_line or part.get("name") in HELPER_NAMES


def is_token_like(card):
    if card.get("name") in HELPER_NAMES:
        return True
    if card.get("layout") in ("token", "double_faced_token", "emblem"):
        return card.get("type_line") != "Card"
    return "Dungeon" in card.get("type_line", "")


def oracle_id_of(card):
    return card.get("oracle_id") or (card.get("card_faces") or [{}])[0].get("oracle_id")


def token_label(card):
    name = card["name"]
    power, toughness = card.get("power"), card.get("toughness")
    if power is None or toughness is None:
        return name
    colors = [COLOR_WORDS[c] for c in "WUBRG" if c in (card.get("colors") or [])]
    color = " and ".join(colors) if colors else "colorless"
    return f"{power}/{toughness} {color} {name}"


def short_text(token, limit=40):
    """First line of rules text, or the card type when there is no text."""
    text = (token.oracle_text or "").split("\n")[0]
    if not text:
        text = (token.type_line or "").split(" — ")[0].removeprefix("Token ").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def display_labels(tokens):
    """Label per token oracle_id, adding short ability text where two labels collide."""
    counts = {}
    for t in tokens:
        counts[t.label] = counts.get(t.label, 0) + 1
    out = {}
    for t in tokens:
        extra = short_text(t) if counts[t.label] > 1 else ""
        out[t.oracle_id] = f"{t.label} ({extra})" if extra else t.label
    return out


def _image_url(card):
    uris = card.get("image_uris") or (card.get("card_faces") or [{}])[0].get("image_uris") or {}
    return uris.get("small")


def _rules_text(card):
    return card.get("oracle_text") or " // ".join(f.get("oracle_text", "") for f in card.get("card_faces") or [])


def child_part_ids(card):
    """Scryfall ids of the tokens a token-like card makes.

    all_parts has no direction. Treasure lists Goblin Shaman because Goblin Shaman makes Treasure.
    So a part only counts when this card's rules text names it ("Create a Treasure token").
    """
    text = _rules_text(card)
    return [p["id"] for p in card.get("all_parts", [])
            if part_is_token(p) and p.get("name") != card["name"]
            and re.search(rf"\b{re.escape(p['name'])}\b", text)]


def via_name(token):
    """Short name for "(via ...)" source text. "Undercity // The Initiative" becomes "The Initiative"."""
    return token.name.split(" // ")[-1]


def store_tokens(token_cards, client):
    """Upsert token cards and the tokens they make, a few levels deep. Returns {scryfall id: oracle_id}."""
    cards, pending = {}, list(token_cards)
    for depth in range(MAX_TOKEN_DEPTH + 1):
        for c in pending:
            cards.setdefault(c["id"], c)
        if depth == MAX_TOKEN_DEPTH:
            break
        wanted = list(dict.fromkeys(i for c in pending for i in child_part_ids(c) if i not in cards))
        if not wanted:
            break
        pending, _ = client.collection([{"id": i} for i in wanted])
    tokens = {i: upsert_token(c) for i, c in cards.items()}
    for i, c in cards.items():
        token = tokens[i]
        token.creates = list(dict.fromkeys(tokens[j].oracle_id for j in child_part_ids(c)
                                           if j in tokens and tokens[j].oracle_id != token.oracle_id))
    return {i: t.oracle_id for i, t in tokens.items()}


def fill_token_children(oracle_ids, client=None):
    """Find what tokens cached before Token.creates existed make. Each token is checked once."""
    missing = [t.oracle_id for t in Token.query.filter(Token.oracle_id.in_(list(oracle_ids))) if t.creates is None]
    if not missing:
        return
    client = client or default_client()
    cards, _ = client.collection([{"oracle_id": o} for o in missing])
    store_tokens(cards, client)
    for o in missing:
        token = db.session.get(Token, o)
        if token.creates is None:  # Scryfall didn't return it. Don't ask again.
            token.creates = []
    db.session.flush()


def upsert_token(card):
    oid = oracle_id_of(card)
    token = db.session.get(Token, oid) or Token(oracle_id=oid)
    faces = card.get("card_faces") or []
    token.name = card["name"]
    token.label = token_label(card)
    token.type_line = card.get("type_line")
    token.power = card.get("power")
    token.toughness = card.get("toughness")
    token.colors = card.get("colors") if card.get("colors") is not None else (faces[0].get("colors", []) if faces else [])
    token.oracle_text = card.get("oracle_text") or " // ".join(f.get("oracle_text", "") for f in faces) or None
    token.image_url = _image_url(card)
    db.session.add(token)
    return token


# ---- card resolution ----

def _fresh(card, now):
    fetched = card.fetched_at
    if fetched.tzinfo is None:  # SQLite drops the timezone
        fetched = fetched.replace(tzinfo=timezone.utc)
    return now - fetched < timedelta(days=CACHE_DAYS)


def resolve_names(names, client=None):
    """Map each name to a cached Card, fetching from Scryfall when missing or stale.

    Returns (found, unresolved) where found maps lookup_key(name) to Card.
    """
    now = datetime.now(timezone.utc)
    keys = {lookup_key(n): n for n in names}
    cached = {c.lookup_key: c for c in Card.query.filter(Card.lookup_key.in_(list(keys))).all()}
    found = {k: c for k, c in cached.items() if _fresh(c, now)}
    missing = [n for k, n in keys.items() if k not in found]
    if missing:
        client = client or default_client()
        cards, _ = client.collection([{"name": front_face(n)} for n in missing])
        for card in _store_cards(cards, client, now):
            if card.lookup_key in keys:
                found[card.lookup_key] = card
    unresolved = [n for k, n in keys.items() if k not in found]
    return found, unresolved


def _store_cards(scryfall_cards, client, now):
    part_ids = []
    for c in scryfall_cards:
        part_ids.extend(p["id"] for p in c.get("all_parts", []) if part_is_token(p) and p.get("name") != c["name"])
    token_oid_by_id = {}
    part_ids = list(dict.fromkeys(part_ids))
    if part_ids:
        parts, _ = client.collection([{"id": i} for i in part_ids])
        token_oid_by_id = store_tokens(parts, client)
    stored = []
    for c in scryfall_cards:
        oid = oracle_id_of(c)
        if not oid:
            continue
        card = db.session.get(Card, oid) or Card(oracle_id=oid)
        card.name = c["name"]
        card.lookup_key = lookup_key(c["name"])
        card.type_line = c.get("type_line")
        tokens = [token_oid_by_id[p["id"]] for p in c.get("all_parts", []) if p["id"] in token_oid_by_id]
        card.related_tokens = list(dict.fromkeys(tokens))
        card.fetched_at = now
        db.session.add(card)
        stored.append(card)
    db.session.flush()
    return stored
