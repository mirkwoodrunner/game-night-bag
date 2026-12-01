from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from .decks import card_groups, relookup, replace_cards, unresolved_names
from .extensions import db
from .importers.decklist import parse_decklist
from .models import BagDeck, Deck, DeckCard, DeckToken, Game, Token
from .scryfall import ScryfallError, display_labels

bp = Blueprint("decks", __name__, url_prefix="/decks")


def _deck_or_404(deck_id):
    return db.session.get(Deck, deck_id) or abort(404)


def _save_decklist(deck, text):
    """Parse, store and look up a decklist. Flashes problems for the user."""
    parsed = parse_decklist(text)
    deck.decklist_text = text
    replace_cards(deck, parsed)
    try:
        relookup(deck)
    except ScryfallError as e:
        db.session.commit()  # keep the cards, tokens can be looked up later
        flash(f"Saved, but token lookup failed. {e} Try Re-lookup tokens later.", "error")
        return
    db.session.commit()
    # Unresolved names show on the deck page itself, so no flash for them.
    if parsed.skipped_lines:
        flash("These lines didn't look like cards and were skipped. " + " | ".join(parsed.skipped_lines), "error")


@bp.get("/")
def index():
    decks = Deck.query.order_by(func.lower(Deck.name)).all()
    card_counts = dict(db.session.query(DeckCard.deck_id, func.sum(DeckCard.quantity)).group_by(DeckCard.deck_id))
    token_counts = dict(db.session.query(DeckToken.deck_id, func.count()).group_by(DeckToken.deck_id))
    return render_template("decks/index.html", decks=decks, card_counts=card_counts, token_counts=token_counts)


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        text = request.form.get("decklist", "")
        if not name or not text.strip():
            flash("A deck needs a name and a decklist.", "error")
            return render_template("decks/form.html", name=name, decklist=text), 400
        deck = Deck(name=name)
        db.session.add(deck)
        db.session.flush()
        _save_decklist(deck, text)
        return redirect(url_for("decks.detail", deck_id=deck.id))
    return render_template("decks/form.html", name="", decklist="")


@bp.get("/<int:deck_id>")
def detail(deck_id):
    deck = _deck_or_404(deck_id)
    rows = (db.session.query(DeckToken, Token).join(Token, Token.oracle_id == DeckToken.token_oracle_id)
            .filter(DeckToken.deck_id == deck.id).order_by(func.lower(Token.name), func.lower(Token.label)).all())
    labels = display_labels([t for _, t in rows])
    record = dict(db.session.query(Game.result, func.count()).filter(Game.deck_id == deck.id).group_by(Game.result))
    groups = card_groups(deck)
    card_total = sum(dc.quantity for _, items in groups for dc, _ in items)
    return render_template("decks/detail.html", deck=deck, groups=groups, card_total=card_total, rows=rows,
                           labels=labels, unresolved=unresolved_names(deck), record=record,
                           has_games=bool(record))


@bp.post("/<int:deck_id>/relookup")
def relookup_tokens(deck_id):
    deck = _deck_or_404(deck_id)
    try:
        relookup(deck)
        db.session.commit()
        flash("Tokens looked up again.", "ok")
    except ScryfallError as e:
        db.session.rollback()
        flash(str(e), "error")
    return redirect(url_for("decks.detail", deck_id=deck.id) + "#tokens")


@bp.post("/<int:deck_id>/relookup.json")
def relookup_tokens_json(deck_id):
    """One deck per request for the "Re-lookup all decks" button on the Sync page."""
    deck = _deck_or_404(deck_id)
    try:
        unresolved = relookup(deck)
        db.session.commit()
    except ScryfallError as e:
        db.session.rollback()
        return jsonify(ok=False, error=str(e)), 502
    return jsonify(ok=True, unresolved=len(unresolved))


@bp.post("/<int:deck_id>/delete")
def delete(deck_id):
    deck = _deck_or_404(deck_id)
    if Game.query.filter_by(deck_id=deck.id).count():
        flash("This deck has logged games, so it can't be deleted. Use Keep, stop syncing instead.", "error")
        return redirect(url_for("decks.detail", deck_id=deck.id))
    for model in (DeckToken, DeckCard, BagDeck):
        model.query.filter_by(deck_id=deck.id).delete()
    db.session.delete(deck)
    db.session.commit()
    flash(f"Deleted {deck.name}.", "ok")
    return redirect(url_for("decks.index"))


@bp.post("/<int:deck_id>/unlink")
def unlink(deck_id):
    """Keep the deck as a normal pasted deck. Syncing will no longer touch it."""
    deck = _deck_or_404(deck_id)
    deck.moxfield_id = None
    deck.moxfield_updated_at = None
    deck.moxfield_missing_at = None
    db.session.commit()
    flash(f"{deck.name} is no longer synced from Moxfield.", "ok")
    return redirect(url_for("decks.detail", deck_id=deck.id))
