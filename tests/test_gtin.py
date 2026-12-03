from pmda.gtin import check_digit, classify_gtin, to_gtin14


def test_check_digit_known_examples():
    # Published GS1 examples
    assert check_digit("400638133393") == 1      # EAN-13 4006381333931
    assert check_digit("03600029145") == 2       # UPC-A 036000291452
    assert check_digit("9638507") == 4           # EAN-8 96385074


def test_to_gtin14_pads_left_with_zeros():
    assert to_gtin14("036000291452") == "00036000291452"
    assert to_gtin14("96385074") == "00000096385074"


def test_valid_codes():
    assert classify_gtin("4006381333931") == "VALID"
    assert classify_gtin("036000291452") == "VALID"
    assert classify_gtin("96385074") == "VALID"


def test_bad_check_digit():
    assert classify_gtin("4006381333932") == "INVALID_CHECK_DIGIT"


def test_bad_format():
    assert classify_gtin("12345") == "INVALID_LENGTH"
    assert classify_gtin("40063813339X1") == "NON_NUMERIC"
    assert classify_gtin("") == "MISSING"
    assert classify_gtin(None) == "MISSING"


def test_restricted_circulation_prefix():
    # GS1 prefix 200-299 is reserved for in-store / internal codes, not trade items
    code = "200000000000"
    full = code + str(check_digit(code))
    assert classify_gtin(full) == "RESTRICTED_PREFIX"


def test_only_ascii_digits_count_as_numeric():
    assert classify_gtin("4006381333931") == "VALID"
    assert classify_gtin("400638133393²") == "NON_NUMERIC"       # superscript two
    assert classify_gtin("٤٠٠٦٣٨١٣٣٣٩٣١") == "NON_NUMERIC"       # Arabic-Indic digits
