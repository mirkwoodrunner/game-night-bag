from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from . import bag
from .extensions import db
from .models import Deck, Token
from .scryfall import display_labels

bp = Blueprint("bag", __name__, url_prefix="/bag")


def _active_or_redirect():
    session = bag.active_session()
    if session is None:
        flash("No game night is running. Start one first.", "error")
    return session


@bp.get("")
def index():
    session = bag.active_session()
    if session is None:
        return render_template("bag/start.html", today=date.today().isoformat())
    decks = bag.packed_decks(session)
    checklist = bag.token_checklist(session)
    labels = display_labels([t for t, _, _ in checklist])
    packed_count = sum(1 for _, _, packed in checklist if packed)
    return render_template("bag/index.html", session=session, decks=decks, checklist=checklist, labels=labels,
                           packed_count=packed_count, unresolved=bag.decks_with_unresolved_cards(session))


@bp.post("/start")
def start():
    try:
        on_date = date.fromisoformat(request.form.get("date") or date.today().isoformat())
    except ValueError:
        flash("That date didn't look right.", "error")
        return redirect(url_for("bag.index"))
    try:
        bag.start_session(on_date, request.form.get("notes"))
    except bag.BagError as e:
        flash(str(e), "error")
        return redirect(url_for("bag.index"))
    db.session.commit()
    return redirect(url_for("bag.choose_decks"))


@bp.route("/decks", methods=["GET", "POST"])
def choose_decks():
    session = _active_or_redirect()
    if session is None:
        return redirect(url_for("bag.index"))
    if request.method == "POST":
        bag.set_decks(session, request.form.getlist("deck_id"))
        db.session.commit()
        return redirect(url_for("bag.index"))
    packed = {d.id for d in bag.packed_decks(session)}
    decks = Deck.query.order_by(func.lower(Deck.name)).all()
    return render_template("bag/decks.html", decks=decks, packed=packed)


@bp.post("/decks/<int:deck_id>/remove")
def remove_deck(deck_id):
    session = _active_or_redirect()
    if session is not None:
        bag.remove_deck(session, deck_id)
        db.session.commit()
    return redirect(url_for("bag.index"))


@bp.post("/tokens/<oracle_id>")
def toggle_token(oracle_id):
    """Check or uncheck a token. Answers JSON for the page's script, or redirects without it."""
    session = bag.active_session()
    wants_json = request.headers.get("Accept") == "application/json"
    if session is None:
        if wants_json:
            return jsonify(error="No game night is running."), 409
        return redirect(url_for("bag.index"))
    db.session.get(Token, oracle_id) or abort(404)
    packed = request.form.get("packed") == "1"
    bag.set_packed(session, oracle_id, packed)
    db.session.commit()
    if wants_json:
        return jsonify(oracle_id=oracle_id, packed=packed)
    return redirect(url_for("bag.index") + f"#t-{oracle_id}")


@bp.post("/end")
def end():
    session = bag.active_session()
    if session is not None:
        bag.end_session(session)
        db.session.commit()
        flash("Game night ended.", "ok")
    return redirect(url_for("bag.index"))
