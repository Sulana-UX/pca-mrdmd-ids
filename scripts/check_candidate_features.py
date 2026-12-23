"""
Exploratory check of candidate extra features (MONDAY FITTING BINS ONLY).

Question: besides the 15 features in configs/default.yaml, are there columns inside the
proposal's feature categories ("TCP flag counts", "flow-duration summaries") that carry
non-trivial, non-redundant information on benign Monday-morning traffic?

Leakage rule: only Monday flows starting before monday_split.boundary are read into the
statistics. No attack day, no label, no detector output is used. This script changes nothing
in the config; it only prints a report and writes results/candidate_features_check.txt.

Usage (from the project root):
    python scripts/check_candidate_features.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.binning import make_bins, feature_names  # noqa: E402
from src.features import monday_partition, near_constant  # noqa: E402
from src.loader import load_config, raw_path, add_label_columns  # noqa: E402

# candidate -> (flow column, aggregation); all inside the proposal's categories
CANDIDATES = {
    "fin_count":     ("FIN Flag Count", "sum"),
    "psh_count":     ("PSH Flag Count", "sum"),
    "ack_count":     ("ACK Flag Count", "sum"),
    "urg_count":     ("URG Flag Count", "sum"),
    "cwr_count":     ("CWR Flag Count", "sum"),
    "ece_count":     ("ECE Flag Count", "sum"),
    "median_dur_us": ("Flow Duration", "median"),
    "max_dur_us":    ("Flow Duration", "max"),
}


def load_monday(cfg):
    d = cfg["data"]
    cols = list(dict.fromkeys(d["columns"] + [c for c, _ in CANDIDATES.values()]))
    df = pd.read_csv(raw_path("Monday", cfg), usecols=cols)
    df["Timestamp"] = pd.to_datetime(df["Timestamp"], format=d["timestamp_format"], errors="coerce")
    df = df.dropna(subset=["Timestamp"]).sort_values("Timestamp", kind="stable").reset_index(drop=True)
    df["Timestamp"] = df["Timestamp"] + pd.Timedelta(hours=d["timestamp_shift_hours"])
    if d["clip_negative_duration"]:
        df["Flow Duration"] = df["Flow Duration"].clip(lower=0)
    return add_label_columns(df, cfg)


def pca_k(X, target):
    Z = (X - X.mean()) / X.std(ddof=0)
    s = np.linalg.svd(Z.to_numpy(), compute_uv=False)
    ev = s**2 / np.sum(s**2)
    cum = np.cumsum(ev)
    k = int(np.searchsorted(cum, target) + 1)
    return k, cum[k - 1]


def main():
    cfg = load_config()
    bin_size = cfg["binning"]["bin_size"]
    tol = cfg["features"]["near_constant_tolerance"]
    target = cfg["pca"]["explained_variance"] if "pca" in cfg and "explained_variance" in cfg["pca"] else 0.95

    df = load_monday(cfg)
    bins = make_bins(df, cfg, bin_size)
    part = monday_partition(bins, cfg)
    keep = (part == "fitting") & (bins["is_empty"] == 0)

    start = df["Timestamp"].dt.floor(bin_size)
    g = df.groupby(start)
    for name, (col, how) in CANDIDATES.items():
        bins[name] = g[col].agg(how).reindex(bins.index).fillna(0)

    base = feature_names(cfg)
    cand = list(CANDIDATES)
    X = np.log1p(bins.loc[keep, base + cand].astype(float))

    lines = []
    out = lines.append
    out(f"Monday fitting bins used (non-empty): {int(keep.sum())}   bin size {bin_size}")
    out(f"Near-constant tolerance (sd after log1p): {tol}\n")

    out("Candidate         sd(log1p)  %bins>0  max |corr| with current 15   (most correlated)")
    corr = X.corr()
    for c in cand:
        sd = X[c].std()
        nz = 100 * (bins.loc[keep, c] > 0).mean()
        cc = corr.loc[c, base].abs().dropna()
        top = f"{cc.max():8.3f}                    ({cc.idxmax()})" if len(cc) else "     n/a                    (constant)"
        out(f"{c:16s}  {sd:9.3f}  {nz:6.1f}%  {top}")

    dropped = near_constant(X[cand], tol)
    out(f"\nWould be dropped as near-constant: {dropped if dropped else 'none'}")

    out("\nCorrelation among candidates that survive (|r|):")
    surv = [c for c in cand if c not in dropped]
    out(corr.loc[surv, surv].abs().round(2).to_string())

    k0, v0 = pca_k(X[base], target)
    k1, v1 = pca_k(X[base + surv], target)
    out(f"\nPCA components for {target:.0%} variance (fitting bins, standardised):")
    out(f"  current 15 features         : k = {k0} ({v0:.1%})")
    out(f"  15 + {len(surv)} surviving candidates: k = {k1} ({v1:.1%})")

    text = "\n".join(lines)
    print(text)
    res = ROOT / "results"
    res.mkdir(exist_ok=True)
    (res / "candidate_features_check.txt").write_text(text + "\n", encoding="utf-8")
    print(f"\nWritten: {res / 'candidate_features_check.txt'}")


if __name__ == "__main__":
    main()
