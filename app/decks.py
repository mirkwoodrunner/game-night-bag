"""Deck card lists and token lists."""
from datetime import datetime, timezone

from flask import current_app

from .extensions import db
from .models import Card, DeckCard, DeckToken, Token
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
    sources = {}
    for dc in cards:
        card = found.get(lookup_key(dc.name))
        dc.oracle_id = card.oracle_id if card else None
        if card:
            dc.name = card.name
            for oid in card.related_tokens or []:
                sources.setdefault(oid, []).append(card.name)
                _add_made_by_token(oid, card.name, sources, {oid})
    commanders = [dc.name for dc in cards if dc.is_commander]
    if commanders:
        deck.commander = " & ".join(commanders)
    _rebuild_tokens(deck, sources)
    deck.updated_at = datetime.now(timezone.utc)
    db.session.flush()
    return unresolved


def _add_made_by_token(oid, card_name, sources, seen):
    """Tokens made by a token, like Treasure from The Initiative."""
    maker = db.session.get(Token, oid)
    if maker is None:
        return
    for child in maker.creates or []:
        if child in seen:
            continue
        sources.setdefault(child, []).append(f"{card_name} (via {via_name(maker)})")
        _add_made_by_token(child, card_name, sources, seen | {child})


def _rebuild_tokens(deck, sources):
    """The deck's tokens become exactly what its cards make."""
    existing = {dt.token_oracle_id: dt for dt in DeckToken.query.filter_by(deck_id=deck.id)}
    for oid, names in sources.items():
        dt = existing.get(oid)
        if dt is None:
            dt = DeckToken(deck_id=deck.id, token_oracle_id=oid)
            db.session.add(dt)
        dt.source_cards = sorted(set(names))
    for oid, dt in existing.items():
        if oid not in sources:
            db.session.delete(dt)


def unresolved_names(deck):
    return [dc.name for dc in DeckCard.query.filter_by(deck_id=deck.id, oracle_id=None).order_by(DeckCard.name)]


# Card list groups, in the order the deck page shows them. Only the front face's type counts.
# Lands come first unless they are also creatures (Urza's Saga is a Land, Dryad Arbor a Creature),
# then the first match in this list, so an artifact creature is a Creature.
CARD_TYPES = ["Creature", "Planeswalker", "Battle", "Instant", "Sorcery", "Artifact", "Enchantment", "Land"]


def card_type(type_line):
    front = (type_line or "").split(" // ")[0]
    if "Land" in front and "Creature" not in front:
        return "Land"
    return next((t for t in CARD_TYPES if t in front), "Other")


def card_groups(deck):
    """[(group name, [(DeckCard, Card or None)])] sorted by name. Commanders and not-found cards get their own groups."""
    rows = (db.session.query(DeckCard, Card).outerjoin(Card, Card.oracle_id == DeckCard.oracle_id)
            .filter(DeckCard.deck_id == deck.id).all())
    groups = {}
    for dc, card in sorted(rows, key=lambda r: r[0].name.lower()):
        if dc.is_commander:
            name = "Commander"
        elif card is None:
            name = "Not found"
        else:
            name = card_type(card.type_line)
        groups.setdefault(name, []).append((dc, card))
    order = ["Commander", *CARD_TYPES, "Other", "Not found"]
    return [(name, groups[name]) for name in order if name in groups]
