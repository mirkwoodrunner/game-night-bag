from app.importers.decklist import parse_decklist


def names(deck):
    return [(c.quantity, c.name, c.is_commander) for c in deck.cards]


def test_quantity_forms():
    d = parse_decklist("1 Sol Ring\n2x Island\n3 x Forest\nCommand Tower")
    assert names(d) == [(1, "Sol Ring", False), (2, "Island", False), (3, "Forest", False), (1, "Command Tower", False)]


def test_set_collector_and_foil():
    d = parse_decklist("1 Sol Ring (CMM) 400 *F*\n1 Arcane Signet (M3C) 283a *E*\n1 Lim-Dûl's Vault (ALL)")
    assert names(d) == [(1, "Sol Ring", False), (1, "Arcane Signet", False), (1, "Lim-Dûl's Vault", False)]


def test_split_and_double_faced_names():
    d = parse_decklist("1 Fable of the Mirror-Breaker // Reflection of Kiki-Jiki (NEO) 141\n1 Fire // Ice")
    assert names(d) == [(1, "Fable of the Mirror-Breaker // Reflection of Kiki-Jiki", False), (1, "Fire // Ice", False)]


def test_moxfield_sections():
    text = "Commander\n1 Toph, the First Metalbender\n\nDeck\n1 Sol Ring\n\nMaybeboard\n1 Mox Opal\n"
    assert names(parse_decklist(text)) == [(1, "Toph, the First Metalbender", True), (1, "Sol Ring", False)]


def test_mtgo_sections():
    text = "COMMANDER:\n1 Toph, the First Metalbender\n\n1 Sol Ring\n\nSIDEBOARD:\n1 Swords to Plowshares\n"
    d = parse_decklist(text)
    assert names(d) == [(1, "Toph, the First Metalbender", True), (1, "Sol Ring", False)]


def test_sideboard_skipped_then_blank_line_returns_to_main():
    d = parse_decklist("1 Sol Ring\nSideboard\n1 Swords to Plowshares\n\n1 Arcane Signet")
    assert names(d) == [(1, "Sol Ring", False), (1, "Arcane Signet", False)]


def test_partner_commanders_and_blank_line_ends_section():
    d = parse_decklist("Commanders\n1 Thrasios, Triton Hero\n1 Tymna the Weaver\n\n1 Sol Ring")
    assert [c.is_commander for c in d.cards] == [True, True, False]


def test_duplicates_merge_and_comments_skip():
    d = parse_decklist("// my deck\n# note\n1 Island\n2 island")
    assert names(d) == [(3, "Island", False)]


def test_empty_input():
    assert parse_decklist("").cards == []
    assert parse_decklist(None).cards == []


def test_commander_after_blank_line_without_header():
    d = parse_decklist("1 Sol Ring\n5 Island\n\n1 Q, Your Illustrious Host")
    assert names(d) == [(1, "Sol Ring", False), (5, "Island", False), (1, "Q, Your Illustrious Host", True)]


def test_two_trailing_partners_become_commanders():
    d = parse_decklist("1 Sol Ring\n\n1 Thrasios, Triton Hero\n1 Tymna the Weaver\n")
    assert [c.is_commander for c in d.cards] == [False, True, True]


def test_trailing_block_ignored_when_header_used():
    d = parse_decklist("Commander\n1 Toph, the First Metalbender\n\n1 Sol Ring\n\n1 Arcane Signet")
    assert [c.is_commander for c in d.cards] == [True, False, False]


def test_trailing_block_needs_earlier_cards_and_small_size():
    assert not any(c.is_commander for c in parse_decklist("1 Sol Ring").cards)
    assert not any(c.is_commander for c in parse_decklist("1 Sol Ring\n\n1 A\n1 B\n1 C").cards)
    assert not any(c.is_commander for c in parse_decklist("1 Sol Ring\n\n4 Island").cards)
    # A trailing sideboard is skipped, not promoted.
    assert not any(c.is_commander for c in parse_decklist("1 Sol Ring\n\nSideboard\n1 Negate").cards)


def test_single_slash_room_names_parse_whole():
    assert names(parse_decklist("1 Bottomless Pool/Locker Room")) == [(1, "Bottomless Pool/Locker Room", False)]
