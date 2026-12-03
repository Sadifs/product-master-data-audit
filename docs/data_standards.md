# Product Master Data Standards

These are the rules every item record must meet before it enters the clean item master.
Each rule has an ID, a severity, and the fix the data steward should apply.

- **BLOCKING**: the record cannot be used as a trade item until fixed. It is kept out of
  `item_master_clean.csv` and listed in `exceptions_log.csv`.
- **WARNING**: the record can be used, but it is incomplete or inconsistent and should be
  corrected.

## Required attributes

| Field | Meaning | Required | Severity if missing |
|---|---|---|---|
| `code` | GTIN (barcode) | Yes | BLOCKING |
| `product_name` | Consumer-facing item name | Yes | BLOCKING |
| `brands_en` | Brand (first listed brand is primary) | Yes | WARNING |
| `main_category_en` | Product category, English list | Yes | WARNING |
| `quantity` | Net content with unit of measure | Yes | WARNING |

## Rules

| ID | Rule | Severity | Suggested fix |
|---|---|---|---|
| R1 | GTIN is present, digits only, and 8, 12, 13, or 14 digits long (`MISSING`, `NON_NUMERIC`, `INVALID_LENGTH`) | BLOCKING | Re-key from the package or request from the supplier |
| R2 | GTIN check digit matches the GS1 formula (`INVALID_CHECK_DIGIT`) | BLOCKING | Likely a typo; re-scan the barcode |
| R3 | GTIN does not use a restricted-circulation prefix (GS1 200-299, UPC 02x/04x, GTIN-8 0/2) (`RESTRICTED_PREFIX`) | WARNING | Internal or in-store code; confirm the real trade GTIN |
| R4 | Each GTIN appears on only one record, compared in 14-digit form so a UPC-A and its EAN-13 match. Only barcodes that pass R1-R2 are compared (`DUPLICATE_GTIN`) | BLOCKING for non-survivors, WARNING for the survivor | Keep the most complete record; merge the others into it |
| R5 | Required attributes are populated (`MISSING_<FIELD>`) | See table above | Populate from the supplier spec or package |
| R6 | Category comes from the English category list, not an untranslated tag (`fr:...`) or the placeholder value `open-products-facts` (`UNTRANSLATED_CATEGORY`, `PLACEHOLDER_CATEGORY`) | WARNING | Map to the English category list |
| R7 | Quantity has a number above zero and a recognized unit of measure (`QUANTITY_NO_UNIT`, `QUANTITY_ZERO`, `QUANTITY_UNPARSEABLE`) | WARNING | Rewrite as number + unit; enter the real net content if zero |
| R8 | A brand is spelled one way (`BRAND_VARIANT`) | WARNING | Confirm it is the same brand, then standardize to the preferred spelling |
| R9 | The same item is not set up under two GTINs: same brand, same name words in any order, same known standardized size, both barcodes valid (`POSSIBLE_DUPLICATE`) | WARNING | Review; merge if it is the same item |

## Standardization

**Units of measure.** Every parsed quantity is converted to one of four base units:

| Base unit | Accepted spellings (examples) | Conversion |
|---|---|---|
| EA (each) | pcs, pc, St, Stück, Stck, pièce, un, u, unit, each, ct, Satz, set, stuks, ks, шт, db, pair, paire, Paar, capsules, tablets, cigarettes | 1 |
| G (grams) | mg, g, gr, kg, oz, lb | mg x 0.001, kg x 1000, oz x 28.35, lb x 453.59 |
| ML (milliliters) | ml, cl, dl, l, liter, fl oz | cl x 10, dl x 100, l x 1000, fl oz x 29.57 |
| M (meters) | m, cm, mm | cm x 0.01, mm x 0.001 |

Multipacks such as `2 x 500 ml` become the total (1000 ML). When a quantity has a
parenthetical, the same kind of unit on both sides means a conversion, so the metric value
is used (`23oz (652g)` = 652 G); different kinds mean extra information, so the main
quantity is kept (`100 pièces (0.5 kg)` = 100 EA). A unit with no number counts as one only
for count words (`each` = 1 EA); `kg` alone is unparseable. A comma between digits is read
as a decimal point (`2,835 L` = 2835 ML), which matched every such case checked in this
data. A dot is always a decimal point (`0.375 l` = 375 ML). `oz` is treated as weight; fluid
ounces must be written `fl oz`. Area units (m²) are not parsed. In the clean item master, a
quantity is only filled in when it has a unit, and conversions are rounded to 3 decimals.

**Brand.** Brands are matched on a key that ignores case, accents, punctuation, and legal
suffixes at the end of the name (Inc, LLC, GmbH, SA...). Within each key, the preferred spelling is the most common
properly capitalized form (`Great Value` over `great-value`); if every spelling is lowercase,
the most common one is used. Because punctuation is ignored, different brands can collide
(`Co-op` and `Coop`), so a brand fix is a suggestion for a data steward to confirm.

**Survivorship for duplicate GTINs.** The surviving record is the one with the most required
attributes populated; if records tie, the first one in the file survives.

## Root-cause review

After each run, issue rates are compared by contributor (`creator`), country, and year
added (`root_cause_*.csv`) so fixes target the source of bad data, not just the records.
