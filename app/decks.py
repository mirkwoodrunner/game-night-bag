"""Deck card lists and token lists."""
from datetime import datetime, timezone

from flask import current_app

from .extensions import db
from .models import DeckCard, DeckToken, Token
from .names import lookup_key
from .scryfall import ScryfallError, fill_token_children, resolve_names, via_name


def replace_cards(deck, parsed):
    DeckCard.query.filter_by(deck_id=deck.id).delete()
    for c in parsed.cards:
        db.session.add(DeckCard(deck_id=deck.id, name=c.name, quantity=c.quantity, is_commander=c.is_commander))
    db.session.flush()


def relookup(deck, client=None):
    """Resolve every card, then rebuild auto tokens. Returns names Scryfall couldn't find."""
    cards = DeckCard.query.filter_by(deck_id=deck.id).all()
    found, unresolved = resolve_names([c.name for c in cards], client=client)
    direct = {oid for card in found.values() for oid in card.related_tokens or []}
    try:
        fill_token_children(direct, client=client)
    except ScryfallError as e:  # tokens made by tokens are a bonus. Retried on the next re-lookup.
        current_app.logger.warning("Could not check what tokens make: %s", e)
    hidden = {dt.token_oracle_id for dt in DeckToken.query.filter_by(deck_id=deck.id, hidden=True)}
    sources = {}
    for dc in cards:
        card = found.get(lookup_key(dc.name))
        dc.oracle_id = card.oracle_id if card else None
        if card:
            dc.name = card.name
            for oid in card.related_tokens or []:
                sources.setdefault(oid, []).append(card.name)
                _add_made_by_token(oid, card.name, sources, hidden, {oid})
    commanders = [dc.name for dc in cards if dc.is_commander]
    if commanders:
        deck.commander = " & ".join(commanders)
    _rebuild_tokens(deck, sources)
    deck.updated_at = datetime.now(timezone.utc)
    db.session.flush()
    return unresolved


def _add_made_by_token(oid, card_name, sources, hidden, seen):
    """Tokens made by a token, like Treasure from The Initiative. Skipped when the maker is hidden."""
    maker = db.session.get(Token, oid)
    if oid in hidden or maker is None:
        return
    for child in maker.creates or []:
        if child in seen:
            continue
        sources.setdefault(child, []).append(f"{card_name} (via {via_name(maker)})")
        _add_made_by_token(child, card_name, sources, hidden, seen | {child})


def _rebuild_tokens(deck, sources):
    existing = {dt.token_oracle_id: dt for dt in DeckToken.query.filter_by(deck_id=deck.id)}
    for oid, names in sources.items():
        dt = existing.get(oid)
        if dt is None:
            dt = DeckToken(deck_id=deck.id, token_oracle_id=oid, manual=False, hidden=False)
            db.session.add(dt)
        dt.source_cards = sorted(set(names))
    for oid, dt in existing.items():
        if oid in sources:
            continue
        if dt.manual or dt.hidden:
            dt.source_cards = []  # keep: manual tokens stay, hidden stays hidden
        else:
            db.session.delete(dt)


def unresolved_names(deck):
    return [dc.name for dc in DeckCard.query.filter_by(deck_id=deck.id, oracle_id=None).order_by(DeckCard.name)]
