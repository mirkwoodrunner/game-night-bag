from datetime import date

import pytest

from app.extensions import db
from app.models import BagDeck, BagSession, BagTokenPacked, Deck, DeckCard, DeckToken, Token


@pytest.fixture
def decks(app):
    """Two decks sharing a Treasure token, one hidden Clue, one unresolved card."""
    with app.app_context():
        treasure = Token(oracle_id="t-treasure", label="Treasure", name="Treasure")
        clue = Token(oracle_id="t-clue", label="Clue", name="Clue")
        soldier = Token(oracle_id="t-soldier", label="1/1 white Soldier", name="Soldier")
        a = Deck(name="Alpha", commander="A")
        b = Deck(name="Bravo", commander="B")
        c = Deck(name="Charlie", commander="C")
        db.session.add_all([treasure, clue, soldier, a, b, c])
        db.session.flush()
        db.session.add_all([
            DeckToken(deck_id=a.id, token_oracle_id="t-treasure", source_cards=["Dockside"], manual=False, hidden=False),
            DeckToken(deck_id=b.id, token_oracle_id="t-treasure", source_cards=["Smothering Tithe"], manual=False, hidden=False),
            DeckToken(deck_id=b.id, token_oracle_id="t-clue", source_cards=["Tracker"], manual=False, hidden=True),
            DeckToken(deck_id=c.id, token_oracle_id="t-soldier", source_cards=[], manual=True, hidden=False),
            DeckCard(deck_id=b.id, name="Typo Card", quantity=1, oracle_id=None, is_commander=False),
        ])
        db.session.commit()
        return {"a": a.id, "b": b.id, "c": c.id}


def start(client):
    return client.post("/bag/start", data={"date": "2026-12-05", "notes": "Shop night"})


def test_bag_needs_login(client):
    assert client.get("/bag").status_code == 302


def test_start_page_when_idle(logged_in):
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "Start game night" in page


def test_start_goes_to_picker_and_only_one_active(app, logged_in):
    r = start(logged_in)
    assert r.headers["Location"].endswith("/bag/decks")
    r = start(logged_in)
    with app.app_context():
        assert BagSession.query.filter_by(is_active=True).count() == 1
        s = BagSession.query.one()
        assert s.date == date(2026, 12, 5) and s.notes == "Shop night"


def test_checklist_groups_decks_and_skips_hidden(app, logged_in, decks):
    start(logged_in)
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "Alpha, Bravo" in page  # Treasure lists both decks
    assert "Clue" not in page  # hidden in Bravo
    assert "Soldier" not in page  # Charlie isn't packed
    assert "0 of 1 packed" in page
    assert "Typo Card" not in page and "Bravo weren" in page  # unresolved warning names the deck


def test_toggle_json_and_fallback(app, logged_in, decks):
    start(logged_in)
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    r = logged_in.post("/bag/tokens/t-treasure", data={"packed": "1"}, headers={"Accept": "application/json"})
    assert r.json == {"oracle_id": "t-treasure", "packed": True}
    assert "1 of 1 packed" in logged_in.get("/bag").get_data(as_text=True)
    r = logged_in.post("/bag/tokens/t-treasure", data={"packed": "0"})
    assert r.status_code == 302 and r.headers["Location"].endswith("#t-t-treasure")
    with app.app_context():
        assert BagTokenPacked.query.count() == 0


def test_toggle_unknown_token_or_no_session(logged_in, decks):
    assert logged_in.post("/bag/tokens/t-treasure", data={"packed": "1"},
                          headers={"Accept": "application/json"}).status_code == 409
    start(logged_in)
    assert logged_in.post("/bag/tokens/nope", data={"packed": "1"}).status_code == 404


def test_change_and_remove_decks(app, logged_in, decks):
    start(logged_in)
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    logged_in.post("/bag/decks", data={"deck_id": [decks["b"], decks["c"], 99999]})
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"], decks["c"]}
    logged_in.post(f"/bag/decks/{decks['c']}/remove")
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"]}


def test_picker_shows_checked(logged_in, decks):
    start(logged_in)
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    page = logged_in.get("/bag/decks").get_data(as_text=True)
    assert f'value="{decks["a"]}" checked' in page
    assert f'value="{decks["b"]}" checked' not in page


def test_end_keeps_history_and_allows_new(app, logged_in, decks):
    start(logged_in)
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    logged_in.post("/bag/end")
    assert "Start game night" in logged_in.get("/bag").get_data(as_text=True)
    start(logged_in)
    with app.app_context():
        assert BagSession.query.count() == 2
        assert BagSession.query.filter_by(is_active=True).count() == 1
        assert BagDeck.query.count() == 1  # the old night's deck stays with the old night


def test_picker_without_session_redirects(logged_in):
    r = logged_in.get("/bag/decks")
    assert r.status_code == 302 and r.headers["Location"].endswith("/bag")


def test_bad_date(logged_in):
    logged_in.post("/bag/start", data={"date": "nope"})
    assert "Start game night" in logged_in.get("/bag").get_data(as_text=True)
