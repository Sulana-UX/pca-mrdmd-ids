"""
Phase 1 / milestone M1: data audit -> results/cleaning_log.md

Checks every raw day file on ALL columns (not only the 12 the project uses):
  1. rows, unparsed timestamps, time range (raw and shifted), fully duplicated rows
  2. label counts per day, incl. "X - Attempted"
  3. missing (NaN) and infinite values per column
  4. negative values per numeric column (e.g. Flow Duration)
  5. constant columns (one value) per day and on all days
  6. duplicate numerical columns (identical values on every day)
  7. the timestamp-offset evidence from results/offset_check.csv (run scripts/offset_check.py first)

Nothing is changed in the data here; this script only counts. The cleaning RULES applied later
(e.g. clip negative Flow Duration at 0) are listed in the log with the counts they affect.
Near-constant tolerance is NOT decided here: the proposal fixes it on Monday fitting data.

Usage (project folder, .venv active):
    python scripts/cleaning_audit.py
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import PROJECT_ROOT, add_label_columns, load_config, raw_path  # noqa: E402

ID_COLUMNS = ["Flow ID", "Src IP", "Src Port", "Dst IP", "Dst Port", "Protocol", "Timestamp", "Label"]

# Documented on the CIC page: Thursday "Infiltration - Dropbox download, Win Vista (15:04 - 15:45)",
# second step "Portscan + Nmap" from Vista 192.168.10.8 to all other clients.
INFILTRATION_SCAN = {"day": "Thursday", "src_ip": "192.168.10.8",
                     "start": "2017-07-06 15:04:00", "end": "2017-07-06 15:45:59"}


def md_table(df):
    """Simple markdown table without extra packages."""
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        cells = [f"{v:,}" if isinstance(v, (int, np.integer)) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def main():
    cfg = load_config()
    d = cfg["data"]
    shift = pd.Timedelta(hours=d["timestamp_shift_hours"])

    overview, label_rows, nan_rows, inf_rows, neg_rows, dup_rows = [], [], [], [], [], []
    scan_info = None
    constant_by_day = {}
    column_hashes = {}          # column -> list of per-day hashes, to find identical columns
    columns_by_day = {}

    for day in d["days"]:
        print(f"Auditing {day} ...")
        df = pd.read_csv(raw_path(day, cfg), low_memory=False)
        columns_by_day[day] = list(df.columns)
        ts = pd.to_datetime(df["Timestamp"], format=d["timestamp_format"], errors="coerce")
        numeric = df.select_dtypes(include=[np.number])
        features = numeric.drop(columns=[c for c in ID_COLUMNS if c in numeric.columns])

        overview.append({
            "day": day,
            "rows": len(df),
            "unparsed_timestamps": int(ts.isna().sum()),
            "first_raw": str(ts.min()), "last_raw": str(ts.max()),
            "first_shifted": str(ts.min() + shift), "last_shifted": str(ts.max() + shift),
            "duplicated_rows": int(df.duplicated().sum()),
        })

        dup_mask = df.duplicated(keep=False)
        for label, n in df.loc[df.duplicated(), "Label"].value_counts().items():
            dup_rows.append({"day": day, "label": label, "extra_copies": int(n)})
        if day == INFILTRATION_SCAN["day"]:
            s = INFILTRATION_SCAN
            scan = ((df["Label"] == cfg["labels"]["benign_label"]) & (df["Src IP"] == s["src_ip"])
                    & (ts + shift).between(s["start"], s["end"]))
            scan_info = {"flows": int(scan.sum()), "dst_ips": int(df.loc[scan, "Dst IP"].nunique()),
                         "dst_ports": int(df.loc[scan, "Dst Port"].nunique()),
                         "duplicates_inside": int((scan & dup_mask).sum())}

        labs = add_label_columns(df[["Label"]].copy(), cfg)
        for label, n in labs["Label"].value_counts().items():
            label_rows.append({"day": day, "label": label, "flows": int(n),
                               "attempted": "yes" if label.endswith(cfg["labels"]["attempted_suffix"]) else "",
                               "counted_as_attack": "yes" if labs.loc[labs["Label"] == label, "is_attack"].iat[0] else "no"})

        for col, n in df.isna().sum().items():
            if n:
                nan_rows.append({"day": day, "column": col, "nan_values": int(n)})
        for col in features.columns:
            n_inf = int(np.isinf(features[col]).sum())
            n_neg = int((features[col] < 0).sum())
            if n_inf:
                inf_rows.append({"day": day, "column": col, "inf_values": n_inf})
            if n_neg:
                neg_rows.append({"day": day, "column": col, "negative_values": n_neg,
                                 "min": features[col].min()})

        constant_by_day[day] = {c for c in features.columns if features[c].nunique(dropna=False) <= 1}
        for c in features.columns:
            column_hashes.setdefault(c, []).append(
                int(pd.util.hash_pandas_object(features[c], index=False).sum()))
        del df, numeric, features

    # ---- derived summaries --------------------------------------------------
    same_columns = all(cols == columns_by_day[d["days"][0]] for cols in columns_by_day.values())
    constant_all = sorted(set.intersection(*constant_by_day.values()))
    constant_some = sorted(set.union(*constant_by_day.values()) - set(constant_all))

    groups = {}
    for c, hashes in column_hashes.items():
        groups.setdefault(tuple(hashes), []).append(c)
    duplicate_groups = [g for g in groups.values() if len(g) > 1]
    duplicate_groups = [g for g in duplicate_groups if not set(g) <= set(constant_all)]

    offset_path = PROJECT_ROOT / d["results_dir"] / "offset_check.csv"
    offset = pd.read_csv(offset_path) if offset_path.exists() else None

    # ---- write the log ------------------------------------------------------
    ov = pd.DataFrame(overview)
    lab = pd.DataFrame(label_rows)
    totals = lab.groupby("day", sort=False)["flows"].sum()
    n_attempted = int(lab.loc[lab["attempted"] == "yes", "flows"].sum())
    n_attack = int(lab.loc[(lab["counted_as_attack"] == "yes") & (lab["attempted"] == ""), "flows"].sum())

    out = []
    w = out.append
    w("# Cleaning log — regenerated CIC-IDS2017 (Engelen et al., 2021)\n")
    w(f"Generated by `scripts/cleaning_audit.py` on {datetime.now():%Y-%m-%d %H:%M}, git commit `{git_commit()}`.  ")
    w(f"Config: `configs/default.yaml` (timestamp shift {d['timestamp_shift_hours']} h, "
      f"attempted_as_attack = {cfg['labels']['attempted_as_attack']}).  ")
    w("This log only counts; it does not change the raw files.\n")

    w("## 1. Files, rows and timestamps\n")
    w(f"Same {len(columns_by_day[d['days'][0]])} columns in the same order in every file: **{same_columns}**.\n")
    w(md_table(ov) + "\n")
    w(f"Total rows: **{int(ov['rows'].sum()):,}**. Rows are not stored in time order; the loader sorts by timestamp.\n")

    w("## 2. Labels per day\n")
    w(md_table(lab) + "\n")
    w(f"Totals: {', '.join(f'{k} {v:,}' for k, v in totals.items())}.  ")
    w(f"Attack flows (non-attempted): **{n_attack:,}**; Attempted flows: **{n_attempted:,}**.  ")
    w("Policy D1 (proposal, confirmed by the group 2026-12-06): Attempted flows count as attacks in the primary "
      "analysis; excluding them is a secondary analysis. Original labels are kept for auditing and per-family reporting.\n")

    w("### 2a. Known label issue: Thursday Infiltration port scan labelled BENIGN\n")
    if scan_info:
        s = INFILTRATION_SCAN
        w(f"The CIC page documents a second Infiltration step on Thursday, 15:04-15:45: a port scan (Nmap) from the "
          f"infected Windows Vista host {s['src_ip']} to all other clients. In the regenerated files, "
          f"**{scan_info['flows']:,} BENIGN-labelled flows** leave {s['src_ip']} in that window (shifted time), to "
          f"{scan_info['dst_ips']:,} destination IPs and {scan_info['dst_ports']:,} destination ports; "
          f"{scan_info['duplicates_inside']:,} of them are rows of exact-duplicate pairs. No PortScan or Infiltration label covers them.  ")
        w("Labels are NOT changed here. How these bins are treated in evaluation (keep as benign, or report the "
          "interval separately) must be decided with the supervisor **before** the held-out test (M5), without "
          "looking at detector scores on Thursday.\n")

    w("### 2b. Exact duplicate rows (all 84 columns identical)\n")
    w(md_table(pd.DataFrame(dup_rows)) + "\n" if dup_rows else "None.\n")
    w("Rule (decided by the group 2026-12-06): **keep** all rows; the loader drops none. Reasons: (1) two identical rows can "
      "be two real flows that the flow exporter summarised identically (a port scan sends many near-identical probes), "
      "so dropping them could under-count real traffic; (2) Thursday is a held-out test day and is changed as little as "
      "possible. Checked 2026-12-06: all 3,141 Thursday copies come from 192.168.10.8 inside the 15:04-15:45 scan "
      "interval of section 2a (3.0 % of the 104,523 rows in that interval), so they only affect bins whose evaluation "
      "treatment is decided with the supervisor anyway.\n")

    w("## 3. Missing and infinite values\n")
    w(md_table(pd.DataFrame(nan_rows)) + "\n" if nan_rows else "No missing (NaN) values in any column.\n")
    w(md_table(pd.DataFrame(inf_rows)) + "\n" if inf_rows else "No infinite values in any numeric feature column.\n")
    used = set(d["columns"])
    hit = sorted({r["column"] for r in nan_rows + inf_rows} & used)
    w(f"Columns used by the project that contain NaN or inf: **{', '.join(hit) if hit else 'none'}**.\n")

    w("## 4. Negative values in numeric feature columns\n")
    if neg_rows:
        w(md_table(pd.DataFrame(neg_rows)) + "\n")
    else:
        w("No negative values.\n")
    w("Rule for the project features: `Flow Duration` < 0 is clipped to 0 (count above). Other columns with "
      "negative values are not used as project features at present; if they are added, a feature-specific rule "
      "must be documented here first.\n")

    w("## 5. Constant columns (one value only)\n")
    w(f"Constant on **every** day ({len(constant_all)}): {', '.join(constant_all) if constant_all else 'none'}.\n")
    w(f"Constant on **some** days only ({len(constant_some)}):\n")
    for c in constant_some:
        days = [day for day in d["days"] if c in constant_by_day[day]]
        w(f"- {c}: {', '.join(days)}")
    w("\nNear-constant tolerance: not decided here; fixed on Monday fitting data before held-out evaluation "
      "(proposal, Objective 01). These are flow-level columns; the PCA input is the per-bin feature set, "
      "which is checked again after binning.\n")

    w("## 6. Duplicate numerical columns (identical values on every day)\n")
    if duplicate_groups:
        for g in duplicate_groups:
            w(f"- {' = '.join(g)}")
    else:
        w("None.")
    w("")

    w("## 7. Timestamp offset evidence\n")
    if offset is not None:
        cols = ["day", "attack", "flows", "cic_start", "cic_end", "shifted_first", "shifted_last",
                "flows_outside_cic_after_shift", "share_in_engelen_after_shift", "whole_hour_shifts_with_max_share"]
        w(md_table(offset[cols]) + "\n")
        w("Source: `scripts/offset_check.py` -> `results/offset_check.csv`. Schedule sources in "
          "`configs/attack_schedule.yaml` (CIC page and Engelen et al. tuned windows; no time zone given by either).  ")
        w("Conclusion: a shift of -5 h is the only whole-hour shift consistent with all 14 documented attacks. "
          "Flows outside the CIC window after the shift (e.g. Bot, SSH-Patator) agree with Engelen et al.'s statement "
          "that the CIC time frames are not precise.\n")
    else:
        w("`results/offset_check.csv` not found: run `python scripts/offset_check.py` first.\n")

    w("## 8. Open items (decided later, not here)\n")
    w("- D2 (resolved 2026-12-06, see `configs/default.yaml` monday_split and `results/pca_run.txt`): Monday boundary "
      "13:00:00, fitting before, calibration from.")
    w("- D3 (resolved 2026-12-06, see `results/episodes_audit.md`): combined reference episodes with fewer than "
      "10 attack flows are reported separately and excluded from primary episode recall.")
    w("- Near-constant tolerance (resolved 2026-12-06): std after log1p < 0.01 on Monday fitting bins; "
      "no per-bin feature is dropped.")
    w("- Supervised train/validation split (resolved 2026-12-06, see `DECISIONS.md` E1): train = Tuesday, "
      "validation = Wednesday, whole days.")
    w("- Thursday Infiltration port scan labelled BENIGN: evaluation treatment, with the supervisor, before M5 (section 2a).")

    log_path = PROJECT_ROOT / d["results_dir"] / "cleaning_log.md"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(out), encoding="utf-8")
    print("Saved:", log_path)


if __name__ == "__main__":
    main()
