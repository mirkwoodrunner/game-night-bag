import pytest

from app.extensions import db
from app.models import BagDeck, Deck, DeckCard, DeckToken, Token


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


def test_token_list_groups_decks_and_skips_hidden(logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "Alpha, Bravo" in page  # Treasure lists both decks
    assert "Clue" not in page  # hidden in Bravo
    assert "Soldier" not in page  # Charlie isn't in the bag
    assert "Tokens (1)" in page
    assert "Bravo weren" in page  # unresolved warning names the deck


def test_add_and_remove_decks(app, logged_in, decks):
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"], decks["b"]]})
    logged_in.post("/bag/decks", data={"deck_id": [decks["b"], decks["c"], 99999]})  # unknown id ignored
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"], decks["c"]}
    logged_in.post("/bag/decks", data={"deck_id": [decks["b"]]})
    with app.app_context():
        assert {b.deck_id for b in BagDeck.query} == {decks["b"]}
    page = logged_in.get("/bag").get_data(as_text=True)
    assert "Treasure" in page and "Soldier" not in page  # list follows what's in the bag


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


def test_tokens_sorted_by_name_with_images(app, logged_in, decks):
    with app.app_context():
        db.session.add_all([Token(oracle_id="t-zombie", label="2/2 black Zombie", name="Zombie", image_url="https://img/zombie.jpg"),
                            Token(oracle_id="t-angel", label="4/4 white Angel", name="Angel")])
        db.session.add_all([DeckToken(deck_id=decks["a"], token_oracle_id=oid, source_cards=["X"], manual=False, hidden=False)
                            for oid in ("t-zombie", "t-angel", "t-soldier")])
        db.session.commit()
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    page = logged_in.get("/bag").get_data(as_text=True)
    # By name (Angel, Soldier, Treasure, Zombie), not by label, where "1/1 ..." and "2/2 ..." would come first.
    assert page.index("Angel") < page.index("Soldier") < page.index("Treasure") < page.index("Zombie")
    assert 'src="https://img/zombie.jpg"' in page
    assert page.count('class="token-img"') == 1  # no broken image for tokens without one
    deck_page = logged_in.get(f"/decks/{decks['a']}").get_data(as_text=True)
    assert deck_page.index("Angel") < deck_page.index("Soldier") < deck_page.index("Treasure") < deck_page.index("Zombie")
    assert 'src="https://img/zombie.jpg"' in deck_page


def test_bag_shows_decks_as_links_and_tokens_with_large_view(app, logged_in, decks):
    with app.app_context():
        db.session.add(Token(oracle_id="t-zombie", label="2/2 black Zombie", name="Zombie",
                             image_url="https://cards.scryfall.io/small/front/z/z/zombie.jpg?1"))
        db.session.add(DeckToken(deck_id=decks["a"], token_oracle_id="t-zombie", source_cards=["X"]))
        db.session.commit()
    logged_in.post("/bag/decks", data={"deck_id": [decks["a"]]})
    page = logged_in.get("/bag").get_data(as_text=True)
    assert f'href="/decks/{decks["a"]}">Alpha</a>' in page
    assert "/remove" not in page  # decks are removed in the picker
    assert 'data-full="https://cards.scryfall.io/normal/front/z/z/zombie.jpg?1"' in page
