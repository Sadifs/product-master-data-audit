"""Matching keys used to find brand spelling variants and possible duplicate items."""
import re
import unicodedata

LEGAL_SUFFIXES = {"inc", "llc", "ltd", "gmbh", "sa", "sas", "ag", "co", "corp", "plc", "srl", "bv"}
STOPWORDS = {"the", "of", "a", "an", "and", "de", "la", "le", "les", "der", "die", "das"}


def is_blank(value) -> bool:
    """True for None, NaN / pandas NA, and empty or whitespace-only text."""
    if value is None:
        return True
    try:
        if value != value:          # NaN is the only value not equal to itself
            return True
    except (TypeError, ValueError):   # pandas NA raises on comparison
        return True
    return str(value).strip() == ""


def _fold(text: str) -> str:
    """Lowercase, strip accents, and replace punctuation with spaces."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def primary_brand(brands):
    """The first brand in a comma-separated list, or None."""
    if is_blank(brands):
        return None
    return str(brands).split(",")[0].strip() or None


def brand_key(brand) -> str:
    if is_blank(brand):
        return ""
    words = _fold(str(brand)).split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:   # drop "Inc", "GmbH & Co" only at the end
        words.pop()
    if words:
        return "".join(words)
    # Non-Latin scripts (e.g. Cyrillic, Arabic) vanish when folded to ASCII; keep their letters instead
    return re.sub(r"[\W_]+", "", str(brand).casefold())


def name_key(name) -> str:
    """Order-insensitive key: 'The Starfarers of Catan' and 'Catan Starfarers' match."""
    if is_blank(name):
        return ""
    words = sorted(w for w in _fold(str(name)).split() if w not in STOPWORDS)
    return " ".join(words)
