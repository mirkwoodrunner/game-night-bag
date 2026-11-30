from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from . import bag
from .extensions import db
from .models import Deck, Token
from .scryfall import display_labels

bp = Blueprint("bag", __name__, url_prefix="/bag")


@bp.get("")
def index():
    decks = bag.packed_decks()
    checklist = bag.token_checklist()
    labels = display_labels([t for t, _, _ in checklist])
    packed_count = sum(1 for _, _, packed in checklist if packed)
    return render_template("bag/index.html", decks=decks, checklist=checklist, labels=labels,
                           packed_count=packed_count, unresolved=bag.decks_with_unresolved_cards())


@bp.route("/decks", methods=["GET", "POST"])
def choose_decks():
    if request.method == "POST":
        bag.set_decks(request.form.getlist("deck_id"))
        db.session.commit()
        return redirect(url_for("bag.index"))
    packed = {d.id for d in bag.packed_decks()}
    decks = Deck.query.order_by(func.lower(Deck.name)).all()
    return render_template("bag/decks.html", decks=decks, packed=packed)


@bp.post("/decks/<int:deck_id>/remove")
def remove_deck(deck_id):
    bag.remove_deck(deck_id)
    db.session.commit()
    return redirect(url_for("bag.index"))


@bp.post("/tokens/<oracle_id>")
def toggle_token(oracle_id):
    """Tick or untick a token. Answers JSON for the page's script, or redirects without it."""
    db.session.get(Token, oracle_id) or abort(404)
    packed = request.form.get("packed") == "1"
    bag.set_packed(oracle_id, packed)
    db.session.commit()
    if request.headers.get("Accept") == "application/json":
        return jsonify(oracle_id=oracle_id, packed=packed)
    return redirect(url_for("bag.index") + f"#t-{oracle_id}")
