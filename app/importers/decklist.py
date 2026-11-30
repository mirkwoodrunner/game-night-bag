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
    blocks = [[]]  # main-deck cards, split by blank lines
    header_in_block = False
    any_header = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            section = "main"  # a blank line ends a section, as in MTGO exports
            if blocks[-1] or header_in_block:
                blocks.append([])
            header_in_block = False
            continue
        if line.startswith(("#", "//")):
            continue
        if HEADER.match(line):
            section = line.rstrip(":").strip().lower()
            header_in_block = any_header = True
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
            if section == "main" and not header_in_block:
                blocks[-1].append(seen[key])
    if not any_header:
        _mark_trailing_commanders(deck, blocks)
    return deck


def _mark_trailing_commanders(deck, blocks):
    """MTGO-style exports put the commander last, after a blank line, with no header.

    Only applies when the list has no section headers at all, has an earlier
    block of cards, and the last block is one or two single copies.
    """
    if any(c.is_commander for c in deck.cards):
        return
    blocks = [b for b in blocks if b]
    if len(blocks) < 2:
        return
    last = blocks[-1]
    if 1 <= len(last) <= 2 and all(c.quantity == 1 for c in last):
        for c in last:
            c.is_commander = True
