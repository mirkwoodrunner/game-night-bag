from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from sqlalchemy import case, func

from .extensions import db
from .models import BagDeck, Deck, Game

bp = Blueprint("games", __name__, url_prefix="/games")

RESULTS = ("win", "loss", "draw")
HISTORY_LIMIT = 100


def deck_records():
    """Per-deck wins, losses, draws and games, most played first."""
    wins = func.sum(case((Game.result == "win", 1), else_=0))
    losses = func.sum(case((Game.result == "loss", 1), else_=0))
    draws = func.sum(case((Game.result == "draw", 1), else_=0))
    total = func.count(Game.id)
    rows = (db.session.query(Deck, wins, losses, draws, total)
            .join(Game, Game.deck_id == Deck.id)
            .group_by(Deck.id)
            .order_by(total.desc(), func.lower(Deck.name))
            .all())
    return [{"deck": d, "wins": w, "losses": l, "draws": dr, "games": t, "win_pct": round(100 * w / t)}
            for d, w, l, dr, t in rows]


def _int_or_none(value, low, high):
    value = (value or "").strip()
    if not value:
        return None
    n = int(value)  # ValueError handled by caller
    if not low <= n <= high:
        raise ValueError
    return n


def _deck_choices():
    """Decks in the bag first, then the rest."""
    bag_ids = {b.deck_id for b in BagDeck.query}
    decks = Deck.query.order_by(func.lower(Deck.name)).all()
    return [d for d in decks if d.id in bag_ids], [d for d in decks if d.id not in bag_ids]


def _read_form(f):
    """Validated fields for a Game, or None after flashing the problem."""
    try:
        game_date = date.fromisoformat(f.get("date", ""))
        deck = db.session.get(Deck, int(f.get("deck_id", "")))
        result = f.get("result")
        pod_raw = f.get("pod_size")
        if pod_raw == "other":  # the Players buttons cover 3 to 6, "Other" has its own box
            pod_raw = f.get("pod_size_other")
        pod_size = _int_or_none(pod_raw, 2, 10)
        turn_count = _int_or_none(f.get("turn_count"), 1, 99)
        if deck is None or result not in RESULTS or pod_size is None:
            raise ValueError
    except ValueError:
        flash("Pick a deck and a result, with a pod size from 2 to 10 and turns from 1 to 99.", "error")
        return None
    return {"date": game_date, "deck_id": deck.id, "result": result, "pod_size": pod_size,
            "turn_count": turn_count, "winner_note": f.get("winner_note", "").strip() or None,
            "notes": f.get("notes", "").strip() or None, "_deck_name": deck.name}


@bp.get("")
def index():
    bag_decks, other_decks = _deck_choices()
    history = (db.session.query(Game, Deck.name).join(Deck, Deck.id == Game.deck_id)
               .order_by(Game.date.desc(), Game.created_at.desc()).limit(HISTORY_LIMIT).all())
    try:
        form_date = date.fromisoformat(request.args.get("date", ""))
        default_date = False
    except ValueError:
        form_date = date.today()
        default_date = True  # the page swaps in the phone's own date
    return render_template("games/index.html",
                           bag_decks=bag_decks, other_decks=other_decks,
                           records=deck_records(), history=history, form_date=form_date,
                           total_games=Game.query.count(), history_limit=HISTORY_LIMIT,
                           today=date.today(), default_date=default_date)


@bp.post("")
def log():
    fields = _read_form(request.form)
    if fields is None:
        return redirect(url_for("games.index"))
    deck_name = fields.pop("_deck_name")
    db.session.add(Game(**fields))
    db.session.commit()
    flash(f"Logged a {fields['result']} with {deck_name}.", "ok")
    return redirect(url_for("games.index", date=fields["date"].isoformat()))


@bp.route("/<int:game_id>/edit", methods=["GET", "POST"])
def edit(game_id):
    game = db.session.get(Game, game_id) or abort(404)
    if request.method == "POST":
        fields = _read_form(request.form)
        if fields is None:
            return redirect(url_for("games.edit", game_id=game.id))
        fields.pop("_deck_name")
        for key, value in fields.items():
            setattr(game, key, value)
        db.session.commit()
        flash("Game updated.", "ok")
        return redirect(url_for("games.index"))
    bag_decks, other_decks = _deck_choices()
    return render_template("games/edit.html", game=game, bag_decks=bag_decks, other_decks=other_decks,
                           today=date.today())


@bp.post("/<int:game_id>/delete")
def delete(game_id):
    game = db.session.get(Game, game_id)
    if game is not None:
        db.session.delete(game)
        db.session.commit()
        flash("Game deleted.", "ok")
    return redirect(url_for("games.index"))
