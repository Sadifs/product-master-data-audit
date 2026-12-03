"""GS1 GTIN (barcode) validation.

A GTIN is 8, 12, 13, or 14 digits. The last digit is a check digit computed from the
others, so a single mistyped digit is caught. Codes in the GS1 "restricted circulation"
ranges (prefix 200-299, UPC 02x / 04x, or GTIN-8 starting with 0 or 2) are meant for
in-store or internal use, not globally unique trade items.
"""
import re

VALID_LENGTHS = {8, 12, 13, 14}


def check_digit(body: str) -> int:
    """Return the GS1 check digit for the digits that come before it.

    Starting from the rightmost digit of the body, weights alternate 3, 1, 3, 1...
    The check digit brings the weighted sum up to the next multiple of 10.
    """
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def to_gtin14(code: str) -> str:
    """Pad any valid-length GTIN to the 14-digit form so codes can be compared."""
    return code.zfill(14)


def _is_restricted(code: str) -> bool:
    if len(code) == 8:
        return code[0] in "02"           # GTIN-8 restricted ranges
    as13 = to_gtin14(code)[1:]           # compare everything in 13-digit form
    return as13[0] == "2" or as13[:2] in ("02", "04")


def classify_gtin(code) -> str:
    """Return VALID or the first rule the code breaks."""
    if code is None or str(code).strip() == "":
        return "MISSING"
    code = str(code).strip()
    if not re.fullmatch(r"[0-9]+", code):      # ASCII digits only (isdigit() also accepts e.g. "²")
        return "NON_NUMERIC"
    if len(code) not in VALID_LENGTHS:
        return "INVALID_LENGTH"
    if int(code[-1]) != check_digit(code[:-1]):
        return "INVALID_CHECK_DIGIT"
    if _is_restricted(code):
        return "RESTRICTED_PREFIX"
    return "VALID"
