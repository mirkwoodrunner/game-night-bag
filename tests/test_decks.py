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


DUNGEON_DECK = """Commander
1 Seasoned Dungeoneer

Deck
1 Dockside Extortionist
"""


def test_tokens_made_by_tokens(app, logged_in):
    add_deck(logged_in, DUNGEON_DECK, name="Dungeons")
    tokens = deck_tokens(app)
    assert tokens["Undercity // The Initiative"].source_cards == ["Seasoned Dungeoneer"]
    assert tokens["Treasure"].source_cards == ["Dockside Extortionist", "Seasoned Dungeoneer (via The Initiative)"]
    assert tokens["4/1 black Skeleton"].source_cards == ["Seasoned Dungeoneer (via The Initiative)"]
    assert not any("Goblin Shaman" in label for label in tokens)  # Goblin Shaman makes Treasure, not the reverse


def test_tokens_cached_before_creates_existed_are_filled_in(app, logged_in, fake_scryfall):
    add_deck(logged_in, DUNGEON_DECK, name="Dungeons")
    with app.app_context():
        deck_id = Deck.query.one().id
        for t in Token.query:
            t.creates = None
        DeckToken.query.filter_by(token_oracle_id=Token.query.filter_by(label="4/1 black Skeleton").one().oracle_id).delete()
        db.session.commit()
    fake_scryfall.calls.clear()
    logged_in.post(f"/decks/{deck_id}/relookup")
    assert any("oracle_id" in i for _, _, body in fake_scryfall.calls for i in body["identifiers"])
    assert deck_tokens(app)["4/1 black Skeleton"].source_cards == ["Seasoned Dungeoneer (via The Initiative)"]
    fake_scryfall.calls.clear()
    logged_in.post(f"/decks/{deck_id}/relookup")
    assert fake_scryfall.calls == []  # checked once, then cached


def test_relookup_json(app, logged_in, client):
    add_deck(logged_in, DUNGEON_DECK, name="Dungeons")
    with app.app_context():
        deck_id = Deck.query.one().id
    r = logged_in.post(f"/decks/{deck_id}/relookup.json")
    assert r.status_code == 200 and r.get_json() == {"ok": True, "unresolved": 0}
    assert logged_in.post("/decks/99999/relookup.json").status_code == 404


def test_relookup_json_reports_scryfall_failure(app, logged_in, monkeypatch):
    add_deck(logged_in, DUNGEON_DECK, name="Dungeons")
    with app.app_context():
        deck_id = Deck.query.one().id

    def boom(deck, client=None):
        raise scryfall.ScryfallError("Scryfall returned 503 for a card lookup.")
    monkeypatch.setattr("app.deck_views.relookup", boom)
    r = logged_in.post(f"/decks/{deck_id}/relookup.json")
    assert r.status_code == 502 and r.get_json() == {"ok": False, "error": "Scryfall returned 503 for a card lookup."}


def test_relookup_json_needs_login(client):
    assert client.post("/decks/1/relookup.json").status_code == 302


def test_sync_page_lists_all_decks_for_relookup(logged_in):
    add_deck(logged_in, DUNGEON_DECK, name="Dungeons")
    page = logged_in.get("/sync").get_data(as_text=True)
    assert "Re-lookup all decks (1)" in page
    assert '"name": "Dungeons"' in page


def test_relookup_drops_tokens_no_card_makes(app, logged_in):
    add_deck(logged_in)
    with app.app_context():
        deck = Deck.query.one()
        DeckCard.query.filter(DeckCard.name != "Sol Ring").delete()
        db.session.commit()
        deck_id = deck.id
    r = logged_in.post(f"/decks/{deck_id}/relookup")
    assert r.headers["Location"].endswith(f"/decks/{deck_id}#tokens")
    assert deck_tokens(app) == {}


def test_edit_and_token_editing_are_gone(app, logged_in):
    add_deck(logged_in)
    clue = deck_tokens(app)["Clue"]
    deck_id = clue.deck_id
    assert logged_in.get(f"/decks/{deck_id}/edit").status_code == 404
    assert logged_in.get(f"/decks/{deck_id}/tokens/search?q=Soldier").status_code == 404
    for action in ("hide", "unhide", "remove"):
        assert logged_in.post(f"/decks/{deck_id}/tokens/{clue.token_oracle_id}/{action}").status_code in (404, 405)


def test_card_type():
    from app.decks import card_type
    assert card_type("Artifact Creature — Golem") == "Creature"
    assert card_type("Land Creature — Forest Dryad") == "Creature"
    assert card_type("Enchantment Land — Urza's Saga") == "Land"
    assert card_type("Artifact Land") == "Land"
    assert card_type("Legendary Planeswalker — Elspeth") == "Planeswalker"
    assert card_type("Kindred Instant — Faerie") == "Instant"
    assert card_type("Enchantment — Saga // Enchantment Creature — Goblin Shaman") == "Enchantment"  # front face only
    assert card_type("Sorcery // Land") == "Sorcery"
    assert card_type(None) == "Other"


def test_deck_page_layout(app, logged_in):
    add_deck(logged_in)
    with app.app_context():
        deck_id = Deck.query.one().id
    page = logged_in.get(f"/decks/{deck_id}").get_data(as_text=True)
    assert '<nav class="section-tabs"' in page
    assert page.index('id="tokens"') < page.index('id="cards"') < page.index('id="sync"')
    assert f"/decks/{deck_id}/edit" not in page and "Hide</button>" not in page and "Add a token" not in page
    groups = [g for g in ("Commander", "Creature", "Planeswalker", "Artifact", "Enchantment", "Not found")
              if f"<summary>{g} " in page]
    assert groups == ["Commander", "Creature", "Planeswalker", "Artifact", "Enchantment", "Not found"]
    assert '<details class="card-group">' in page  # groups start folded
    assert "1 not found" in page
    assert 'href="https://scryfall.com/search?q=oracleid%3A' in page
    assert 'href="https://scryfall.com/search?q=%21%22Not%20A%20Real%20Card%22"' in page
    assert "Delete deck" in page  # no games yet


def test_slow_forms_show_busy_label(app, logged_in):
    assert 'data-busy="Looking up cards…"' in logged_in.get("/decks/new").get_data(as_text=True)
    add_deck(logged_in)
    with app.app_context():
        deck_id = Deck.query.one().id
    page = logged_in.get(f"/decks/{deck_id}").get_data(as_text=True)
    assert 'data-busy="Looking up…"' in page


def test_deck_list_plurals_and_filter(app, logged_in):
    add_deck(logged_in, text="Commander\n1 Toph, the First Metalbender", name="Solo")
    page = logged_in.get("/decks/").get_data(as_text=True)
    assert "1 card · 0 tokens" in page
    assert 'data-filter=".deck-list"' not in page  # no filter box for a short list
    for i in range(5):
        add_deck(logged_in, text="1 Sol Ring", name=f"Deck {i}")
    page = logged_in.get("/decks/").get_data(as_text=True)
    assert 'data-filter=".deck-list"' in page and 'data-search="solo toph, the first metalbender"' in page
