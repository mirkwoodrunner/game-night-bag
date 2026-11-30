import pytest

from app import scryfall
from app.extensions import db
from app.models import Deck, DeckCard, DeckToken, Token
from tests.fake_scryfall import FakeScryfall

DECKLIST = """Commander
1 Toph, the First Metalbender

Deck
1 Sol Ring (CMM) 400 *F*
1x Tireless Tracker
1 Palace Jailer
1 Elspeth, Sun's Champion
1 Elspeth, Knight-Errant
1 Fable of the Mirror-Breaker // Reflection of Kiki-Jiki
1 Not A Real Card
"""


@pytest.fixture(autouse=True)
def fake_scryfall(monkeypatch):
    fake = FakeScryfall()
    monkeypatch.setattr(scryfall, "default_client",
                        lambda: scryfall.ScryfallClient("test", session=fake, sleep=lambda s: None))
    return fake


def add_deck(client, text=DECKLIST, name="Toph"):
    return client.post("/decks/new", data={"name": name, "decklist": text}, follow_redirects=True)


def deck_tokens(app):
    with app.app_context():
        return {db.session.get(Token, dt.token_oracle_id).label: dt for dt in DeckToken.query.all()}


def test_decks_need_login(client):
    assert client.get("/decks/").status_code == 302


def test_add_deck_finds_cards_and_tokens(app, logged_in):
    r = add_deck(logged_in)
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert "Not A Real Card" in page  # reported, not dropped
    assert "Toph, the First Metalbender" in page
    labels = set(deck_tokens(app))
    assert {"Clue", "The Monarch", "1/1 white Soldier", "Treasure"} <= labels
    with app.app_context():
        deck = Deck.query.one()
        assert deck.commander == "Toph, the First Metalbender"
        fable = DeckCard.query.filter(DeckCard.name.like("Fable%")).one()
        assert fable.oracle_id is not None
        missing = DeckCard.query.filter_by(name="Not A Real Card").one()
        assert missing.oracle_id is None


def test_shared_token_lists_both_sources(app, logged_in):
    add_deck(logged_in)
    soldier = deck_tokens(app)["1/1 white Soldier"]
    assert soldier.source_cards == ["Elspeth, Knight-Errant", "Elspeth, Sun's Champion"]


def test_hide_survives_relookup(app, logged_in):
    add_deck(logged_in)
    clue = deck_tokens(app)["Clue"]
    logged_in.post(f"/decks/{clue.deck_id}/tokens/{clue.token_oracle_id}/hide")
    logged_in.post(f"/decks/{clue.deck_id}/relookup")
    assert deck_tokens(app)["Clue"].hidden is True


def test_manual_token_survives_relookup_and_edit(app, logged_in):
    add_deck(logged_in)
    with app.app_context():
        deck_id = Deck.query.one().id
    r = logged_in.get(f"/decks/{deck_id}/tokens/search?q=The Monarch")
    assert "The Monarch" in r.get_data(as_text=True)
    r = logged_in.get(f"/decks/{deck_id}/tokens/search?q=Soldier")
    page = r.get_data(as_text=True)
    assert "1/1 white Soldier (Lifelink)" in page  # collisions get ability text
    with app.app_context():
        zombie_free = Token.query.filter_by(label="2/2 white Soldier").first()
        oid = zombie_free.oracle_id
    logged_in.post(f"/decks/{deck_id}/tokens/add", data={"oracle_id": oid})
    # Edit the list so no card makes tokens any more.
    logged_in.post(f"/decks/{deck_id}/edit", data={"name": "Toph", "decklist": "1 Sol Ring"})
    labels = deck_tokens(app)
    assert "2/2 white Soldier" in labels and labels["2/2 white Soldier"].manual
    assert "Clue" not in labels  # auto token with no source is gone


def test_remove_only_for_manual_without_source(app, logged_in):
    add_deck(logged_in)
    clue = deck_tokens(app)["Clue"]
    r = logged_in.post(f"/decks/{clue.deck_id}/tokens/{clue.token_oracle_id}/remove")
    assert r.status_code == 400


def test_new_deck_needs_name_and_list(logged_in):
    assert logged_in.post("/decks/new", data={"name": "", "decklist": "1 Sol Ring"}).status_code == 400


def test_scryfall_down_still_saves_cards(app, logged_in, monkeypatch):
    class Down:
        def post(self, *a, **k):
            raise scryfall.requests.ConnectionError("offline")
    monkeypatch.setattr(scryfall, "default_client",
                        lambda: scryfall.ScryfallClient("t", session=Down(), sleep=lambda s: None))
    r = add_deck(logged_in, text="1 Sol Ring")
    assert "token lookup failed" in r.get_data(as_text=True)
    with app.app_context():
        assert DeckCard.query.count() == 1


def test_favicon_is_public(client):
    assert client.get("/favicon.ico").status_code == 200
