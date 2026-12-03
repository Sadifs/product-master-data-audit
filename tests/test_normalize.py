from pmda.normalize import brand_key, name_key, primary_brand


def test_brand_key_ignores_case_accents_punctuation_and_legal_suffixes():
    assert brand_key("ASUS") == brand_key("Asus") == brand_key("asus ")
    assert brand_key("L'Oréal") == brand_key("loreal")
    assert brand_key("Procter & Gamble Inc.") == brand_key("procter gamble")
    assert brand_key(None) == ""


def test_primary_brand_takes_first_listed():
    assert primary_brand("capcom,gamecube,ubisoft") == "capcom"
    assert primary_brand(None) is None


def test_name_key_matches_reordered_titles():
    assert name_key("The Starfarers of Catan") == name_key("Catan Starfarers")
    assert name_key("Catan Starfarers Duel") != name_key("Catan Starfarers")
    assert name_key(None) == ""


def test_non_latin_brands_keep_a_usable_key():
    assert brand_key("найк") != ""
    assert brand_key("Найк") == brand_key("найк")
    assert brand_key(".") == ""          # punctuation only is not a brand


def test_keys_treat_nan_as_blank():
    nan = float("nan")
    assert brand_key(nan) == ""
    assert name_key(nan) == ""
    assert primary_brand(nan) is None


def test_legal_suffixes_are_removed_only_at_the_end():
    assert brand_key("AG Jeans") == "agjeans"
    assert brand_key("SA Gold") == "sagold"
    assert brand_key("Kosmos GmbH & Co") == brand_key("Kosmos")
    assert brand_key("Inc") == "inc"             # a brand that is only a suffix word keeps it
