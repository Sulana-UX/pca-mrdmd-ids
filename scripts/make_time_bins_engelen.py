"""
Engelen et al. improved CIC-IDS2017 (dataset.zip: Monday..Friday-WorkingHours.csv)
-> regular time bins + plot.

Usage:
    python make_time_bins_engelen.py Tuesday-WorkingHours.csv            # 1-minute bins
    python make_time_bins_engelen.py Tuesday-WorkingHours.csv 10s        # 10-second bins

Notes
 * Timestamp format here is dd/mm/YYYY hh:mm:ss AM/PM (12-hour, with seconds).
 * Timestamps in this dataset are +5 hours ahead of the documented attack times
   (e.g. FTP-Patator documented 09:20-10:20 appears at 14:20-15:20), so the script
   shifts them back by 5 hours. Change SHIFT_HOURS if you want the raw times.
 * Rows are NOT in time order, so we sort.
 * "X - Attempted" flows (no payload) are NOT counted as attacks (Lanvin et al. did the same);
   they are reported separately in attempted_frac.
"""
import sys
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

csv_path = Path(sys.argv[1])
BIN = sys.argv[2] if len(sys.argv) > 2 else "1min"
SHIFT_HOURS = -5
FMT = "%d/%m/%Y %I:%M:%S %p"

# ---- 1. Load only the needed columns --------------------------------------
cols = ["Src IP", "Dst IP", "Dst Port", "Timestamp", "Label", "Flow Duration",
        "Total Fwd Packet", "Total Bwd packets",
        "Total Length of Fwd Packet", "Total Length of Bwd Packet",
        "SYN Flag Count", "RST Flag Count"]
df = pd.read_csv(csv_path, usecols=cols)
print("Loaded:", df.shape)

# ---- 2. Timestamp -----------------------------------------------------------
df["Timestamp"] = pd.to_datetime(df["Timestamp"], format=FMT, errors="coerce")
print("Unparsed timestamps:", int(df["Timestamp"].isna().sum()))
df = df.dropna(subset=["Timestamp"]).sort_values("Timestamp")
df["Timestamp"] = df["Timestamp"] + pd.Timedelta(hours=SHIFT_HOURS)
print("Time range (after shift):", df["Timestamp"].min(), "->", df["Timestamp"].max())

# ---- 3. Labels --------------------------------------------------------------
df["Label"] = df["Label"].astype(str).str.strip()
df["is_attempted"] = df["Label"].str.endswith("Attempted").astype(int)
df["is_attack"] = ((df["Label"].str.upper() != "BENIGN") & (df["is_attempted"] == 0)).astype(int)
df["Flow Duration"] = df["Flow Duration"].clip(lower=0)      # a few negative durations exist (Friday)

# ---- 4. Aggregate into bins -------------------------------------------------
g = df.groupby(df["Timestamp"].dt.floor(BIN))
bins = pd.DataFrame({
    "flows":         g.size(),
    "fwd_pkts":      g["Total Fwd Packet"].sum(),
    "bwd_pkts":      g["Total Bwd packets"].sum(),
    "fwd_bytes":     g["Total Length of Fwd Packet"].sum(),
    "bwd_bytes":     g["Total Length of Bwd Packet"].sum(),
    "mean_dur_us":   g["Flow Duration"].mean(),
    "syn_count":     g["SYN Flag Count"].sum(),
    "rst_count":     g["RST Flag Count"].sum(),
    "uniq_src_ip":   g["Src IP"].nunique(),
    "uniq_dst_ip":   g["Dst IP"].nunique(),
    "uniq_dst_port": g["Dst Port"].nunique(),
    "attack_frac":   g["is_attack"].mean(),
    "attempted_frac": g["is_attempted"].mean(),
})
bins["label_any"] = (bins["attack_frac"] > 0).astype(int)
bins["label_majority"] = (bins["attack_frac"] > 0.5).astype(int)

# ---- 5. Regular spacing (DMD needs it): fill empty bins with zeros ---------
full = pd.date_range(bins.index.min(), bins.index.max(), freq=BIN)
print(f"Bins: {len(full)}  (empty bins filled with 0: {len(full) - len(bins)})")
bins = bins.reindex(full).fillna(0)

out_csv = csv_path.with_name(f"{csv_path.stem}_bins_{BIN}.csv")
bins.to_csv(out_csv, index_label="time")
print("Saved:", out_csv)

# ---- 6. Plot ----------------------------------------------------------------
fig, ax = plt.subplots(3, 1, figsize=(12, 7), sharex=True)
ax[0].plot(bins.index, bins["flows"], lw=0.8);                       ax[0].set_ylabel("flows / bin")
ax[1].plot(bins.index, bins["fwd_bytes"] + bins["bwd_bytes"], lw=0.8); ax[1].set_ylabel("bytes / bin")
ax[2].plot(bins.index, bins["uniq_dst_port"], lw=0.8);               ax[2].set_ylabel("unique dst ports")
for t in bins.index[bins["label_any"] == 1]:
    for a in ax:
        a.axvspan(t, t + pd.Timedelta(BIN), color="red", alpha=0.2, lw=0)
fig.suptitle(f"{csv_path.name}  ({BIN} bins; red = bins with attack flows; times shifted {SHIFT_HOURS:+d} h)")
fig.tight_layout()
out_png = csv_path.with_name(f"{csv_path.stem}_bins_{BIN}.png")
fig.savefig(out_png, dpi=130)
print("Saved:", out_png)
