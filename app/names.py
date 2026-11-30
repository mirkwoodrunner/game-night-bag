import re
import unicodedata

FACE_SPLIT = re.compile(r"\s*/{1,2}\s*")


def front_face(name):
    """Scryfall's collection endpoint finds 'A // B' cards only by 'A'.

    Some exports write 'A/B' with one slash, so split on that too.
    """
    return FACE_SPLIT.split(name, maxsplit=1)[0].strip()


def lookup_key(name):
    """Case- and accent-insensitive key for matching card names."""
    decomposed = unicodedata.normalize("NFKD", front_face(name))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()
