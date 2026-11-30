"""Parse Moxfield plain text and MTGO decklist exports."""
import re
from dataclasses import dataclass, field

from ..names import lookup_key

HEADER = re.compile(
    r"^(?:about|commanders?|companions?|deck|main(?:board)?|sideboard|maybeboard|considering|tokens?)\s*:?\s*$",
    re.IGNORECASE,
)
SKIPPED_SECTIONS = {"sideboard", "maybeboard", "considering", "tokens", "token", "about"}
CARD = re.compile(
    r"^(?:(?P<qty>\d+)\s*x?\s+)?"          # 1 , 1x , or no quantity
    r"(?P<name>.+?)"
    r"(?:\s+\((?P<set>[A-Za-z0-9]{2,6})\)(?:\s+(?P<cn>\S+))?)?"  # (CMM) 400
    r"(?:\s+\*[A-Za-z]+\*)*"               # *F* *E*
    r"\s*$"
)


@dataclass
class ParsedCard:
    name: str
    quantity: int
    is_commander: bool = False


@dataclass
class ParsedDeck:
    cards: list = field(default_factory=list)
    skipped_lines: list = field(default_factory=list)


def parse_decklist(text):
    deck = ParsedDeck()
    seen = {}
    section = "main"
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            section = "main"  # a blank line ends a section, as in MTGO exports
            continue
        if line.startswith(("#", "//")):
            continue
        if HEADER.match(line):
            section = line.rstrip(":").strip().lower()
            continue
        if section in SKIPPED_SECTIONS:
            continue
        m = CARD.match(line)
        if not m or not m.group("name").strip():
            deck.skipped_lines.append(line)
            continue
        name = m.group("name").strip()
        qty = int(m.group("qty") or 1)
        is_commander = section.startswith("commander")
        key = (lookup_key(name), is_commander)
        if key in seen:
            seen[key].quantity += qty
        else:
            seen[key] = ParsedCard(name=name, quantity=qty, is_commander=is_commander)
            deck.cards.append(seen[key])
    return deck
