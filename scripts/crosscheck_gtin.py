"""Cross-check pmda.gtin against the independent python-stdnum library on every barcode.

Usage:  PYTHONPATH=src python scripts/crosscheck_gtin.py
"""
from stdnum import ean

from pmda.audit import load_items
from pmda.gtin import classify_gtin

codes = load_items()["code"].astype(str).str.strip()
ours = codes.map(lambda c: classify_gtin(c) in ("VALID", "RESTRICTED_PREFIX"))
theirs = codes.map(lambda c: len(c) in (8, 12, 13, 14) and ean.is_valid(c))
disagree = codes[ours != theirs]
print(f"Agree on {len(codes) - len(disagree):,} of {len(codes):,} barcodes")
if len(disagree):
    print("Disagreements:", disagree.head(20).tolist())
    raise SystemExit(1)
