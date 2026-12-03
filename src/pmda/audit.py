"""Run the full audit on the Open Products Facts export and write the outputs.

Usage:  PYTHONPATH=src python -m pmda.audit
Outputs (data/processed/):
  exceptions_log.csv     every rule broken, per record, with severity and suggested fix
  item_master_clean.csv  records with no blocking issue, standardized brand/unit/quantity
  scorecard.csv          per-rule counts and rates
  root_cause_*.csv       issue rates by contributor, country, and year added
  summary.json           headline numbers used by the dashboard and README
  *.csv.gz               compressed copies of the two large files for the dashboard
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

from pmda.normalize import brand_key, is_blank, primary_brand
from pmda.quantity import parse_quantity
from pmda.rules import run_rules

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "opf_products.csv.gz"
OUT = ROOT / "data" / "processed"
COLUMNS = ["code", "product_name", "brands_en", "main_category_en", "quantity",
           "countries_en", "creator", "created_t"]


def load_items(path: Path = RAW) -> pd.DataFrame:
    con = duckdb.connect()
    cols = ", ".join(COLUMNS)
    return con.sql(
        f"select {cols} from read_csv('{path}', delim='\t', quote='', all_varchar=true, sample_size=-1)"
    ).df()


# Accounts that are organizations, bulk imports, or apps keep their names; individual volunteers
# are anonymized so the published outputs don't single out people.
KNOWN_SOURCE_ACCOUNTS = {"openfoodfacts-contributors", "kiliweb", "foodless", "xpiry", "product-scan-com"}


def is_source_account(creator: str) -> bool:
    c = str(creator)
    return c.startswith("org-") or c.endswith("app") or c in KNOWN_SOURCE_ACCOUNTS


def anonymize_creators(creators: pd.Series) -> pd.Series:
    """Replace individual usernames with 'Individual contributor N', numbered by record count."""
    people = [c for c in creators.value_counts().index if not is_source_account(c)]
    alias = {c: f"Individual contributor {i}" for i, c in enumerate(people, start=1)}
    return creators.map(lambda c: alias.get(c, c))


def root_cause(items: pd.DataFrame, exceptions: pd.DataFrame, by: pd.Series, name: str, min_records=200):
    """Per group: records, blocked records, and the share with any issue / a blocking issue."""
    any_issue = set(exceptions["code"])
    blocking = set(exceptions.loc[exceptions["severity"] == "BLOCKING", "code"])
    t = pd.DataFrame({name: by, "code": items["code"]})
    t["has_issue"] = t["code"].isin(any_issue)
    t["has_blocking"] = t["code"].isin(blocking)
    g = t.groupby(name).agg(records=("code", "size"), blocked_records=("has_blocking", "sum"),
                            issue_rate=("has_issue", "mean"), blocking_rate=("has_blocking", "mean")).reset_index()
    g = g[g["records"] >= min_records].sort_values("blocked_records", ascending=False)
    g[["issue_rate", "blocking_rate"]] = g[["issue_rate", "blocking_rate"]].round(3)
    return g


def top_two_missing_name_share(items, exceptions, blocked_codes, top_sources):
    """Of the blocked records from the top sources, the share blocked (at least) for a missing name."""
    top_blocked = set(items.loc[items["creator"].isin(top_sources), "code"]) & blocked_codes
    missing_name = set(exceptions.loc[exceptions["rule"] == "MISSING_PRODUCT_NAME", "code"])
    return round(len(top_blocked & missing_name) / len(top_blocked), 3)


def worst_year_summary(items, blocked_codes, year, top_sources):
    """The year with the highest blocking rate, and its rate without the top sources."""
    t = pd.DataFrame({"year": year, "blocked": items["code"].isin(blocked_codes), "creator": items["creator"]})
    counts = t.groupby("year")["blocked"].agg(["size", "mean"])
    counts = counts[counts["size"] >= 100]
    worst = counts["mean"].idxmax()
    rest = t[(t["year"] == worst) & ~t["creator"].isin(top_sources)]
    return {"worst_year": int(worst), "worst_year_blocking_rate": round(float(counts.loc[worst, "mean"]), 3),
            "worst_year_rate_without_top_two": round(float(rest["blocked"].mean()), 3),
            "other_years_rate_min": round(float(counts.drop(worst)["mean"].min()), 3),
            "other_years_rate_max": round(float(counts.drop(worst)["mean"].max()), 3)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    items = load_items()
    items["code"] = items["code"].map(lambda c: "" if is_blank(c) else str(c).strip())
    exceptions, clean = run_rules(items)

    n = len(items)
    score = (exceptions.groupby(["rule", "severity"]).agg(records=("code", "nunique")).reset_index()
             .sort_values("records", ascending=False))
    score["pct_of_items"] = (100 * score["records"] / n).round(2)

    country = items["countries_en"].fillna("Unknown").str.split(",").str[0]
    year = pd.to_datetime(items["created_t"], errors="coerce", utc=True).dt.year
    creators = anonymize_creators(items["creator"].fillna("Unknown"))
    root_cause(items, exceptions, creators, "creator").to_csv(OUT / "root_cause_creator.csv", index=False)
    by_country = root_cause(items, exceptions, country, "country")
    by_country.to_csv(OUT / "root_cause_country.csv", index=False)
    by_year = root_cause(items, exceptions, year.fillna(0).astype(int), "year_added", min_records=100)
    by_year.sort_values("year_added").to_csv(OUT / "root_cause_year.csv", index=False)

    exceptions.to_csv(OUT / "exceptions_log.csv", index=False)
    clean.to_csv(OUT / "item_master_clean.csv", index=False)
    exceptions.to_csv(OUT / "exceptions_log.csv.gz", index=False)
    clean.to_csv(OUT / "item_master_clean.csv.gz", index=False)
    score.to_csv(OUT / "scorecard.csv", index=False)

    blocked_codes = set(exceptions.loc[exceptions["severity"] == "BLOCKING", "code"])
    blocked = len(blocked_codes)
    flagged = exceptions["code"].nunique()
    assert len(clean) + blocked == n, "clean + blocked must equal items audited"

    # Before vs after standardization
    brands = items["brands_en"].map(primary_brand).dropna()
    keys = brands.map(brand_key)
    parsed = items["quantity"].map(lambda q: parse_quantity(None if is_blank(q) else q))
    ok = parsed.map(lambda t: t[2] == "PARSED")
    raw_qty = items.loc[ok, "quantity"].str.strip()
    std_qty = parsed[ok].map(lambda t: (round(t[0], 3), t[1]))

    # Biggest root cause: the contributor behind the most blocked records
    by_creator = items.loc[items["code"].isin(blocked_codes), "creator"].value_counts()
    top = by_creator.index[0]
    top_records = int((items["creator"] == top).sum())
    top_blocked = int(by_creator.iloc[0])
    top_country = country[items["creator"] == top].value_counts()
    country_name = top_country.index[0]
    country_share = float((items["creator"][country == country_name] == top).mean())

    summary = {
        "items_audited": n,
        "items_with_any_issue": int(flagged),
        "items_blocked": blocked,
        "items_clean": int(len(clean)),
        "issue_types_found": int(score["rule"].nunique()),
        "brand_spellings_before": int(brands.str.strip().nunique()),
        "brand_spellings_after": int(keys[keys != ""].nunique()),
        "quantity_spellings_before": int(raw_qty.nunique()),
        "quantity_values_after": int(std_qty.nunique()),
        "quantities_filled": int((~items["quantity"].map(is_blank)).sum()),
        "quantities_parsed": int(ok.sum()),
        "top_root_cause_creator": top,
        "top_root_cause_records": top_records,
        "top_root_cause_blocked": top_blocked,
        "top_root_cause_share_of_blocked": round(top_blocked / blocked, 3),
        "top_root_cause_main_country": country_name,
        "top_root_cause_share_of_that_country": round(country_share, 3),
        "country_with_highest_blocking_rate": by_country.sort_values("blocking_rate", ascending=False)["country"].iloc[0],
        "top_root_cause_is_a_source_account": bool(is_source_account(top)),
        "second_root_cause_creator": by_creator.index[1],
        "second_root_cause_blocked": int(by_creator.iloc[1]),
        "top_two_share_of_blocked": round(int(by_creator.iloc[:2].sum()) / blocked, 3),
        "top_two_blocked_missing_name_share": top_two_missing_name_share(
            items, exceptions, blocked_codes, list(by_creator.index[:2])),
        **worst_year_summary(items, blocked_codes, year, list(by_creator.index[:2])),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"Items audited: {n:,}")
    print(f"Items with any issue: {flagged:,} ({100 * flagged / n:.1f}%)")
    print(f"Items blocked from the clean master: {blocked:,} ({100 * blocked / n:.1f}%)")
    print(f"Clean, standardized items: {len(clean):,}")
    print(score.to_string(index=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
