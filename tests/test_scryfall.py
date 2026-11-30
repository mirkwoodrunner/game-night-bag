from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.models import Card, Token
from app.scryfall import (ScryfallClient, ScryfallError, display_labels, is_token_like, part_is_token,
                          resolve_names, token_label)
from tests.fake_scryfall import FakeResponse, FakeScryfall, load


def parts_of(name):
    cards = load("collection_by_name.json")["data"] + load("collection_experience.json")["data"]
    card = next(c for c in cards if c["name"].startswith(name))
    return {p["name"] for p in card.get("all_parts", []) if part_is_token(p) and p["name"] != card["name"]}


@pytest.mark.parametrize("card, expected", [
    ("Tireless Tracker", {"Clue"}),
    ("Elspeth, Knight-Errant", {"Soldier", "Elspeth, Knight-Errant Emblem"}),
    ("Palace Jailer", {"The Monarch"}),
    ("Seasoned Dungeoneer", {"Undercity // The Initiative"}),
    ("Call of the Ring", {"The Ring // The Ring Tempts You"}),
    ("Brutal Cathar", {"Day // Night"}),
    ("Acererak the Archlich", {"Zombie", "Dungeon of the Mad Mage", "Lost Mine of Phandelver", "Tomb of Annihilation"}),
    ("Bruna, the Fading Light", set()),  # meld parts and the checklist card are not tokens
    ("Sol Ring", set()),
    ("Toph, Earthbending Master", {"Experience"}),
])
def test_token_rules_on_real_responses(card, expected):
    assert parts_of(card) == expected


def test_labels():
    related = {c["name"]: c for c in load("collection_related_by_id.json")["data"]}
    assert token_label(related["Soldier"]) == "1/1 white Soldier"
    assert token_label(related["Zombie"]) == "2/2 black Zombie"
    assert token_label(related["Clue"]) == "Clue"
    assert token_label(related["The Monarch"]) == "The Monarch"


def test_colliding_labels_get_ability_text():
    a = Token(oracle_id="a", label="1/1 white Soldier", name="Soldier", oracle_text=None, type_line="Token Creature — Soldier")
    b = Token(oracle_id="b", label="1/1 white Soldier", name="Soldier", oracle_text="Lifelink")
    e = Token(oracle_id="e", label="1/1 white Soldier", name="Soldier", oracle_text=None,
              type_line="Token Enchantment Creature — Soldier")
    c = Token(oracle_id="c", label="Clue", name="Clue", oracle_text="{2}, Sacrifice this token: Draw a card.")
    assert display_labels([a, b, e, c]) == {
        "a": "1/1 white Soldier (Creature)", "b": "1/1 white Soldier (Lifelink)",
        "e": "1/1 white Soldier (Enchantment Creature)", "c": "Clue"}


def test_search_filter_drops_checklists():
    assert not is_token_like({"layout": "token", "type_line": "Card", "name": "Eldritch Moon Checklist"})
    assert is_token_like({"layout": "token", "type_line": "Card", "name": "The Monarch"})
    assert is_token_like({"layout": "normal", "type_line": "Card", "name": "Experience"})


def test_headers_and_batching():
    fake = FakeScryfall()
    sleeps = []
    client = ScryfallClient("me@example.com", session=fake, sleep=sleeps.append, clock=lambda: 0.0)
    client.collection([{"name": "Sol Ring"}] * 80)
    assert len(fake.calls) == 2  # 75 + 5
    assert client.headers == {"User-Agent": "GameNightBag/0.1 (me@example.com)", "Accept": "application/json"}
    assert sleeps and all(s >= 0.1 for s in sleeps)


def test_error_status_raises():
    class Down:
        def post(self, *a, **k):
            return FakeResponse(503, {})
    with pytest.raises(ScryfallError):
        ScryfallClient("x", session=Down(), sleep=lambda s: None).collection([{"name": "Sol Ring"}])


def test_resolve_names_caches_and_handles_name_forms(app):
    fake = FakeScryfall()
    client = ScryfallClient("x", session=fake, sleep=lambda s: None)
    with app.app_context():
        names = ["Fable of the Mirror-Breaker // Reflection of Kiki-Jiki", "lim-dul's vault", "Tireless Tracker",
                 "Bottomless Pool/Locker Room", "Not A Card"]
        found, unresolved = resolve_names(names, client=client)
        db.session.commit()
        assert unresolved == ["Not A Card"]
        assert len(found) == 4
        tracker = Card.query.filter_by(name="Tireless Tracker").one()
        assert [db.session.get(Token, t).name for t in tracker.related_tokens] == ["Clue"]

        calls_before = len(fake.calls)
        resolve_names(["Tireless Tracker"], client=client)
        assert len(fake.calls) == calls_before  # served from cache

        tracker.fetched_at = datetime.now(timezone.utc) - timedelta(days=31)
        db.session.commit()
        resolve_names(["Tireless Tracker"], client=client)
        assert len(fake.calls) > calls_before  # stale, refetched


def test_child_parts_follow_rules_text():
    from app.scryfall import child_part_ids
    related = {c["name"]: c for c in load("collection_related_by_id.json")["data"]}
    children = {c["id"]: c["name"] for c in load("collection_child_tokens_by_id.json")["data"]}
    assert sorted(children[i] for i in child_part_ids(related["Undercity // The Initiative"])) == ["Skeleton", "Treasure"]
    assert [children[i] for i in child_part_ids(related["Tomb of Annihilation"])] == ["The Atropal"]
    assert child_part_ids(related["Treasure"]) == []  # lists Goblin Shaman and Smaug, which make Treasure
    assert child_part_ids(related["The Monarch"]) == []
