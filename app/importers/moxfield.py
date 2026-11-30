"""Parse what the bookmarklet sends from Moxfield. Shapes are documented in docs/DECISIONS.md.

The server never calls Moxfield. The bookmarklet fetches in Chris's browser and posts here.
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from .decklist import ParsedCard, ParsedDeck

USERNAME = "mirkwoodrunner"
FORMAT = "commander"
BOARDS = ("commanders", "mainboard")  # sideboard and maybeboard are skipped, as in pasted lists


class MoxfieldFormatError(ValueError):
    """Moxfield's response no longer looks like what we expect."""


@dataclass
class DeckSummary:
    public_id: str
    name: str
    format: str
    updated_at: datetime


@dataclass
class MoxfieldDeck:
    public_id: str
    name: str
    url: str
    updated_at: datetime
    parsed: ParsedDeck


def _require(obj, key, where):
    if not isinstance(obj, dict) or key not in obj:
        raise MoxfieldFormatError(f"Moxfield {where} is missing '{key}'. Moxfield may have changed its data. "
                                  "Pasting decklists still works.")
    return obj[key]


def parse_time(value, where="deck"):
    if not isinstance(value, str):
        raise MoxfieldFormatError(f"Moxfield {where} has an unreadable lastUpdatedAtUtc.")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise MoxfieldFormatError(f"Moxfield {where} has an unreadable lastUpdatedAtUtc: {value}") from e
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_search_items(items):
    """Deck list items from /v2/decks/search-sfw pages. Returns Commander decks only."""
    if not isinstance(items, list):
        raise MoxfieldFormatError("Moxfield deck list was not a list.")
    out = []
    for item in items:
        fmt = _require(item, "format", "deck list item")
        if fmt != FORMAT:
            continue
        out.append(DeckSummary(
            public_id=_require(item, "publicId", "deck list item"),
            name=_require(item, "name", "deck list item"),
            format=fmt,
            updated_at=parse_time(_require(item, "lastUpdatedAtUtc", "deck list item"), "deck list item"),
        ))
    return out


def parse_deck(data):
    """A deck from /v3/decks/all/{publicId}."""
    public_id = _require(data, "publicId", "deck")
    fmt = _require(data, "format", "deck")
    if fmt != FORMAT:
        raise MoxfieldFormatError(f"Deck {public_id} is format '{fmt}', not Commander.")
    boards = _require(data, "boards", "deck")
    parsed = ParsedDeck()
    for board in BOARDS:
        cards = _require(_require(boards, board, "deck boards"), "cards", f"board '{board}'")
        if not isinstance(cards, dict):
            raise MoxfieldFormatError(f"Moxfield board '{board}' cards were not in the expected shape.")
        for entry in cards.values():
            card = _require(entry, "card", f"card in '{board}'")
            parsed.cards.append(ParsedCard(
                name=_require(card, "name", f"card in '{board}'"),
                quantity=int(_require(entry, "quantity", f"card in '{board}'")),
                is_commander=board == "commanders",
            ))
    if not parsed.cards:
        raise MoxfieldFormatError(f"Deck {public_id} has no cards.")
    return MoxfieldDeck(
        public_id=public_id,
        name=_require(data, "name", "deck"),
        url=data.get("publicUrl") or f"https://moxfield.com/decks/{public_id}",
        updated_at=parse_time(_require(data, "lastUpdatedAtUtc", "deck")),
        parsed=parsed,
    )


def decklist_text(parsed):
    """Plain text version, shown on the edit page."""
    commanders = [c for c in parsed.cards if c.is_commander]
    main = sorted((c for c in parsed.cards if not c.is_commander), key=lambda c: c.name.lower())
    lines = []
    if commanders:
        lines += ["Commander"] + [f"{c.quantity} {c.name}" for c in commanders] + [""]
    lines += ["Deck"] + [f"{c.quantity} {c.name}" for c in main]
    return "\n".join(lines)
