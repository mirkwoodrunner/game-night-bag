"""The bag: one permanent list of decks, and the tokens they need."""
from .extensions import db
from .models import BagDeck, Deck, DeckCard, DeckToken, Token


def decks_in_bag():
    return (Deck.query.join(BagDeck, BagDeck.deck_id == Deck.id)
            .order_by(db.func.lower(Deck.name)).all())


def set_decks(deck_ids):
    """Make the bag hold exactly these decks."""
    wanted = {int(i) for i in deck_ids}
    valid = {d for (d,) in db.session.query(Deck.id).filter(Deck.id.in_(wanted))} if wanted else set()
    current = {b.deck_id: b for b in BagDeck.query}
    for deck_id, row in current.items():
        if deck_id not in valid:
            db.session.delete(row)
    for deck_id in valid - set(current):
        db.session.add(BagDeck(deck_id=deck_id))
    db.session.flush()


def remove_deck(deck_id):
    BagDeck.query.filter_by(deck_id=deck_id).delete()
    db.session.flush()


def tokens_needed():
    """One row per token needed by any deck in the bag, with the decks that need it.

    Hidden tokens are left out. Returns (token, [deck names]) sorted by token name, then label.
    """
    rows = (db.session.query(Token, Deck.name)
            .join(DeckToken, DeckToken.token_oracle_id == Token.oracle_id)
            .join(Deck, Deck.id == DeckToken.deck_id)
            .join(BagDeck, BagDeck.deck_id == Deck.id)
            .filter(DeckToken.hidden.is_(False))
            .all())
    by_token = {}
    for token, deck_name in rows:
        by_token.setdefault(token.oracle_id, (token, []))[1].append(deck_name)
    items = [(t, sorted(set(names), key=str.lower)) for t, names in by_token.values()]
    return sorted(items, key=lambda i: (i[0].name.lower(), i[0].label.lower()))


def decks_with_unresolved_cards():
    """Decks in the bag with cards Scryfall couldn't find, so their token list may be short."""
    rows = (db.session.query(Deck.name).join(BagDeck, BagDeck.deck_id == Deck.id)
            .join(DeckCard, DeckCard.deck_id == Deck.id)
            .filter(DeckCard.oracle_id.is_(None)).distinct().all())
    return sorted((name for (name,) in rows), key=str.lower)
