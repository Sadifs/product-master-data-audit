"""Standardize free-text package quantities into a value plus a base unit of measure.

Base units: EA (count), G (mass), ML (volume), M (length). Contributors write the same
thing many ways ("1 St", "1 Stück", "1pcs", "1 pièce", "20 stuks", "each"), so each
spelling maps to one code.

Assumption: a comma between digits is a decimal separator ("2,835 L" = 2.835 L). In this
dataset every comma-plus-three-digits case checked was a European decimal, not a
thousands separator.
"""
import re

# unit spelling -> (base unit, multiplier to reach the base unit)
UNIT_MAP = {
    # count (English, German, French, Spanish, Dutch, Czech, Russian, Hungarian)
    "st": ("EA", 1), "stk": ("EA", 1), "stck": ("EA", 1), "stück": ("EA", 1), "stuck": ("EA", 1),
    "pc": ("EA", 1), "pcs": ("EA", 1), "piece": ("EA", 1), "pieces": ("EA", 1),
    "pièce": ("EA", 1), "pièces": ("EA", 1), "pieza": ("EA", 1), "piezas": ("EA", 1),
    "un": ("EA", 1), "u": ("EA", 1), "unit": ("EA", 1), "units": ("EA", 1), "unité": ("EA", 1), "unités": ("EA", 1),
    "ea": ("EA", 1), "each": ("EA", 1), "ct": ("EA", 1), "count": ("EA", 1), "satz": ("EA", 1),
    "set": ("EA", 1), "pack": ("EA", 1), "ks": ("EA", 1), "stuks": ("EA", 1), "stuk": ("EA", 1),
    "шт": ("EA", 1), "db": ("EA", 1),
    "pair": ("EA", 1), "paire": ("EA", 1), "paar": ("EA", 1),
    "capsule": ("EA", 1), "capsules": ("EA", 1), "tablet": ("EA", 1), "tablets": ("EA", 1),
    "cigarette": ("EA", 1), "cigarettes": ("EA", 1),
    # mass
    "mg": ("G", 0.001), "g": ("G", 1), "gr": ("G", 1), "gram": ("G", 1), "grams": ("G", 1),
    "kg": ("G", 1000), "oz": ("G", 28.349523125), "lb": ("G", 453.59237), "lbs": ("G", 453.59237),
    # volume
    "ml": ("ML", 1), "cl": ("ML", 10), "dl": ("ML", 100), "l": ("ML", 1000),
    "liter": ("ML", 1000), "litre": ("ML", 1000), "liters": ("ML", 1000), "litres": ("ML", 1000),
    "fl oz": ("ML", 29.5735295625),
    # length
    "m": ("M", 1), "cm": ("M", 0.01), "mm": ("M", 0.001),
}
METRIC_UNITS = {"mg", "g", "gr", "gram", "grams", "kg", "ml", "cl", "dl", "l", "liter", "litre",
                "liters", "litres", "m", "cm", "mm"}

_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT = r"(fl oz|[a-zà-ÿа-я]+)"
_MULTI = re.compile(rf"^{_NUM}\s*[x×]\s*{_NUM}\s*{_UNIT}\.?$")
_SINGLE = re.compile(rf"^{_NUM}\s*{_UNIT}\.?$")
_BARE = re.compile(rf"^{_NUM}$")


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _parse_simple(text: str):
    """Parse text with no parentheses. Returns (value, base, status, unit_spelling)."""
    if text in UNIT_MAP:
        base, mult = UNIT_MAP[text]
        if base == "EA":                       # "each" alone means one item
            return (1.0, base, "PARSED", text)
        return (None, None, "UNPARSEABLE", None)   # "kg" alone has no amount
    m = _MULTI.match(text)
    if m and m.group(3) in UNIT_MAP:
        base, mult = UNIT_MAP[m.group(3)]
        return (_num(m.group(1)) * _num(m.group(2)) * mult, base, "PARSED", m.group(3))
    m = _SINGLE.match(text)
    if m and m.group(2) in UNIT_MAP:
        base, mult = UNIT_MAP[m.group(2)]
        return (_num(m.group(1)) * mult, base, "PARSED", m.group(2))
    m = _BARE.match(text)
    if m:
        return (_num(m.group(1)), None, "NO_UNIT", None)
    return (None, None, "UNPARSEABLE", None)


def parse_quantity(raw):
    """Return (value, base_unit, status). Status is PARSED, ZERO, NO_UNIT, UNPARSEABLE, or MISSING.

    If the text has a parenthetical, e.g. "23oz (652g)" or "100 pièces (0.5 kg)":
      - same kind of unit on both sides: use the metric side (652 G)
      - different kinds of unit: keep the main quantity outside the parentheses (100 EA)
      - only one side parses: use that side
    """
    if raw is None or str(raw).strip() == "":
        return (None, None, "MISSING")
    value, base, status = _parse_with_parentheses(str(raw).strip().lower())
    if status in ("PARSED", "NO_UNIT") and value == 0:
        return (0.0, base, "ZERO")              # a product can't contain nothing
    return (value, base, status)


def _parse_with_parentheses(text: str):
    paren = re.search(r"\(([^)]*)\)", text)
    if not paren:
        return _parse_simple(text)[:3]
    outer = _parse_simple(re.sub(r"\([^)]*\)", "", text).strip())
    inner = _parse_simple(paren.group(1).strip())
    if outer[2] == "PARSED" and inner[2] == "PARSED":
        if outer[1] == inner[1] and inner[3] in METRIC_UNITS and outer[3] not in METRIC_UNITS:
            return inner[:3]
        return outer[:3]
    if outer[2] == "PARSED":
        return outer[:3]
    if inner[2] == "PARSED":
        return inner[:3]
    return outer[:3]
