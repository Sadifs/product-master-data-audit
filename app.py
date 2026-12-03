"""Product Master Data Quality Audit: Streamlit dashboard.

Reads the outputs written by `python -m pmda.audit` (data/processed/).
"""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data" / "processed"
DOCS = Path(__file__).parent / "docs"

st.set_page_config(page_title="Product Master Data Audit", page_icon="📦", layout="wide")

# Colors from the dataviz reference palette. Severity uses the reserved status colors, always
# paired with a text label; rates use one sequential hue.
CRITICAL = "#d03b3b"
WARNING = "#fab219"


def is_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False


DARK = is_dark()
BLUE = "#3987e5" if DARK else "#2a78d6"
GRID = "#2c2c2a" if DARK else "#e1e0d9"
AXIS = "#383835" if DARK else "#c3c2b7"
MUTED = "#898781"

RULE_LABELS = {
    "MISSING": "Barcode missing",
    "NON_NUMERIC": "Barcode not numeric",
    "INVALID_LENGTH": "Barcode wrong length",
    "INVALID_CHECK_DIGIT": "Barcode check digit fails",
    "RESTRICTED_PREFIX": "In-store / internal barcode prefix",
    "DUPLICATE_GTIN": "Same barcode on two records",
    "MISSING_PRODUCT_NAME": "Product name missing",
    "MISSING_BRAND": "Brand missing",
    "MISSING_CATEGORY": "Category missing",
    "MISSING_QUANTITY": "Quantity missing",
    "UNTRANSLATED_CATEGORY": "Category not in English list",
    "PLACEHOLDER_CATEGORY": "Placeholder category",
    "QUANTITY_NO_UNIT": "Quantity has no unit",
    "QUANTITY_UNPARSEABLE": "Quantity can't be read",
    "QUANTITY_ZERO": "Quantity is zero",
    "BRAND_VARIANT": "Brand spelled differently",
    "POSSIBLE_DUPLICATE": "Possible duplicate item",
}


@st.cache_data
def load():
    summary = json.loads((DATA / "summary.json").read_text())
    score = pd.read_csv(DATA / "scorecard.csv")
    roots = {
        "Contributor": pd.read_csv(DATA / "root_cause_creator.csv"),
        "Country": pd.read_csv(DATA / "root_cause_country.csv"),
        "Year added": pd.read_csv(DATA / "root_cause_year.csv"),
    }
    exceptions = pd.read_csv(DATA / "exceptions_log.csv.gz", dtype=str)
    clean = pd.read_csv(DATA / "item_master_clean.csv.gz", dtype={"code": str, "gtin14": str})
    return summary, score, roots, exceptions, clean


def base_layout(fig, height):
    fig.update_layout(
        height=height, margin=dict(l=10, r=20, t=10, b=40), bargap=0.35,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", size=13),
        hoverlabel=dict(font_size=13),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=AXIS, tickfont=dict(color=MUTED), fixedrange=True)
    fig.update_yaxes(showgrid=False, tickfont=dict(size=13), fixedrange=True)
    return fig


CHART_CONFIG = {"displayModeBar": False}   # static charts: hover works, no zoom toolbar


summary, score, roots, exceptions, clean = load()
n = summary["items_audited"]

st.title("Product Master Data Quality Audit")
st.markdown(
    f"An audit of **{n:,} consumer products** from the public "
    "[Open Products Facts](https://world.openproductsfacts.org) database against written "
    "[data standards](#data-standards): GS1 barcode validation, required attributes, "
    "unit-of-measure standardization, brand spelling, and duplicate detection."
)

# Headline numbers
c1, c2, c3, c4 = st.columns(4)
c1.metric("Items audited", f"{n:,}")
c2.metric("Blocked from the clean master", f"{summary['items_blocked']:,}",
          f"{100 * summary['items_blocked'] / n:.1f}% of items", delta_color="off", delta_arrow="off")
c3.metric("Clean, standardized items", f"{summary['items_clean']:,}")
c4.metric("Items with any issue", f"{summary['items_with_any_issue']:,}",
          f"{100 * summary['items_with_any_issue'] / n:.1f}% of items", delta_color="off", delta_arrow="off",
          help="Includes warnings such as a missing quantity, which most records have.")

c5, c6, c7, _ = st.columns(4)        # same 4-column grid as the row above
c5.metric("Brand spellings → standardized brands",
          f"{summary['brand_spellings_before']:,} → {summary['brand_spellings_after']:,}")
c6.metric("Quantity spellings → standardized values",
          f"{summary['quantity_spellings_before']:,} → {summary['quantity_values_after']:,}")
c7.metric("Quantities in standard units",
          f"{summary['quantities_parsed']:,} of {summary['quantities_filled']:,}",
          f"{100 * summary['quantities_parsed'] / summary['quantities_filled']:.1f}% of filled-in quantities",
          delta_color="off", delta_arrow="off",
          help="Of the products that list a quantity, how many could be converted to EA, G, ML, or M.")

st.info(
    f"**Main finding:** two data sources create {100 * summary['top_two_share_of_blocked']:.1f}% of all blocked "
    f"records, and {100 * summary['top_two_blocked_missing_name_share']:.1f}% of those are missing a product name. "
    "Fixing those two feeds would clean up more than fixing records one at a time. Details below.",
    icon=":material/lightbulb:")

st.divider()

# Issues by rule
st.subheader("Issues by rule")
st.caption("Blocking issues keep a record out of the clean item master; warnings are fixable "
           "but don't block. Hover a bar for details.")
s = score.copy()
s["label"] = s["rule"].map(RULE_LABELS).fillna(s["rule"]) + " · " + s["severity"].str.title()
s = s.sort_values("records")
fig = go.Figure()
for sev, color in [("BLOCKING", CRITICAL), ("WARNING", WARNING)]:
    part = s[s["severity"] == sev]
    fig.add_bar(
        y=part["label"], x=part["records"], orientation="h", name=sev.title(),
        marker=dict(color=color, cornerradius=4),
        customdata=part[["rule", "pct_of_items"]],
        hovertemplate="<b>%{y}</b><br>%{x:,} records (%{customdata[1]:.2f}% of items)"
                      "<br>Rule code: %{customdata[0]}<extra></extra>",
    )
base_layout(fig, 40 + 34 * len(s))
fig.update_layout(barmode="overlay", legend=dict(orientation="h", y=1.04, x=0, title=None))
fig.update_yaxes(categoryorder="array", categoryarray=list(s["label"]))
fig.update_xaxes(title_text="Records", title_font=dict(color=MUTED), tickformat=",")
st.plotly_chart(fig, width="stretch", theme="streamlit", config=CHART_CONFIG)
with st.expander("Table view"):
    st.dataframe(
        s.sort_values("records", ascending=False)[["label", "rule", "records", "pct_of_items"]]
        .rename(columns={"label": "Issue", "rule": "Rule code", "records": "Records",
                         "pct_of_items": "% of items"}),
        hide_index=True, width="stretch",
        column_config={"Records": st.column_config.NumberColumn(format="localized"),
                       "% of items": st.column_config.NumberColumn(format="%.2f%%")})

st.divider()

# Root cause
st.subheader("Where the bad data comes from")
top = summary["top_root_cause_creator"]
country = summary["top_root_cause_main_country"]
country_note = (
    f" It also explains the country with the highest blocking rate: "
    f"**{100 * summary['top_root_cause_share_of_that_country']:.1f}%** of {country} records came from it."
    if summary["country_with_highest_blocking_rate"] == country else ""
)
st.markdown(
    f"**Two sources create {100 * summary['top_two_share_of_blocked']:.1f}% of all blocked records.** "
    f"The bulk import **`{top}`** added {summary['top_root_cause_records']:,} records and "
    f"{summary['top_root_cause_blocked']:,} of them are blocked "
    f"({100 * summary['top_root_cause_share_of_blocked']:.1f}% of all blocked records).{country_note} "
    f"The app account **`{summary['second_root_cause_creator']}`** adds another "
    f"{summary['second_root_cause_blocked']:,}. Both mostly send records without a product name, so "
    "fixing those two feeds would do more than fixing records one at a time."
)
st.caption("Individual volunteer accounts are anonymized; organization, import, and app accounts are named.")
tab_names = list(roots)
for tab, name in zip(st.tabs(tab_names), tab_names):
    with tab:
        df = roots[name].copy()
        key = df.columns[0]
        df[key] = df[key].astype(str)
        hover = ("<b>%{y}</b><br>%{customdata[1]:,} blocked of %{customdata[0]:,} records"
                 "<br>%{customdata[2]:.1%} blocked · %{customdata[3]:.1%} have any issue<extra></extra>")
        custom = ["records", "blocked_records", "blocking_rate", "issue_rate"]
        if name == "Year added":          # chronological, as a rate
            df = df.sort_values(key, ascending=False)
            x, title, suffix = df["blocking_rate"] * 100, "% of records blocked", "%"
            note = (f"Years with at least 100 records added, oldest at the top. {summary['worst_year']} stands out at "
                    f"{100 * summary['worst_year_blocking_rate']:.1f}% blocked; without the two sources above it is "
                    f"{100 * summary['worst_year_rate_without_top_two']:.1f}%, within the range of other years "
                    f"({100 * summary['other_years_rate_min']:.1f}% to {100 * summary['other_years_rate_max']:.1f}%).")
        else:                             # biggest sources of blocked records first
            df = df.sort_values("blocked_records", ascending=False).head(12).iloc[::-1]
            x, title, suffix = df["blocked_records"], "Blocked records", ""
            note = "Groups with at least 200 records; top 12 by number of blocked records."
        fig = go.Figure(go.Bar(y=df[key], x=x, orientation="h", marker=dict(color=BLUE, cornerradius=4),
                               customdata=df[custom], hovertemplate=hover))
        base_layout(fig, 40 + 30 * len(df))
        fig.update_xaxes(title_text=title, title_font=dict(color=MUTED), ticksuffix=suffix, tickformat=",")
        if suffix:
            fig.update_xaxes(range=[0, 100])
        fig.update_yaxes(type="category")
        st.plotly_chart(fig, width="stretch", theme="streamlit", config=CHART_CONFIG)
        st.caption(note)
        with st.expander("Table view"):
            st.dataframe(roots[name], hide_index=True, width="stretch", column_config={
                "records": st.column_config.NumberColumn("Records", format="localized"),
                "blocked_records": st.column_config.NumberColumn("Blocked records", format="localized"),
                "issue_rate": st.column_config.NumberColumn("Any issue", format="percent"),
                "blocking_rate": st.column_config.NumberColumn("Blocked", format="percent"),
            })

st.divider()

# Exceptions explorer
st.subheader("Exceptions log")
st.caption("Every rule each record breaks, with the fix a data steward would apply.")
f1, f2, f3 = st.columns([2, 1, 1])
rule_options = [r for r in score.sort_values("records", ascending=False)["rule"]]
picked = f1.multiselect("Rule", rule_options, format_func=lambda r: RULE_LABELS.get(r, r))
severity = f2.selectbox("Severity", ["All", "BLOCKING", "WARNING"])
code_search = f3.text_input("Barcode contains")
view = exceptions
if picked:
    view = view[view["rule"].isin(picked)]
if severity != "All":
    view = view[view["severity"] == severity]
if code_search.strip():
    view = view[view["code"].str.contains(code_search.strip(), regex=False, na=False)]
st.write(f"{len(view):,} exceptions")
shown = view.head(2000).assign(rule=lambda d: d["rule"].map(RULE_LABELS).fillna(d["rule"])).fillna("").rename(columns={
    "code": "Barcode", "rule": "Rule", "field": "Field", "value": "Value", "severity": "Severity",
    "suggested_fix": "Suggested fix"})
st.dataframe(shown, hide_index=True, width="stretch", column_config={
    "Barcode": st.column_config.TextColumn(width=130),
    "Rule": st.column_config.TextColumn(width="medium"),
    "Field": st.column_config.TextColumn(width="small"),
    "Value": st.column_config.TextColumn(width=150),
    "Severity": st.column_config.TextColumn(width="small"),
    "Suggested fix": st.column_config.TextColumn(width="large"),
})
if len(view) > 2000:
    st.caption("Showing the first 2,000 rows; download for the full set.")
st.download_button("Download these exceptions (CSV)", view.to_csv(index=False).encode(),
                   "exceptions_filtered.csv", "text/csv")

st.divider()

st.subheader("Clean item master")
st.caption("Records with no blocking issue, with the standardized brand, quantity, and unit "
           "(EA = each, G = grams, ML = milliliters, M = meters). Shown in barcode order; a blank cell is a "
           "missing value, flagged as a warning in the exceptions log.")
display = clean.head(2000)
qty = [f"{q:g} {u}" if pd.notna(q) and pd.notna(u) else "" for q, u in zip(display["std_quantity"], display["std_uom"])]
display = pd.DataFrame({
    "Barcode": display["code"], "GTIN-14": display["gtin14"], "Product name": display["product_name"],
    "Brand (standardized)": display["std_brand"], "Category": display["main_category_en"], "Quantity": qty,
}).fillna("")
st.dataframe(display, hide_index=True, width="stretch", column_config={
    "Barcode": st.column_config.TextColumn(width=130),
    "GTIN-14": st.column_config.TextColumn(width=140),
    "Product name": st.column_config.TextColumn(width="medium"),
    "Category": st.column_config.TextColumn(width="medium"),
    "Quantity": st.column_config.TextColumn(width="small"),
})
st.download_button("Download the clean item master (CSV)", clean.to_csv(index=False).encode(),
                   "item_master_clean.csv", "text/csv")

st.divider()

st.subheader("Data standards")
with st.expander("The rules this audit applies", expanded=False):
    standards = (DOCS / "data_standards.md").read_text()
    body = standards.split("\n", 1)[1] if standards.startswith("# ") else standards   # page has its own title
    st.markdown(body.replace("\n## ", "\n#### "))     # keep headings smaller than the page's section title

st.caption("Data: Open Products Facts, available under the Open Database License (ODbL). "
           "Built by Sadaf Sarbazi · github.com/Sadifs")
