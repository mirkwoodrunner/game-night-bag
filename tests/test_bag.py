import pytest

from app.extensions import db
from app.models import BagDeck, BagTokenPacked, Deck, DeckCard, DeckToken, Token


@pytest.fixture
def decks(app):
    """Two decks sharing a Treasure token, one hidden Clue, one unresolved card."""
    with app.app_context():
        db.session.add_all([Token(oracle_id="t-treasure", label="Treasure", name="Treasure"),
                            Token(oracle_id="t-clue", label="Clue", name="Clue"),
                            Token(oracle_id="t-soldier", label="1/1 white Soldier", name="Soldier")])
        a, b, c = Deck(name="Alpha", commander="A"), Deck(name="Bravo", commander="B"), Deck(name="Charlie", commander="C")
        db.session.add_all([a, b, c])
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


def test_bag_needs_login(client):
    assert client.get("/bag").status_code == 302


def test_empty_bag(logged_in):
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "The bag is empty" in page
    assert "Add decks" in page


def test_checklist_groups_decks_and_skips_hidden(logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "Alpha, Bravo" in page  # Treasure lists both decks
    assert "Clue" not in page  # hidden in Bravo
    assert "Soldier" not in page  # Charlie isn't in the bag
    assert "0 of 1 packed" in page
    assert "Bravo weren" in page  # unresolved warning names the deck


def test_toggle_json_and_fallback(app, logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    r = logged_in.post("/bag/tokens/t-treasure", data={"packed": "1"}, headers={"Accept": "application/json"})
    assert r.json == {"oracle_id": "t-treasure", "packed": True}
    assert "1 of 1 packed" in logged_in.get("/bag").get_data(as_text=True)
    r = logged_in.post("/bag/tokens/t-treasure", data={"packed": "0"})
    assert r.status_code == 302 and r.headers["Location"].endswith("#t-t-treasure")
    with app.app_context():
        assert BagTokenPacked.query.count() == 0


def test_toggle_unknown_token(logged_in):
    assert logged_in.post("/bag/tokens/nope", data={"packed": "1"}).status_code == 404


def test_add_remove_decks_and_ticks_persist(app, logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    logged_in.post("/bag/tokens/t-treasure", data={"packed": "1"})
    logged_in.post("/bag/decks", data={"deck_id": [decks["b"], decks["c"], 99999]})  # unknown id ignored
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"], decks["c"]}
    logged_in.post(f"/bag/decks/{decks['c']}/remove")
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"]}
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "1 of 1 packed" in page  # Treasure stays ticked while decks come and go


def test_picker_shows_bag_contents(logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    page = logged_in.get("/bag/decks").get_data(as_text=True)
    assert f'value="{decks["a"]}" checked' in page
    assert f'value="{decks["b"]}" checked' not in page


def test_emptying_the_bag(app, logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    logged_in.post("/bag/decks", data={})
    with app.app_context():
        assert BagDeck.query.count() == 0


def test_deleting_a_deck_removes_it_from_bag(app, logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    logged_in.post(f"/decks/{decks['a']}/delete")
    with app.app_context():
        assert BagDeck.query.count() == 0
