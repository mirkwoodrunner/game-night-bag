from flask import Blueprint, redirect, render_template, request, url_for
from sqlalchemy import func

from . import bag
from .extensions import db
from .models import Deck
from .scryfall import display_labels

bp = Blueprint("bag", __name__, url_prefix="/bag")


@bp.get("")
def index():
    decks = bag.decks_in_bag()
    tokens = bag.tokens_needed()
    labels = display_labels([t for t, _ in tokens])
    return render_template("bag/index.html", decks=decks, tokens=tokens, labels=labels,
                           unresolved=bag.decks_with_unresolved_cards())


@bp.route("/decks", methods=["GET", "POST"])
def choose_decks():
    if request.method == "POST":
        bag.set_decks(request.form.getlist("deck_id"))
        db.session.commit()
        return redirect(url_for("bag.index"))
    in_bag = {d.id for d in bag.decks_in_bag()}
    decks = Deck.query.order_by(func.lower(Deck.name)).all()
    return render_template("bag/decks.html", decks=decks, in_bag=in_bag)


@bp.post("/decks/<int:deck_id>/remove")
def remove_deck(deck_id):
    bag.remove_deck(deck_id)
    db.session.commit()
    return redirect(url_for("bag.index"))
