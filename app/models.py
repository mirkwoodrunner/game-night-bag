from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Deck(db.Model):
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    commander: Mapped[str | None] = mapped_column(Text)
    moxfield_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    moxfield_url: Mapped[str | None] = mapped_column(String(300))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    moxfield_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Moxfield's lastUpdatedAtUtc
    moxfield_missing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # set when gone from the sync
    decklist_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DeckCard(db.Model):
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("deck.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    oracle_id: Mapped[str | None] = mapped_column(String(36))
    is_commander: Mapped[bool] = mapped_column(Boolean, default=False)


class Card(db.Model):
    """Cache of Scryfall card lookups."""
    oracle_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    lookup_key: Mapped[str] = mapped_column(String(200), index=True)  # see app/names.py
    type_line: Mapped[str | None] = mapped_column(String(300))
    related_tokens: Mapped[list] = mapped_column(JSON, default=list)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Token(db.Model):
    oracle_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    label: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(200))
    type_line: Mapped[str | None] = mapped_column(String(300))
    power: Mapped[str | None] = mapped_column(String(10))
    toughness: Mapped[str | None] = mapped_column(String(10))
    colors: Mapped[list] = mapped_column(JSON, default=list)
    oracle_text: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))


class DeckToken(db.Model):
    deck_id: Mapped[int] = mapped_column(ForeignKey("deck.id", ondelete="CASCADE"), primary_key=True)
    token_oracle_id: Mapped[str] = mapped_column(ForeignKey("token.oracle_id"), primary_key=True)
    source_cards: Mapped[list] = mapped_column(JSON, default=list)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)


class BagSession(db.Model):
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class BagDeck(db.Model):
    session_id: Mapped[int] = mapped_column(ForeignKey("bag_session.id", ondelete="CASCADE"), primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("deck.id", ondelete="CASCADE"), primary_key=True)


class BagTokenPacked(db.Model):
    session_id: Mapped[int] = mapped_column(ForeignKey("bag_session.id", ondelete="CASCADE"), primary_key=True)
    token_oracle_id: Mapped[str] = mapped_column(ForeignKey("token.oracle_id"), primary_key=True)


class Game(db.Model):
    __table_args__ = (CheckConstraint("result IN ('win', 'loss', 'draw')", name="game_result_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    deck_id: Mapped[int] = mapped_column(ForeignKey("deck.id"), index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("bag_session.id", ondelete="SET NULL"))
    result: Mapped[str] = mapped_column(String(10))
    pod_size: Mapped[int] = mapped_column(Integer)
    turn_count: Mapped[int | None] = mapped_column(Integer)
    winner_note: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
