import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app import scryfall
from app.extensions import db
from app.importers.moxfield import MoxfieldFormatError, decklist_text, parse_deck, parse_search_items
from app.models import Deck, DeckCard, DeckToken, Game
from tests.fake_scryfall import FakeScryfall

FIX = Path(__file__).parent / "fixtures" / "moxfield"
KEY = "test-import-key"
ORIGIN = "https://moxfield.com"


def fixture(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture
def toph():
    return fixture("deck_toph.json")


@pytest.fixture(autouse=True)
def setup(app, monkeypatch):
    app.config["IMPORT_KEY"] = KEY
    fake = FakeScryfall()
    monkeypatch.setattr(scryfall, "default_client",
                        lambda: scryfall.ScryfallClient("test", session=fake, sleep=lambda s: None))


def post(client, path, body, key=KEY, origin=ORIGIN):
    headers = {"X-Import-Key": key, "Origin": origin}
    return client.post(f"/api/import/moxfield/{path}", json=body, headers=headers)


# ---- parsing ----

def test_parse_search_keeps_commander_only():
    items = fixture("search_page.json")["data"]
    decks = parse_search_items(items)
    assert len(decks) == 9  # 12 on the page, 3 are pauper
    assert all(d.format == "commander" for d in decks)
    assert decks[0].updated_at.tzinfo is not None


def test_parse_real_deck(toph):
    deck = parse_deck(toph)
    assert deck.public_id == "bH0xSpSKeUODTOm3CJqIYw"
    assert deck.name == "Toph Modular Eggs"
    assert deck.url == "https://moxfield.com/decks/bH0xSpSKeUODTOm3CJqIYw"
    assert sum(c.quantity for c in deck.parsed.cards) == 100  # commander + 99, maybeboard skipped
    assert [c.name for c in deck.parsed.cards if c.is_commander] == ["Toph, the First Metalbender"]


def test_decklist_text_round_trips(toph):
    from app.importers.decklist import parse_decklist
    parsed = parse_deck(toph).parsed
    again = parse_decklist(decklist_text(parsed))
    assert sorted((c.name, c.quantity, c.is_commander) for c in again.cards) == \
        sorted((c.name, c.quantity, c.is_commander) for c in parsed.cards)


@pytest.mark.parametrize("breaker", [
    lambda d: d.pop("boards"),
    lambda d: d["boards"].pop("mainboard"),
    lambda d: d.update(lastUpdatedAtUtc="not a date"),
    lambda d: next(iter(d["boards"]["mainboard"]["cards"].values())).pop("card"),
])
def test_shape_changes_fail_clearly(toph, breaker):
    breaker(toph)
    with pytest.raises(MoxfieldFormatError, match="Moxfield|unreadable"):
        parse_deck(toph)


def test_non_commander_deck_rejected(toph):
    toph["format"] = "pauper"
    with pytest.raises(MoxfieldFormatError, match="not Commander"):
        parse_deck(toph)


# ---- API: auth and CORS ----

def test_wrong_or_missing_key(client):
    assert post(client, "ping", {}, key="nope").status_code == 401
    assert post(client, "ping", {}, key="").status_code == 401


def test_import_off_without_key(app, client):
    app.config["IMPORT_KEY"] = ""
    r = post(client, "ping", {}, key="")
    assert r.status_code == 503


def test_cors_only_for_moxfield(client):
    r = post(client, "ping", {})
    assert r.status_code == 200
    assert r.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert post(client, "ping", {}, origin="https://www.moxfield.com").headers["Access-Control-Allow-Origin"] == \
        "https://www.moxfield.com"
    assert "Access-Control-Allow-Origin" not in post(client, "ping", {}, origin="https://evil.example").headers


def test_preflight_needs_no_key(client):
    r = client.options("/api/import/moxfield/deck", headers={
        "Origin": ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-import-key"})
    assert r.status_code == 204
    assert "X-Import-Key" in r.headers["Access-Control-Allow-Headers"]


def test_cors_headers_on_errors_too(client):
    r = post(client, "ping", {}, key="nope")
    assert r.headers["Access-Control-Allow-Origin"] == ORIGIN


def test_cors_not_on_other_routes(client):
    r = client.get("/healthz", headers={"Origin": ORIGIN})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_api_does_not_need_login_but_pages_do(client):
    assert post(client, "ping", {}).status_code == 200
    assert client.get("/sync").status_code == 302


# ---- API: sync flow ----

def test_full_sync_flow(app, client, toph):
    items = fixture("search_page.json")["data"]
    items.append({"publicId": toph["publicId"], "name": toph["name"], "format": "commander",
                  "lastUpdatedAtUtc": toph["lastUpdatedAtUtc"]})
    check = post(client, "check", {"items": items}).json
    assert toph["publicId"] in check["fetch"]
    assert len(check["all"]) == 10

    r = post(client, "deck", toph)
    assert r.status_code == 200
    assert r.json["status"] == "added"
    with app.app_context():
        deck = Deck.query.one()
        assert deck.moxfield_id == toph["publicId"]
        assert deck.last_synced_at is not None
        assert deck.commander == "Toph, the First Metalbender"
        assert DeckCard.query.filter_by(deck_id=deck.id).count() == 94  # 93 main entries + commander
        assert DeckToken.query.filter_by(deck_id=deck.id).count() > 0

    check = post(client, "check", {"items": items}).json
    assert toph["publicId"] in check["unchanged"]

    toph2 = copy.deepcopy(toph)
    toph2["lastUpdatedAtUtc"] = "2026-11-29T10:00:00.00Z"
    items[-1]["lastUpdatedAtUtc"] = toph2["lastUpdatedAtUtc"]
    assert toph["publicId"] in post(client, "check", {"items": items}).json["fetch"]
    assert post(client, "deck", toph2).json["status"] == "updated"
    with app.app_context():
        assert Deck.query.count() == 1


def test_links_pasted_deck_with_same_name(app, client, toph):
    with app.app_context():
        db.session.add(Deck(name="toph modular eggs", decklist_text="1 Sol Ring"))
        db.session.commit()
    assert post(client, "deck", toph).json["status"] == "linked"
    with app.app_context():
        assert Deck.query.count() == 1
        assert Deck.query.one().name == "Toph Modular Eggs"


def test_hidden_and_manual_tokens_survive_sync(app, client, toph):
    post(client, "deck", toph)
    with app.app_context():
        dt = DeckToken.query.first()
        dt.hidden = True
        hidden_id = dt.token_oracle_id
        db.session.commit()
    toph["lastUpdatedAtUtc"] = "2026-11-29T10:00:00.00Z"
    post(client, "deck", toph)
    with app.app_context():
        assert DeckToken.query.filter_by(token_oracle_id=hidden_id).one().hidden is True


def test_finish_flags_missing_and_never_deletes(app, client, toph):
    post(client, "deck", toph)
    r = post(client, "finish", {"seen": ["someOtherDeck"]})
    assert r.json["missing"] == ["Toph Modular Eggs"]
    with app.app_context():
        deck = Deck.query.one()
        assert deck.moxfield_missing_at is not None
    post(client, "finish", {"seen": [toph["publicId"]]})
    with app.app_context():
        assert Deck.query.one().moxfield_missing_at is None


def test_finish_refuses_empty_list(client):
    assert post(client, "finish", {"seen": []}).status_code == 400


def test_bad_payload_is_clear(client):
    r = post(client, "deck", {"name": "x"})
    assert r.status_code == 422
    assert "Pasting decklists still works" in r.json["error"]
    assert post(client, "check", {"items": "nope"}).status_code == 422


def test_scryfall_down_still_saves(app, client, toph, monkeypatch):
    class Down:
        def post(self, *a, **k):
            raise scryfall.requests.ConnectionError("offline")
    monkeypatch.setattr(scryfall, "default_client",
                        lambda: scryfall.ScryfallClient("t", session=Down(), sleep=lambda s: None))
    r = post(client, "deck", toph)
    assert r.status_code == 200
    assert "token lookup failed" in r.json["warning"]
    with app.app_context():
        assert DeckCard.query.count() == 94


# ---- pages ----

def test_sync_page_has_bookmarklet(app, logged_in):
    page = logged_in.get("/sync").get_data(as_text=True)
    assert 'href="javascript:' in page
    assert KEY in page.replace("%2D", "-")


def test_bookmarklet_embeds_values(app):
    from urllib.parse import unquote
    from app.sync_views import bookmarklet_code
    with app.test_request_context():
        code = unquote(bookmarklet_code("https://gnb.example", "k\"ey"))
    assert code.startswith("javascript:(async")
    assert 'const APP = "https://gnb.example";' in code
    assert 'const KEY = "k\\"ey";' in code  # JSON-escaped, can't break out of the string
    assert 'const USER = "mirkwoodrunner";' in code


def test_unlink_and_delete(app, client, logged_in, toph):
    post(client, "deck", toph)
    with app.app_context():
        deck_id = Deck.query.one().id
    logged_in.post(f"/decks/{deck_id}/unlink")
    with app.app_context():
        assert Deck.query.one().moxfield_id is None
    logged_in.post(f"/decks/{deck_id}/delete")
    with app.app_context():
        assert Deck.query.count() == 0
        assert DeckCard.query.count() == 0
        assert DeckToken.query.count() == 0


def test_delete_refused_with_games(app, logged_in, toph, client):
    post(client, "deck", toph)
    with app.app_context():
        deck = Deck.query.one()
        db.session.add(Game(date=datetime.now(timezone.utc).date(), deck_id=deck.id, result="win", pod_size=4))
        db.session.commit()
        deck_id = deck.id
    r = logged_in.post(f"/decks/{deck_id}/delete", follow_redirects=True)
    assert "logged games" in r.get_data(as_text=True)
    with app.app_context():
        assert Deck.query.count() == 1
