import pytest

from pmda.quantity import parse_quantity


@pytest.mark.parametrize("raw", ["1 St", "1 Stück", "1pcs", "1 pièce", "1 pcs", "each", "1 un", "1 Satz"])
def test_count_variants_all_become_one_each(raw):
    assert parse_quantity(raw) == (1.0, "EA", "PARSED")


@pytest.mark.parametrize("raw,expected", [
    ("500 ml", (500.0, "ML", "PARSED")),
    ("500ml", (500.0, "ML", "PARSED")),
    ("0.75 l", (750.0, "ML", "PARSED")),
    ("0,75 L", (750.0, "ML", "PARSED")),
    ("75 cl", (750.0, "ML", "PARSED")),
    ("1 kg", (1000.0, "G", "PARSED")),
    ("250g", (250.0, "G", "PARSED")),
    ("2 x 500 ml", (1000.0, "ML", "PARSED")),
    ("12 Stück", (12.0, "EA", "PARSED")),
])
def test_units_are_converted_to_base_units(raw, expected):
    value, uom, status = parse_quantity(raw)
    assert (round(value, 6), uom, status) == expected


def test_number_without_unit_is_flagged():
    assert parse_quantity("20") == (20.0, None, "NO_UNIT")


def test_missing_and_unparseable():
    assert parse_quantity(None) == (None, None, "MISSING")
    assert parse_quantity("  ") == (None, None, "MISSING")
    assert parse_quantity("large family size") == (None, None, "UNPARSEABLE")


def test_parenthetical_metric_value_is_used_and_pairs_count_as_one():
    value, uom, status = parse_quantity("23oz (652g)")
    assert (round(value, 1), uom, status) == (652.0, "G", "PARSED")
    assert parse_quantity("1 paire") == (1.0, "EA", "PARSED")
    assert parse_quantity("1pair") == (1.0, "EA", "PARSED")


def test_parentheses_only_override_when_same_kind_of_unit():
    # a count with its weight in parentheses keeps the count
    assert parse_quantity("100 pièces (0.5 kg)") == (100.0, "EA", "PARSED")
    # a weight with a volume in parentheses keeps the weight
    assert parse_quantity("750 g (500 ml)") == (750.0, "G", "PARSED")
    # a US unit with its metric equivalent uses the metric value
    value, uom, _ = parse_quantity("110 FL OZ (3.25 L)")
    assert (round(value, 1), uom) == (3250.0, "ML")


def test_bare_mass_or_volume_unit_without_a_number_is_unparseable():
    assert parse_quantity("l") == (None, None, "UNPARSEABLE")
    assert parse_quantity("kg") == (None, None, "UNPARSEABLE")
    assert parse_quantity("each") == (1.0, "EA", "PARSED")


@pytest.mark.parametrize("raw,count", [("20 stuks", 20.0), ("1 Paar", 1.0), ("1 шт", 1.0),
                                       ("1 db", 1.0), ("5 Stck", 5.0), ("60 capsules", 60.0)])
def test_more_count_spellings(raw, count):
    assert parse_quantity(raw) == (count, "EA", "PARSED")


def test_length_units_convert_to_meters():
    assert parse_quantity("50 m") == (50.0, "M", "PARSED")
    assert parse_quantity("250 cm") == (2.5, "M", "PARSED")


def test_european_decimal_comma():
    assert parse_quantity("2,835 L") == (2835.0, "ML", "PARSED")


def test_zero_quantity_is_its_own_status():
    assert parse_quantity("0 g") == (0.0, "G", "ZERO")
    assert parse_quantity("0") == (0.0, None, "ZERO")
