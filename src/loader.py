"""
Load one day of the regenerated CIC-IDS2017 flows (Engelen et al., 2021).

Steps, in order:
  1. read only the columns listed in the config
  2. parse timestamps with the configured format, drop rows that cannot be parsed (counted)
  3. sort by timestamp (rows in the raw files are NOT in time order)
  4. optionally apply the timestamp shift (default -5 h, see configs/default.yaml)
  5. clip negative Flow Duration at 0 (counted)
  6. derive label columns:
       base_label   - label without the " - Attempted" suffix
       is_attempted - 1 if the label ends with "Attempted"
       is_attack    - 1 if the flow counts as an attack under the configured policy (D1)

Every count that the cleaning log needs is returned in a `stats` dict.
"""
from pathlib import Path

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_config(path=PROJECT_ROOT / "configs" / "default.yaml"):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def raw_path(day, cfg):
    return PROJECT_ROOT / cfg["data"]["raw_dir"] / cfg["data"]["file_pattern"].format(day=day)


def add_label_columns(df, cfg):
    """Add base_label, is_attempted and is_attack. Works on any frame with a 'Label' column."""
    lab = cfg["labels"]
    label = df["Label"].astype(str).str.strip()
    df["Label"] = label
    df["is_attempted"] = label.str.endswith(lab["attempted_suffix"]).astype("int8")
    df["base_label"] = label.str.replace(r"\s*-\s*" + lab["attempted_suffix"] + "$", "", regex=True)
    is_benign = label.str.upper() == lab["benign_label"].upper()
    if lab["attempted_as_attack"]:
        df["is_attack"] = (~is_benign).astype("int8")
    else:
        df["is_attack"] = ((~is_benign) & (df["is_attempted"] == 0)).astype("int8")
    return df


def load_day(day, cfg, apply_shift=True):
    """Return (flows DataFrame sorted by Timestamp, stats dict)."""
    d = cfg["data"]
    df = pd.read_csv(raw_path(day, cfg), usecols=d["columns"])
    stats = {"day": day, "rows_read": len(df)}

    df["Timestamp"] = pd.to_datetime(df["Timestamp"], format=d["timestamp_format"], errors="coerce")
    stats["unparsed_timestamps"] = int(df["Timestamp"].isna().sum())
    df = df.dropna(subset=["Timestamp"]).sort_values("Timestamp", kind="stable").reset_index(drop=True)

    stats["shift_hours_applied"] = d["timestamp_shift_hours"] if apply_shift else 0
    if apply_shift:
        df["Timestamp"] = df["Timestamp"] + pd.Timedelta(hours=d["timestamp_shift_hours"])

    stats["negative_duration"] = int((df["Flow Duration"] < 0).sum())
    if d["clip_negative_duration"]:
        df["Flow Duration"] = df["Flow Duration"].clip(lower=0)

    df = add_label_columns(df, cfg)
    stats["rows_kept"] = len(df)
    stats["attack_flows"] = int(df["is_attack"].sum())
    stats["attempted_flows"] = int(df["is_attempted"].sum())
    stats["first_timestamp"] = str(df["Timestamp"].min())
    stats["last_timestamp"] = str(df["Timestamp"].max())
    return df, stats
