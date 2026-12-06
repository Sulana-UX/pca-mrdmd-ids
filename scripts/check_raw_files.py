"""
Phase 0 check: for every raw Engelen CSV, print the row count, the number of
columns and whether the 12 columns used by the project exist with the exact spelling.

Usage (from the project folder, with .venv active):
    python scripts/check_raw_files.py
"""
from pathlib import Path

import pandas as pd

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
NEEDED = ["Src IP", "Dst IP", "Dst Port", "Timestamp", "Label", "Flow Duration",
          "Total Fwd Packet", "Total Bwd packets",
          "Total Length of Fwd Packet", "Total Length of Bwd Packet",
          "SYN Flag Count", "RST Flag Count"]

first_columns = None
for day in DAYS:
    path = RAW_DIR / f"{day}-WorkingHours.csv"
    if not path.exists():
        print(f"{day:<10} MISSING: {path}")
        continue

    columns = list(pd.read_csv(path, nrows=0).columns)
    with open(path, "rb") as f:
        n_rows = sum(1 for _ in f) - 1          # minus the header line

    missing = [c for c in NEEDED if c not in columns]
    print(f"{day:<10} rows={n_rows:>10,}  columns={len(columns)}  "
          f"missing needed columns: {missing if missing else 'none'}")

    if first_columns is None:
        first_columns = columns
    elif columns != first_columns:
        print(f"           NOTE: column list differs from {DAYS[0]}")

if first_columns:
    print(f"\nAll {len(first_columns)} columns (from the first file):")
    for i, c in enumerate(first_columns, 1):
        print(f"  {i:>2}. {c}")
