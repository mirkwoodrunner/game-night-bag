"""Game night bag: one active session, its packed decks, and the tokens they need."""
from datetime import date

from .extensions import db
from .models import BagDeck, BagSession, BagTokenPacked, Deck, DeckCard, DeckToken, Token


class BagError(Exception):
    pass


def active_session():
    return BagSession.query.filter_by(is_active=True).first()


def start_session(on_date=None, notes=None):
    if active_session():
        raise BagError("A game night is already running. End it before starting another.")
    session = BagSession(date=on_date or date.today(), notes=(notes or "").strip() or None, is_active=True)
    db.session.add(session)
    db.session.flush()
    return session


def end_session(session):
    session.is_active = False
    db.session.flush()


def packed_decks(session):
    return (Deck.query.join(BagDeck, BagDeck.deck_id == Deck.id)
            .filter(BagDeck.session_id == session.id).order_by(db.func.lower(Deck.name)).all())


def set_decks(session, deck_ids):
    """Replace the packed decks with exactly these ids."""
    wanted = {int(i) for i in deck_ids}
    valid = {d for (d,) in db.session.query(Deck.id).filter(Deck.id.in_(wanted))} if wanted else set()
    current = {b.deck_id: b for b in BagDeck.query.filter_by(session_id=session.id)}
    for deck_id, row in current.items():
        if deck_id not in valid:
            db.session.delete(row)
    for deck_id in valid - set(current):
        db.session.add(BagDeck(session_id=session.id, deck_id=deck_id))
    db.session.flush()


def remove_deck(session, deck_id):
    BagDeck.query.filter_by(session_id=session.id, deck_id=deck_id).delete()
    db.session.flush()


def token_checklist(session):
    """One row per token needed by any packed deck, with the decks that need it.

    Hidden tokens are left out. Returns a list of (token, [deck names], packed) sorted by label.
    """
    rows = (db.session.query(Token, Deck.name)
            .join(DeckToken, DeckToken.token_oracle_id == Token.oracle_id)
            .join(Deck, Deck.id == DeckToken.deck_id)
            .join(BagDeck, BagDeck.deck_id == Deck.id)
            .filter(BagDeck.session_id == session.id, DeckToken.hidden.is_(False))
            .all())
    by_token = {}
    for token, deck_name in rows:
        entry = by_token.setdefault(token.oracle_id, (token, []))
        entry[1].append(deck_name)
    packed = {oid for (oid,) in db.session.query(BagTokenPacked.token_oracle_id).filter_by(session_id=session.id)}
    items = [(t, sorted(set(names), key=str.lower), t.oracle_id in packed) for t, names in by_token.values()]
    return sorted(items, key=lambda i: i[0].label.lower())


def set_packed(session, oracle_id, packed):
    row = db.session.get(BagTokenPacked, (session.id, oracle_id))
    if packed and row is None:
        db.session.add(BagTokenPacked(session_id=session.id, token_oracle_id=oracle_id))
    elif not packed and row is not None:
        db.session.delete(row)
    db.session.flush()


def decks_with_unresolved_cards(session):
    """Packed decks with cards Scryfall couldn't find, so their token list may be short."""
    rows = (db.session.query(Deck.name).join(BagDeck, BagDeck.deck_id == Deck.id)
            .join(DeckCard, DeckCard.deck_id == Deck.id)
            .filter(BagDeck.session_id == session.id, DeckCard.oracle_id.is_(None))
            .distinct().all())
    return sorted((name for (name,) in rows), key=str.lower)
