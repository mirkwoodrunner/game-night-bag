import unicodedata


def front_face(name):
    """Scryfall's collection endpoint finds 'A // B' cards only by 'A'."""
    return name.split(" // ")[0].strip()


def lookup_key(name):
    """Case- and accent-insensitive key for matching card names."""
    decomposed = unicodedata.normalize("NFKD", front_face(name))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()
