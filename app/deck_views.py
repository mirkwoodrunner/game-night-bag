import re

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func

from .decks import relookup, replace_cards, unresolved_names
from .extensions import db
from .importers.decklist import parse_decklist
from .models import BagDeck, Deck, DeckCard, DeckToken, Game, Token
from .scryfall import ScryfallError, default_client, display_labels, upsert_token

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
    token_counts = dict(db.session.query(DeckToken.deck_id, func.count()).filter(DeckToken.hidden.is_(False)).group_by(DeckToken.deck_id))
    return render_template("decks/index.html", decks=decks, card_counts=card_counts, token_counts=token_counts)


@bp.route("/new", methods=["GET", "POST"])
def new():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        text = request.form.get("decklist", "")
        if not name or not text.strip():
            flash("A deck needs a name and a decklist.", "error")
            return render_template("decks/form.html", deck=None, name=name, decklist=text), 400
        deck = Deck(name=name)
        db.session.add(deck)
        db.session.flush()
        _save_decklist(deck, text)
        return redirect(url_for("decks.detail", deck_id=deck.id))
    return render_template("decks/form.html", deck=None, name="", decklist="")


@bp.route("/<int:deck_id>/edit", methods=["GET", "POST"])
def edit(deck_id):
    deck = _deck_or_404(deck_id)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        text = request.form.get("decklist", "")
        if not name or not text.strip():
            flash("A deck needs a name and a decklist.", "error")
            return render_template("decks/form.html", deck=deck, name=name, decklist=text), 400
        deck.name = name
        _save_decklist(deck, text)  # always re-parse, so parser fixes apply on save
        db.session.commit()
        return redirect(url_for("decks.detail", deck_id=deck.id))
    return render_template("decks/form.html", deck=deck, name=deck.name, decklist=deck.decklist_text or "")


@bp.get("/<int:deck_id>")
def detail(deck_id):
    deck = _deck_or_404(deck_id)
    cards = DeckCard.query.filter_by(deck_id=deck.id).order_by(DeckCard.is_commander.desc(), func.lower(DeckCard.name)).all()
    rows = (db.session.query(DeckToken, Token).join(Token, Token.oracle_id == DeckToken.token_oracle_id)
            .filter(DeckToken.deck_id == deck.id).order_by(func.lower(Token.name), func.lower(Token.label)).all())
    labels = display_labels([t for _, t in rows])
    record = dict(db.session.query(Game.result, func.count()).filter(Game.deck_id == deck.id).group_by(Game.result))
    return render_template("decks/detail.html", deck=deck, cards=cards, rows=rows, labels=labels,
                           unresolved=unresolved_names(deck), record=record)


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
    return redirect(url_for("decks.detail", deck_id=deck.id))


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


@bp.post("/<int:deck_id>/tokens/<oracle_id>/hide")
def hide_token(deck_id, oracle_id):
    return _set_hidden(deck_id, oracle_id, True)


@bp.post("/<int:deck_id>/tokens/<oracle_id>/unhide")
def unhide_token(deck_id, oracle_id):
    return _set_hidden(deck_id, oracle_id, False)


def _back_to_tokens(deck_id, anchor=None):
    """Deck page, scrolled to a token row (from the form's back_to) or the token list."""
    anchor = anchor or request.form.get("back_to", "")
    if not re.fullmatch(r"token-[A-Za-z0-9-]{1,64}", anchor):
        anchor = "tokens"
    return redirect(url_for("decks.detail", deck_id=deck_id) + "#" + anchor)


def _set_hidden(deck_id, oracle_id, hidden):
    dt = db.session.get(DeckToken, (deck_id, oracle_id)) or abort(404)
    dt.hidden = hidden
    db.session.commit()
    return _back_to_tokens(deck_id)


@bp.post("/<int:deck_id>/tokens/<oracle_id>/remove")
def remove_token(deck_id, oracle_id):
    """Only manual tokens with no source card can be removed. Others get hidden."""
    dt = db.session.get(DeckToken, (deck_id, oracle_id)) or abort(404)
    if not dt.manual or dt.source_cards:
        abort(400)
    db.session.delete(dt)
    db.session.commit()
    return _back_to_tokens(deck_id)


@bp.get("/<int:deck_id>/tokens/search")
def search_tokens(deck_id):
    deck = _deck_or_404(deck_id)
    q = request.args.get("q", "").strip()
    results = []
    if q:
        try:
            results = [upsert_token(c) for c in default_client().search_tokens(q)]
            db.session.commit()
        except ScryfallError as e:
            flash(str(e), "error")
    labels = display_labels(results)
    return render_template("decks/token_search.html", deck=deck, q=q, results=results, labels=labels)


@bp.post("/<int:deck_id>/tokens/add")
def add_token(deck_id):
    deck = _deck_or_404(deck_id)
    oracle_id = request.form.get("oracle_id", "")
    db.session.get(Token, oracle_id) or abort(400)
    dt = db.session.get(DeckToken, (deck.id, oracle_id))
    if dt is None:
        db.session.add(DeckToken(deck_id=deck.id, token_oracle_id=oracle_id, source_cards=[], manual=True, hidden=False))
    else:
        dt.manual = True
        dt.hidden = False
    db.session.commit()
    return _back_to_tokens(deck.id, f"token-{oracle_id}")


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
