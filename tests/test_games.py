from datetime import date

import pytest

from app.extensions import db
from app.models import BagDeck, Deck, Game


@pytest.fixture
def decks(app):
    with app.app_context():
        a, b, c = Deck(name="Alpha"), Deck(name="Bravo"), Deck(name="Charlie")
        db.session.add_all([a, b, c])
        db.session.flush()
        db.session.add(BagDeck(deck_id=b.id))
        db.session.commit()
        return {"a": a.id, "b": b.id, "c": c.id}


def log(client, **overrides):
    data = {"date": "2026-12-05", "deck_id": "", "result": "win", "pod_size": "4", "turn_count": "",
            "winner_note": "", "notes": ""}
    data.update({k: str(v) for k, v in overrides.items()})
    return client.post("/games", data=data)


def test_games_need_login(client):
    assert client.get("/games").status_code == 302


def test_form_lists_bag_decks_first(logged_in, decks):
    page = logged_in.get("/games").get_data(as_text=True)
    assert page.index('label="In the bag"') < page.index("Bravo") < page.index('label="Other decks"')
    assert page.index('label="Other decks"') < page.index("Alpha")


def test_log_game_keeps_date_for_next(app, logged_in, decks):
    r = log(logged_in, deck_id=decks["a"], result="loss", turn_count=9, winner_note="Sam", notes="close one")
    assert r.status_code == 302 and r.headers["Location"].endswith("/games?date=2026-12-05")
    page = logged_in.get(r.headers["Location"]).get_data(as_text=True)
    assert 'value="2026-12-05"' in page
    assert "Logged a loss with Alpha" in page
    with app.app_context():
        g = Game.query.one()
        assert (g.date, g.result, g.pod_size, g.turn_count, g.winner_note, g.notes) == \
            (date(2026, 12, 5), "loss", 4, 9, "Sam", "close one")


@pytest.mark.parametrize("bad", [
    {"result": "maybe"}, {"result": ""}, {"pod_size": "1"}, {"pod_size": "11"}, {"pod_size": ""},
    {"turn_count": "0"}, {"turn_count": "abc"}, {"date": "nope"}, {"deck_id": "99999"}, {"deck_id": ""},
])
def test_bad_input_rejected(app, logged_in, decks, bad):
    fields = {"deck_id": decks["a"], **bad}
    r = log(logged_in, **fields)
    assert r.status_code == 302
    assert "Pick a deck" in logged_in.get("/games").get_data(as_text=True)
    with app.app_context():
        assert Game.query.count() == 0


def test_records(logged_in, decks):
    for result in ("win", "win", "loss"):
        log(logged_in, deck_id=decks["a"], result=result)
    log(logged_in, deck_id=decks["b"], result="draw")
    page = logged_in.get("/games").get_data(as_text=True)
    table = page[page.index('class="records"'):page.index("</table>")]
    assert table.index("Alpha") < table.index("Bravo")  # most played first
    assert "<td>2</td><td>1</td><td>0</td><td>67%</td>" in table
    assert "<td>0</td><td>0</td><td>1</td><td>0%</td>" in table
    deck_page = logged_in.get(f"/decks/{decks['a']}").get_data(as_text=True)
    assert '<span class="result win">2 W</span><span class="result loss">1 L</span><span class="result draw">0 D</span>' in deck_page
    assert "No games logged yet" in logged_in.get(f"/decks/{decks['c']}").get_data(as_text=True)


def test_edit_game(app, logged_in, decks):
    log(logged_in, deck_id=decks["a"], result="win", turn_count=7, notes="first")
    with app.app_context():
        game_id = Game.query.one().id
    page = logged_in.get(f"/games/{game_id}/edit").get_data(as_text=True)
    assert f'value="{decks["a"]}" selected' in page
    assert 'value="win" required checked' in page
    assert 'value="7"' in page and ">first</textarea>" in page
    r = logged_in.post(f"/games/{game_id}/edit", data={"date": "2026-12-06", "deck_id": decks["c"], "result": "loss",
                                                         "pod_size": "3", "turn_count": "", "winner_note": "Kim",
                                                         "notes": ""})
    assert r.headers["Location"].endswith("/games")
    with app.app_context():
        g = db.session.get(Game, game_id)
        assert (g.date, g.deck_id, g.result, g.pod_size, g.turn_count, g.winner_note, g.notes) == \
            (date(2026, 12, 6), decks["c"], "loss", 3, None, "Kim", None)


def test_edit_bad_input_keeps_game(app, logged_in, decks):
    log(logged_in, deck_id=decks["a"], result="win")
    with app.app_context():
        game_id = Game.query.one().id
    r = logged_in.post(f"/games/{game_id}/edit", data={"date": "2026-12-06", "deck_id": decks["a"], "result": "nope",
                                                         "pod_size": "4"})
    assert r.headers["Location"].endswith(f"/games/{game_id}/edit")
    with app.app_context():
        assert db.session.get(Game, game_id).result == "win"


def test_edit_missing_game(logged_in):
    assert logged_in.get("/games/999/edit").status_code == 404


def test_delete_game_then_deck_can_be_deleted(app, logged_in, decks):
    log(logged_in, deck_id=decks["a"], result="win")
    with app.app_context():
        game_id = Game.query.one().id
    logged_in.post(f"/decks/{decks['a']}/delete")
    with app.app_context():
        assert db.session.get(Deck, decks["a"]) is not None  # refused while a game exists
    logged_in.post(f"/games/{game_id}/delete")
    logged_in.post(f"/decks/{decks['a']}/delete")
    with app.app_context():
        assert Game.query.count() == 0
        assert db.session.get(Deck, decks["a"]) is None


def test_empty_state(logged_in):
    assert "No games logged yet" in logged_in.get("/games").get_data(as_text=True)


@pytest.mark.parametrize("other,expected", [("2", 2), ("8", 8), ("10", 10)])
def test_other_pod_size(app, logged_in, decks, other, expected):
    log(logged_in, deck_id=decks["a"], pod_size="other", pod_size_other=other)
    with app.app_context():
        assert Game.query.one().pod_size == expected


@pytest.mark.parametrize("other", ["", "1", "11", "abc"])
def test_bad_other_pod_size_rejected(app, logged_in, decks, other):
    log(logged_in, deck_id=decks["a"], pod_size="other", pod_size_other=other)
    with app.app_context():
        assert Game.query.count() == 0


def test_form_defaults_four_players_and_phone_date(logged_in, decks):
    page = logged_in.get("/games").get_data(as_text=True)
    assert 'name="pod_size" value="4" checked' in page
    assert 'data-default-date="1"' in page  # the browser fills in the phone's date
    kept = logged_in.get("/games?date=2026-12-05").get_data(as_text=True)
    assert 'data-default-date' not in kept and 'value="2026-12-05"' in kept


def test_edit_shows_other_pod_size(app, logged_in, decks):
    log(logged_in, deck_id=decks["a"], pod_size="other", pod_size_other="8")
    with app.app_context():
        game_id = Game.query.one().id
    page = logged_in.get(f"/games/{game_id}/edit").get_data(as_text=True)
    assert 'value="other" checked' in page and 'name="pod_size_other" type="number" inputmode="numeric" min="2" max="10" value="8"' in page
    assert '<details class="more" open>' in page
