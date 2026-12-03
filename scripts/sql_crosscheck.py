"""Run sql/data_quality_checks.sql and confirm it matches the Python audit's outputs.

Usage (from the repo root, after running the audit):  python scripts/sql_crosscheck.py
Statements are split on semicolons, so SQL comments must not contain one.
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sql = (ROOT / "sql" / "data_quality_checks.sql").read_text()
statements = [s for s in sql.split(";")
              if any(line.strip() and not line.strip().startswith("--") for line in s.splitlines())]

con = duckdb.connect()
for s in statements[:-2]:
    con.sql(s)
sql_scores = dict(con.sql(statements[-2]).fetchall())
sql_top = con.sql(statements[-1]).fetchall()

score = pd.read_csv(ROOT / "data" / "processed" / "scorecard.csv").set_index("rule")["records"]
summary = json.loads((ROOT / "data" / "processed" / "summary.json").read_text())
python_scores = {
    "items": summary["items_audited"],
    "blocked": summary["items_blocked"],
    **{rule: int(score.get(rule, 0)) for rule in
       ["MISSING_PRODUCT_NAME", "MISSING_BRAND", "MISSING_CATEGORY", "MISSING_QUANTITY",
        "INVALID_LENGTH", "INVALID_CHECK_DIGIT"]},
}
checks = [(k, sql_scores[k], python_scores[k]) for k in python_scores]
checks.append(("top source", sql_top[0][0], summary["top_root_cause_creator"]))
checks.append(("top source blocked", sql_top[0][1], summary["top_root_cause_blocked"]))
checks.append(("second source blocked", sql_top[1][1], summary["second_root_cause_blocked"]))

failed = False
for name, sql_value, py_value in checks:
    ok = sql_value == py_value
    failed |= not ok
    print(f"{'ok  ' if ok else 'DIFF'} {name}: SQL {sql_value} | Python {py_value}")
raise SystemExit(1 if failed else 0)
