"""
Phase 1: reproducible check of the timestamp offset between the regenerated files and the
documented attack schedule (configs/attack_schedule.yaml).

For every documented attack on every day it uses the RAW timestamps (no shift) and reports:
  - first / last flow time of that attack label (incl. its "Attempted" variant)
  - 1st / 99th percentile times (robust to a few isolated flows)
  - offset of the first flow vs the documented CIC start, in minutes
  - share of the attack's flows inside the CIC window and inside the Engelen window,
    after applying the configured shift
  - every whole-hour shift (-12..+12 h) that puts the most flows inside the Engelen window
    (several shifts can tie when the Engelen window is wide)

Output: results/offset_check.csv and a printed table.

Usage (project folder, .venv active):
    python scripts/offset_check.py
"""
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import PROJECT_ROOT, load_config, load_day  # noqa: E402


def at(day_date, hhmm):
    return pd.Timestamp(f"{day_date} {hhmm}")


def share_inside(times, start, end):
    return float(((times >= start) & (times <= end)).mean())


def main():
    cfg = load_config()
    with open(PROJECT_ROOT / "configs" / "attack_schedule.yaml", encoding="utf-8") as f:
        schedule = yaml.safe_load(f)["attacks"]
    shift = pd.Timedelta(hours=cfg["data"]["timestamp_shift_hours"])

    rows = []
    for day in sorted({a["day"] for a in schedule}, key=cfg["data"]["days"].index):
        df, _ = load_day(day, cfg, apply_shift=False)
        day_date = df["Timestamp"].dt.date.mode()[0]
        for a in (a for a in schedule if a["day"] == day):
            t = df.loc[df["base_label"] == a["label"], "Timestamp"]
            row = {"day": day, "attack": a["label"], "flows": len(t),
                   "cic_start": a["cic"][0], "cic_end": a["cic"][1],
                   "engelen_start": a["engelen"][0], "engelen_end": a["engelen"][1]}
            if len(t) == 0:
                row["note"] = "no flows with this label"
                rows.append(row)
                continue

            cic_s, cic_e = at(day_date, a["cic"][0]), at(day_date, a["cic"][1]) + pd.Timedelta(seconds=59)
            eng_s, eng_e = at(day_date, a["engelen"][0]), at(day_date, a["engelen"][1])
            shares = {h: share_inside(t + pd.Timedelta(hours=h), eng_s, eng_e) for h in range(-12, 13)}
            best_share = max(shares.values())
            best = [h for h, s in shares.items() if s == best_share]   # wide windows can give ties

            row.update({
                "raw_first": t.min().strftime("%H:%M:%S"),
                "raw_last": t.max().strftime("%H:%M:%S"),
                "raw_p01": t.quantile(0.01).strftime("%H:%M:%S"),
                "raw_p99": t.quantile(0.99).strftime("%H:%M:%S"),
                "first_minus_cic_start_min": round((t.min() - cic_s).total_seconds() / 60, 1),
                "shifted_first": (t.min() + shift).strftime("%H:%M:%S"),
                "shifted_last": (t.max() + shift).strftime("%H:%M:%S"),
                "flows_outside_cic_after_shift": int((~((t + shift >= cic_s) & (t + shift <= cic_e))).sum()),
                "share_in_cic_after_shift": round(share_inside(t + shift, cic_s, cic_e), 4),
                "share_in_engelen_after_shift": round(share_inside(t + shift, eng_s, eng_e), 4),
                "whole_hour_shifts_with_max_share": " ".join(str(h) for h in best),
                "max_share_in_engelen": round(best_share, 4),
            })
            rows.append(row)

    out = pd.DataFrame(rows)
    out_path = PROJECT_ROOT / cfg["data"]["results_dir"] / "offset_check.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)

    show = ["day", "attack", "flows", "cic_start", "cic_end", "raw_first", "raw_last",
            "shifted_first", "shifted_last", "flows_outside_cic_after_shift",
            "share_in_engelen_after_shift", "whole_hour_shifts_with_max_share"]
    with pd.option_context("display.width", 250, "display.max_columns", None):
        print(out[[c for c in show if c in out.columns]].to_string(index=False))
    print(f"\nConfigured shift: {cfg['data']['timestamp_shift_hours']} h")
    print("Saved:", out_path)


if __name__ == "__main__":
    main()
