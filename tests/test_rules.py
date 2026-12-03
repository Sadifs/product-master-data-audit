import pandas as pd

from pmda.rules import run_rules


def _items():
    return pd.DataFrame([
        # clean item
        {"code": "4006381333931", "product_name": "Highlighter", "brands_en": "Stabilo",
         "main_category_en": "Office supplies", "quantity": "1 pcs"},
        # same GTIN written as UPC-A (12) and EAN-13 (13) -> duplicate after padding
        {"code": "036000291452", "product_name": "Tissues", "brands_en": "Kleenex",
         "main_category_en": "Tissue products", "quantity": "1 pcs"},
        {"code": "0036000291452", "product_name": "Tissues", "brands_en": "KLEENEX",
         "main_category_en": "Tissue products", "quantity": "1 Stück"},
        # bad check digit, missing name, untranslated category, no unit
        {"code": "4006381333932", "product_name": None, "brands_en": None,
         "main_category_en": "fr:hard-covering-products", "quantity": "20"},
        # reordered title, same brand and size, different barcode -> possible duplicate
        {"code": "96385074", "product_name": "The Starfarers of Catan", "brands_en": "Kosmos",
         "main_category_en": "Board games", "quantity": "1 St"},
        {"code": "5901234123457", "product_name": "Catan Starfarers", "brands_en": "Kosmos",
         "main_category_en": "Board games", "quantity": "1 pièce"},
    ])


def _rules_for(exc, code):
    return set(exc.loc[exc["code"] == code, "rule"])


def test_clean_item_has_no_exceptions():
    exc, _ = run_rules(_items())
    assert _rules_for(exc, "4006381333931") == set()


def test_duplicate_gtin_after_padding():
    exc, _ = run_rules(_items())
    assert "DUPLICATE_GTIN" in _rules_for(exc, "036000291452")
    assert "DUPLICATE_GTIN" in _rules_for(exc, "0036000291452")


def test_brand_variant_flagged_with_standard_spelling():
    exc, clean = run_rules(_items())
    row = exc[exc["code"].isin(["036000291452", "0036000291452"]) & (exc["rule"] == "BRAND_VARIANT")]
    assert len(row) == 1                     # exactly one of the two spellings gets standardized
    assert "Kleenex" in row["suggested_fix"].iloc[0] or "KLEENEX" in row["suggested_fix"].iloc[0]
    assert clean["std_brand"].dropna().str.lower().eq("kleenex").sum() >= 1


def test_bad_record_gets_every_issue():
    exc, _ = run_rules(_items())
    rules = _rules_for(exc, "4006381333932")
    assert {"INVALID_CHECK_DIGIT", "MISSING_PRODUCT_NAME", "MISSING_BRAND",
            "UNTRANSLATED_CATEGORY", "QUANTITY_NO_UNIT"} <= rules


def test_possible_duplicate_items():
    exc, _ = run_rules(_items())
    assert "POSSIBLE_DUPLICATE" in _rules_for(exc, "96385074")


def test_clean_output_standardizes_units_and_excludes_blocking_records():
    _, clean = run_rules(_items())
    assert "4006381333932" not in set(clean["code"])          # invalid barcode is blocking
    row = clean[clean["code"] == "96385074"].iloc[0]
    assert (row["std_quantity"], row["std_uom"]) == (1.0, "EA")


def test_brand_variant_never_suggests_blank_and_prefers_capitalized_spelling():
    df = pd.DataFrame([
        {"code": "4006381333931", "product_name": "A", "brands_en": "presto", "main_category_en": "X", "quantity": "1 pcs"},
        {"code": "036000291452", "product_name": "B", "brands_en": "Presto", "main_category_en": "X", "quantity": "1 pcs"},
        {"code": "96385074", "product_name": "C", "brands_en": ".", "main_category_en": "X", "quantity": "1 pcs"},
    ])
    exc, _ = run_rules(df)
    fixes = exc.loc[exc["rule"] == "BRAND_VARIANT", "suggested_fix"].tolist()
    assert fixes == ["Standardize brand to 'Presto' after confirming it is the same brand"]


def test_display_spelling_beats_more_common_tag_spelling():
    rows = [{"code": c, "product_name": n, "brands_en": b, "main_category_en": "X", "quantity": "1 pcs"}
            for c, n, b in [("4006381333931", "A", "great-value"), ("036000291452", "B", "great-value"),
                            ("5901234123457", "C", "great-value"), ("96385074", "D", "Great Value")]]
    exc, _ = run_rules(pd.DataFrame(rows))
    fixes = set(exc.loc[exc["rule"] == "BRAND_VARIANT", "suggested_fix"])
    assert fixes == {"Standardize brand to 'Great Value' after confirming it is the same brand"}


def test_possible_duplicate_requires_a_brand():
    rows = [{"code": c, "product_name": "WC reiniger", "brands_en": None, "main_category_en": "X", "quantity": "750 ml"}
            for c in ["4006381333931", "5901234123457"]]
    exc, _ = run_rules(pd.DataFrame(rows))
    assert "POSSIBLE_DUPLICATE" not in set(exc["rule"])


def test_possible_duplicate_requires_a_known_size():
    rows = [{"code": c, "product_name": "Glue stick", "brands_en": "UHU", "main_category_en": "X", "quantity": None}
            for c in ["4006381333931", "5901234123457"]]
    exc, _ = run_rules(pd.DataFrame(rows))
    assert "POSSIBLE_DUPLICATE" not in set(exc["rule"])


def test_invalid_barcodes_are_not_used_for_duplicate_checks():
    rows = [{"code": c, "product_name": "Glue stick", "brands_en": "UHU", "main_category_en": "X", "quantity": "1 pcs"}
            for c in ["4006381333932", "5901234123457"]]          # first has a bad check digit
    exc, _ = run_rules(pd.DataFrame(rows))
    assert "POSSIBLE_DUPLICATE" not in set(exc["rule"])


def test_books_and_magazines_categories_are_not_placeholders():
    rows = [{"code": "4006381333931", "product_name": "Magazine", "brands_en": "Hearst",
             "main_category_en": "Printed publications", "quantity": "1 pcs"}]
    exc, _ = run_rules(pd.DataFrame(rows))
    assert "PLACEHOLDER_CATEGORY" not in set(exc["rule"])


def test_missing_barcode_is_reported_as_missing_and_brand_field_name_matches_source():
    rows = [{"code": None, "product_name": "Thing", "brands_en": None, "main_category_en": "X", "quantity": "1 pcs"}]
    exc, _ = run_rules(pd.DataFrame(rows))
    assert "MISSING" in set(exc["rule"])
    assert set(exc.loc[exc["rule"] == "MISSING_BRAND", "field"]) == {"brands_en"}


def test_missing_brand_as_real_data_stores_it_is_not_treated_as_a_brand():
    # Real data loads as pandas string columns, where a gap is NaN rather than None
    df = pd.DataFrame({"code": ["4006381333931", "5901234123457"], "product_name": ["Waschmittel"] * 2,
                       "brands_en": [None, None], "main_category_en": ["X"] * 2, "quantity": ["1pcs"] * 2},
                      dtype="string")
    exc, _ = run_rules(df)
    assert "POSSIBLE_DUPLICATE" not in set(exc["rule"])
    assert set(exc["rule"]) == {"MISSING_BRAND"}


def test_zero_quantity_is_flagged():
    rows = [{"code": "4006381333931", "product_name": "A", "brands_en": "B", "main_category_en": "X", "quantity": "0 g"}]
    exc, _ = run_rules(pd.DataFrame(rows))
    assert set(exc["rule"]) == {"QUANTITY_ZERO"}


def test_clean_master_only_carries_a_quantity_when_it_has_a_unit():
    rows = [{"code": "4006381333931", "product_name": "A", "brands_en": "B", "main_category_en": "X", "quantity": "20"},
            {"code": "5901234123457", "product_name": "C", "brands_en": "D", "main_category_en": "X",
             "quantity": "115 PACs, 1.55 kg (3.41 lb)"}]
    _, clean = run_rules(pd.DataFrame(rows))
    no_unit = clean[clean["code"] == "4006381333931"].iloc[0]
    assert pd.isna(no_unit["std_quantity"]) and pd.isna(no_unit["std_uom"])
    converted = clean[clean["code"] == "5901234123457"].iloc[0]
    assert converted["std_quantity"] == 1546.75          # rounded to 3 decimals


def test_review_list_never_cuts_a_barcode_in_half():
    from pmda.gtin import check_digit
    bodies = [f"400638133{n:03d}" for n in range(15)]
    codes = [b + str(check_digit(b)) for b in bodies]          # 15 valid 13-digit barcodes
    rows = [{"code": c, "product_name": "Glue stick", "brands_en": "UHU", "main_category_en": "X", "quantity": "1 pcs"}
            for c in codes]
    exc, _ = run_rules(pd.DataFrame(rows))
    fixes = exc.loc[exc["rule"] == "POSSIBLE_DUPLICATE", "suggested_fix"].tolist()
    assert len(fixes) == 15
    for fix in fixes:
        listed = fix.replace("Review against ", "").split(";")[0].split(" and ")[0].split(", ")
        assert all(c in codes for c in listed), fix          # every listed code is a whole barcode
        assert "more" in fix                                  # 14 others are summarized, not all listed
