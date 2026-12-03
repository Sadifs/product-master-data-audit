"""Apply the product data standards (docs/data_standards.md) to an item master table.

run_rules(items) returns:
  exceptions: one row per (record, rule broken), with severity and a suggested fix
  clean:      records with no BLOCKING issue, with standardized brand, unit, and quantity
"""
import pandas as pd

from pmda.gtin import classify_gtin, to_gtin14
from pmda.normalize import brand_key, is_blank, name_key, primary_brand
from pmda.quantity import parse_quantity

BLOCKING = "BLOCKING"
WARNING = "WARNING"

# Only values that are clearly not a category. "Published products" and "Printed publications" were checked
# and hold real items (CDs, maps, magazines), so they are valid categories.
PLACEHOLDER_CATEGORIES = {"open-products-facts"}


_blank = is_blank


def _add(rows, code, rule, field, value, severity, fix):
    rows.append({"code": code, "rule": rule, "field": field, "value": value,
                 "severity": severity, "suggested_fix": fix})


def run_rules(items: pd.DataFrame):
    df = items.copy()
    df["code"] = df["code"].map(lambda c: "" if _blank(c) else str(c).strip())
    df["gtin_status"] = df["code"].map(classify_gtin)
    # Only structurally valid barcodes take part in duplicate checks
    df["gtin14"] = [to_gtin14(c) if s in ("VALID", "RESTRICTED_PREFIX") else None
                    for c, s in zip(df["code"], df["gtin_status"])]
    df["brand"] = df["brands_en"].map(lambda b: None if _blank(b) else primary_brand(b))
    df["brand_key"] = df["brand"].map(brand_key)
    df["name_key"] = df["product_name"].map(lambda n: "" if _blank(n) else name_key(n))
    parsed = df["quantity"].map(lambda q: parse_quantity(None if _blank(q) else q))
    df["std_quantity"] = parsed.map(lambda t: t[0])
    df["std_uom"] = parsed.map(lambda t: t[1])
    df["qty_status"] = parsed.map(lambda t: t[2])
    required = ["product_name", "brand", "main_category_en", "quantity"]
    df["completeness"] = df[required].apply(lambda r: sum(not _blank(v) for v in r), axis=1)

    rows = []

    # R1-R3: barcode format, check digit, restricted prefix
    gtin_fix = {
        "MISSING": "Request the GTIN from the supplier before item setup",
        "NON_NUMERIC": "GTINs are digits only; re-key from the package barcode",
        "INVALID_LENGTH": "GTINs must be 8, 12, 13, or 14 digits; confirm with the supplier",
        "INVALID_CHECK_DIGIT": "Check digit fails GS1 formula; likely a typo, re-scan the barcode",
        "RESTRICTED_PREFIX": "Restricted-circulation prefix (in-store or internal code), not a trade item; confirm the real GTIN",
    }
    for code, status in zip(df["code"], df["gtin_status"]):
        if status != "VALID":
            sev = WARNING if status == "RESTRICTED_PREFIX" else BLOCKING
            _add(rows, code, status, "code", code, sev, gtin_fix[status])

    # R4: the same GTIN on more than one record (after padding to 14 digits)
    dup = df[df["gtin14"].notna() & df.duplicated("gtin14", keep=False)]
    for _, group in dup.groupby("gtin14"):
        survivor = group.sort_values("completeness", ascending=False, kind="stable").index[0]   # ties: first record
        for idx, r in group.iterrows():
            if idx == survivor:
                _add(rows, r["code"], "DUPLICATE_GTIN", "code", r["code"], WARNING,
                     f"Keep as surviving record; merge {len(group) - 1} duplicate(s) into it")
            else:
                _add(rows, r["code"], "DUPLICATE_GTIN", "code", r["code"], BLOCKING,
                     f"Merge into surviving record {group.loc[survivor, 'code']}")

    # R5: required attributes
    for column, label, rule, sev in [("product_name", "product_name", "MISSING_PRODUCT_NAME", BLOCKING),
                                     ("brand", "brands_en", "MISSING_BRAND", WARNING),
                                     ("main_category_en", "main_category_en", "MISSING_CATEGORY", WARNING),
                                     ("quantity", "quantity", "MISSING_QUANTITY", WARNING)]:
        for code, v in zip(df["code"], df[column]):
            if _blank(v):
                _add(rows, code, rule, label, None, sev, f"Populate {label} from the supplier spec or package")

    # R6: category not in the standard (English) list
    for code, cat in zip(df["code"], df["main_category_en"]):
        if _blank(cat):
            continue
        c = str(cat).strip()
        if len(c) > 3 and c[2] == ":" and c[:2].isalpha():
            _add(rows, code, "UNTRANSLATED_CATEGORY", "main_category_en", c, WARNING,
                 f"Map '{c}' to the English category list")
        elif c.lower() in PLACEHOLDER_CATEGORIES:
            _add(rows, code, "PLACEHOLDER_CATEGORY", "main_category_en", c, WARNING,
                 "Replace placeholder with a real product category")

    # R7: quantity must have a recognizable unit
    for code, raw, status in zip(df["code"], df["quantity"], df["qty_status"]):
        if status == "NO_UNIT":
            _add(rows, code, "QUANTITY_NO_UNIT", "quantity", raw, WARNING,
                 "Add a unit of measure (EA, G, ML, M)")
        elif status == "ZERO":
            _add(rows, code, "QUANTITY_ZERO", "quantity", raw, WARNING,
                 "Quantity is zero; enter the real net content")
        elif status == "UNPARSEABLE":
            _add(rows, code, "QUANTITY_UNPARSEABLE", "quantity", raw, WARNING,
                 "Rewrite as number + unit, e.g. '500 ml' or '1 EA'")

    # R8: same brand spelled different ways -> standardize to one preferred spelling
    branded = df[df["brand_key"] != ""]
    counts = branded.groupby(["brand_key", "brand"]).size().reset_index(name="n")
    # Prefer a display spelling ('Great Value', 'UHU') over a lowercase tag ('great-value', 'uhu'), then the most common
    counts["all_lower"] = [str(b).lower() == str(b) for b in counts["brand"]]   # works even with no brands
    standard = (counts.sort_values(["brand_key", "all_lower", "n", "brand"], ascending=[True, True, False, True])
                .drop_duplicates("brand_key").set_index("brand_key")["brand"])
    df["std_brand"] = df["brand_key"].map(standard).where(df["brand_key"] != "", None)
    for code, b, std in zip(df["code"], df["brand"], df["std_brand"]):
        if not _blank(b) and not _blank(std) and b != std:
            _add(rows, code, "BRAND_VARIANT", "brands_en", b, WARNING, f"Standardize brand to '{std}' after confirming it is the same brand")

    # R9: likely the same item under different barcodes (same name words, brand, and size)
    # Size must be known: two items with no size are not evidence of a duplicate
    cand = df[(df["name_key"] != "") & (df["brand_key"] != "") & df["gtin14"].notna()
              & df["std_uom"].notna() & df["std_quantity"].notna()].copy()
    cand["size_key"] = [f"{q:.3f} {u}" for q, u in zip(cand["std_quantity"], cand["std_uom"])]
    for _, group in cand.groupby(["name_key", "brand_key", "size_key"]):
        if group["gtin14"].nunique() > 1:
            codes = list(group["code"])
            for code, pname in zip(codes, group["product_name"]):
                rest = [c for c in codes if c != code]
                others = ", ".join(rest[:5]) + (f" and {len(rest) - 5} more" if len(rest) > 5 else "")
                _add(rows, code, "POSSIBLE_DUPLICATE", "product_name", pname, WARNING,
                     f"Review against {others}; merge if the same item")

    exceptions = pd.DataFrame(rows, columns=["code", "rule", "field", "value", "severity", "suggested_fix"])
    # In the clean master, a quantity is only meaningful with its unit; round conversions for readability
    parsed_ok = df["qty_status"] == "PARSED"
    df["std_quantity"] = df["std_quantity"].where(parsed_ok).astype(float).round(3)
    df["std_uom"] = df["std_uom"].where(parsed_ok)
    blocked = set(exceptions.loc[exceptions["severity"] == BLOCKING, "code"])
    clean = df[~df["code"].isin(blocked)][
        ["code", "gtin14", "product_name", "std_brand", "main_category_en", "std_quantity", "std_uom"]
    ].reset_index(drop=True)
    return exceptions, clean
