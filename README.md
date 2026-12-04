# Product Master Data Quality Audit

**Live dashboard: [sadaf-master-data-audit.streamlit.app](https://sadaf-master-data-audit.streamlit.app)**

A data quality audit of a real, messy product catalog: **51,514 consumer products** from
the public [Open Products Facts](https://world.openproductsfacts.org) database, checked
against written [data standards](docs/data_standards.md) the way a master data team would
check an item master before it feeds supply chain, sales, and retail systems.

The audit validates GS1 barcodes, checks required attributes, standardizes units of
measure and brand spellings, flags likely duplicate items, and traces where bad records
come from. It produces an exceptions log with a suggested fix for every issue, a clean
standardized item master, and an interactive dashboard.

## Key findings

Numbers are from the Open Products Facts export downloaded December 3, 2026.

- **18,634 of 51,514 items (36.2%) are blocked** from the clean item master. The main
  reasons are a missing product name (17,886 items) and invalid barcodes (1,023 fail the
  GS1 check digit; 257 have an impossible length).
- **Two sources create 70.1% of all blocked records.** A single bulk import
  (`org-eu-ecolabel-test`) added 7,396 records and 7,344 of them are blocked, 39.4% of all
  blocked records; under 1% of its records have a product name. An app account
  (`smoothie-app`) adds another 5,714. Fixing those two feeds would do more than fixing
  records one at a time.
- **The worst country and the worst year are the same story.** 98.6% of Czech Republic
  records came from that bulk import, which is why the Czech Republic has the highest
  blocking rate. 2025 shows 61.2% of records blocked; without the two sources above, 2025
  is at 20.9%, within the 13.9% to 25.1% range of other years.
- **Brand spellings:** 9,464 different spellings collapse to 8,495 brands (for example
  `benson-hedges` and `Benson & Hedges`); 3,872 records are flagged for standardization.
- **Units of measure:** 2,501 different quantity spellings (`1 St`, `1 Stück`, `1pcs`,
  `20 stuks`, `0,75 l`, `75 cl`...) standardize to 948 values in four base units. 9,985 of
  14,339 filled-in quantities (69.6%) convert cleanly; the rest have no unit, are zero, or
  can't be read.
- **477 records look like the same item under two barcodes** (same brand, same name words,
  same size). These are review candidates, not automatic merges.
- **No barcode appears on two records**, even after padding UPC-A and EAN-13 codes to the
  same 14-digit form. The rule is in place and tested; this export simply has none.

## What's in the repo

```
docs/data_standards.md       the rules (R1-R9), severities, and standardization logic
src/pmda/gtin.py             GS1 barcode validation (length, check digit, restricted prefixes)
src/pmda/quantity.py         unit-of-measure parsing and conversion to EA / G / ML / M
src/pmda/normalize.py        brand and product-name matching keys
src/pmda/rules.py            applies every rule; returns the exceptions log and clean master
src/pmda/audit.py            runs the audit on the full export and writes all outputs
sql/data_quality_checks.sql  the core checks re-written in SQL (DuckDB)
app.py                       Streamlit dashboard
scripts/crosscheck_gtin.py   checks the barcode validator against python-stdnum
scripts/sql_crosscheck.py    checks the SQL results against the Python audit
tests/                       63 tests
data/processed/              outputs (scorecard, root-cause tables, summary, compressed logs)
```

## How the work was checked

- **63 automated tests** cover barcode validation (published GS1 examples), unit parsing
  in several languages, brand and name matching, every rule, and the anonymization of
  contributor names.
- **Independent cross-checks:** the barcode validator agrees with the widely used
  `python-stdnum` library on all 51,514 barcodes (`scripts/crosscheck_gtin.py`), and the
  core checks re-written in SQL, including the GS1 check digit, produce the same counts,
  blocked records, and top sources as the Python audit (`scripts/sql_crosscheck.py`).
- **Reconciliation:** clean items plus blocked items equal the items audited (the audit
  stops if they don't), and the dashboard's exception counts match the scorecard.
- **Spot checks on real records** caught and fixed several issues during development, for
  example brands in non-Latin scripts losing their matching key, a count being replaced by
  a weight in `100 pièces (0.5 kg)`, missing brands being grouped together as one brand,
  and two book and magazine categories wrongly treated as placeholders.

## Run it

```bash
# 1. Download the export (6.7 MB) into data/raw/
mkdir -p data/raw
curl -L -o data/raw/opf_products.csv.gz \
  https://static.openproductsfacts.org/data/en.openproductsfacts.org.products.csv.gz

# 2. Run the audit and tests
pip install -r requirements-dev.txt
PYTHONPATH=src python -m pmda.audit
PYTHONPATH=src pytest -q
PYTHONPATH=src python scripts/crosscheck_gtin.py
python scripts/sql_crosscheck.py

# 3. Open the dashboard
streamlit run app.py
```

## Limitations

- This is a public, crowd-sourced catalog, not a company's item master, and the audit runs
  in Python and SQL rather than in an ERP or MDM platform. The rules and process are the
  same kind a master data team applies; the systems are not.
- Quantity parsing makes stated assumptions: a comma or dot between digits is a decimal
  point (true for every comma case checked in this export; one ambiguous dot case,
  `1.375 g`, exists), `oz` means weight unless written `fl oz`, and area units (m²),
  reversed multipacks (`500ml x 2`), and quantities in some scripts (for example Hebrew and
  Arabic) are left unparsed and flagged for review.
- The restricted-prefix check covers the main GS1 restricted-circulation ranges (200-299,
  UPC 02x/04x, GTIN-8 0/2), not every special-purpose prefix.
- Possible duplicates are matched on brand, name words, and standardized size. Items that
  differ only in a detail the size field doesn't capture (such as two paper-towel packs
  with the same count but different weights) can still be flagged, which is why they are
  marked for review.
- Brand matching ignores punctuation, so it can link names that are really different
  brands. In this export, the UK retailer `Co-op` is matched to the European chain `Coop`.
  The same matching is what correctly links `benson-hedges` to `Benson & Hedges`, so brand
  fixes are suggestions for a data steward to confirm, not automatic changes. Legal
  suffixes are removed only at the end of a name, so a leading form like `SAS Brunel` is
  not matched to `Brunel`.
- Individual volunteer accounts are anonymized in the outputs; organization, import, and
  app accounts are named.

## Data and license

Data: [Open Products Facts](https://world.openproductsfacts.org), available under the
[Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/). The raw
export is not stored in this repo; the processed outputs are derived from it.
