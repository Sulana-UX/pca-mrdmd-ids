"""
Turn one day of flows into a regular time series of bins (Objective 1).

Input: the sorted, cleaned flow table from src.loader.load_day.
Output: one row per bin (e.g. every 10 s), indexed by the bin start time.

A flow belongs to the bin in which it STARTS (its Timestamp), as in the proposal's
primary label rule. Bins with no flows are kept (zero-filled) so that the series is
regularly sampled for DMD; they are marked with is_empty = 1 and are excluded from
the primary detection metrics later.

Columns of the output:
  features   - the names listed in config features.per_bin (+ one count per service port)
  is_empty   - 1 if no flow started in the bin
  attack_flows, attempted_flows - counts under the configured label policy (D1)
  label      - 1 if attack_flows >= labels.bin_positive_min_attack_flows
  attack_labels - attack families present in the bin, e.g. "DoS Hulk|DoS GoldenEye" (for per-family reporting)

No log transform or scaling happens here: that belongs to the PCA step, which is fitted
on Monday fitting data only.
"""
import pandas as pd

# per-bin feature name -> (flow column, aggregation)
FEATURES = {
    "flows":         ("Timestamp", "size"),
    "fwd_pkts":      ("Total Fwd Packet", "sum"),
    "bwd_pkts":      ("Total Bwd packets", "sum"),
    "fwd_bytes":     ("Total Length of Fwd Packet", "sum"),
    "bwd_bytes":     ("Total Length of Bwd Packet", "sum"),
    "mean_dur_us":   ("Flow Duration", "mean"),
    "median_dur_us": ("Flow Duration", "median"),   # added 2026-12-25 (DECISIONS B4b)
    "syn_count":     ("SYN Flag Count", "sum"),
    "rst_count":     ("RST Flag Count", "sum"),
    "uniq_src_ip":   ("Src IP", "nunique"),
    "uniq_dst_ip":   ("Dst IP", "nunique"),
    "uniq_dst_port": ("Dst Port", "nunique"),
}


def feature_names(cfg):
    """Names of the per-bin feature columns, in a fixed order."""
    names = list(cfg["features"]["per_bin"])
    unknown = [n for n in names if n not in FEATURES]
    if unknown:
        raise ValueError(f"Unknown per-bin features in config: {unknown}")
    return names + [f"port_{p}" for p in cfg["features"]["service_ports"]]


def make_bins(df, cfg, bin_size):
    """Aggregate a flow table (one day) into regular bins of length bin_size (e.g. '10s')."""
    if df.empty:
        raise ValueError("No flows to bin")
    start = df["Timestamp"].dt.floor(bin_size)
    g = df.groupby(start)

    out = pd.DataFrame(index=g.size().index)
    for name in cfg["features"]["per_bin"]:
        col, how = FEATURES[name]
        out[name] = g.size() if how == "size" else g[col].agg(how)
    for p in cfg["features"]["service_ports"]:
        out[f"port_{p}"] = (df["Dst Port"] == p).groupby(start).sum()

    out["attack_flows"] = g["is_attack"].sum()
    out["attempted_flows"] = g["is_attempted"].sum()
    attacks = df[df["is_attack"] == 1]
    out["attack_labels"] = (attacks.groupby(start[attacks.index])["base_label"]
                            .agg(lambda s: "|".join(sorted(s.unique()))))

    # regular grid from the first to the last occupied bin; empty bins zero-filled and marked
    grid = pd.date_range(out.index.min(), out.index.max(), freq=bin_size)
    out = out.reindex(grid)
    out.insert(0, "is_empty", out["attack_flows"].isna().astype("int8"))
    out["attack_labels"] = out["attack_labels"].fillna("")
    num = [c for c in out.columns if c != "attack_labels"]
    out[num] = out[num].fillna(0)

    int_cols = [c for c in num if c not in ("mean_dur_us", "median_dur_us")]
    out[int_cols] = out[int_cols].astype("int64")
    out["label"] = (out["attack_flows"] >= cfg["labels"]["bin_positive_min_attack_flows"]).astype("int8")
    out.index.name = "bin_start"
    return out
