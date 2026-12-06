"""
Build the 10 s (primary) and 60 s (secondary) bins for Monday-Friday.

Run from the project folder:
    python scripts/make_bins.py

Writes:
    data/bins/<Day>_<size>.csv      one file per day and bin size (git-ignored)
    results/bins_summary.csv        one line per day and bin size (printed too)
    results/bins_run.txt            commit, time and settings of this run

Checks that the bins keep every flow and every attack flow (sums must match the loader counts).
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config, load_day  # noqa: E402
from src.binning import make_bins, feature_names  # noqa: E402


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def main():
    cfg = load_config()
    d = cfg["data"]
    sizes = [cfg["binning"]["bin_size"], cfg["binning"]["bin_size_secondary"]]
    bins_dir = ROOT / d["bins_dir"]
    res_dir = ROOT / d["results_dir"]
    bins_dir.mkdir(parents=True, exist_ok=True)
    res_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for day in d["days"]:
        df, stats = load_day(day, cfg)
        for size in sizes:
            b = make_bins(df, cfg, size)
            if b["flows"].sum() != stats["rows_kept"] or b["attack_flows"].sum() != stats["attack_flows"]:
                raise RuntimeError(f"{day} {size}: bins lost flows")
            b.to_csv(bins_dir / f"{day}_{size}.csv")
            occupied = b[b["is_empty"] == 0]
            rows.append({
                "day": day, "bin_size": size,
                "first_bin": b.index.min().strftime("%H:%M:%S"),
                "last_bin": b.index.max().strftime("%H:%M:%S"),
                "hours": round(len(b) * pd.Timedelta(size).total_seconds() / 3600, 2),
                "bins": len(b),
                "empty_bins": int(b["is_empty"].sum()),
                "positive_bins": int(b["label"].sum()),
                "flows": int(b["flows"].sum()),
                "attack_flows": int(b["attack_flows"].sum()),
                "median_flows_per_bin": float(occupied["flows"].median()),
                "max_flows_per_bin": int(b["flows"].max()),
            })
        print(f"{day}: done")

    summary = pd.DataFrame(rows)
    summary.to_csv(res_dir / "bins_summary.csv", index=False)
    with open(res_dir / "bins_run.txt", "w", encoding="utf-8") as f:
        f.write(f"time: {datetime.now():%Y-%m-%d %H:%M}\ncommit: {git_commit()}\n"
                f"bin sizes: {sizes}\nfeatures: {feature_names(cfg)}\n"
                f"timestamp shift (h): {d['timestamp_shift_hours']}\n"
                f"attempted_as_attack: {cfg['labels']['attempted_as_attack']}\n")
    pd.set_option("display.width", 200)
    print()
    print(summary.to_string(index=False))
    print(f"\nSaved bins to {bins_dir} and summary to {res_dir / 'bins_summary.csv'}")


if __name__ == "__main__":
    main()
