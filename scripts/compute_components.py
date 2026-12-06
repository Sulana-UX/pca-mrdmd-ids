"""
mrDMD component log-energies for every eligible bin of the pre-test days (Monday, Tuesday, Wednesday).
Thursday and Friday are NOT processed here: they are held out until the M5 freeze.

Run from the project folder:
    python scripts/compute_components.py

Eligible bin = its 60-min window is complete and contained in one day and one partition (Monday: fitting or
calibration; Tuesday/Wednesday: the whole day) AND the bin itself is not empty.

Writes (git-ignored, regenerated): results/components/{day}_{size}.csv with columns
    bin_start, partition, is_empty, label, attack_flows, eligible, L1..L5, remainder
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config  # noqa: E402
from src.features import feature_matrix, monday_partition  # noqa: E402
from src import pca as pca_mod  # noqa: E402
from src.mrdmd import params  # noqa: E402
from src.scoring import window_energies  # noqa: E402
from src.windows import eligible_ends, window_bins  # noqa: E402

DAYS = ["Monday", "Tuesday", "Wednesday"]


def main():
    cfg = load_config()
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    held_out = set(cfg["evaluation"]["test_days"])
    assert not held_out & set(DAYS), "held-out days must not be processed before the M5 freeze"
    model = pca_mod.load(res / "models" / f"pca_{size}.pkl")
    p = params(cfg)
    W = window_bins(cfg)
    out_dir = res / "components"
    out_dir.mkdir(parents=True, exist_ok=True)
    role = {d: "train" for d in cfg["evaluation"]["supervised_train_days"]}
    role.update({d: "validation" for d in cfg["evaluation"]["supervised_validation_days"]})
    for day in DAYS:
        bins = pd.read_csv(ROOT / cfg["data"]["bins_dir"] / f"{day}_{size}.csv", index_col="bin_start",
                           parse_dates=True)
        Z = pca_mod.transform(model, feature_matrix(bins, cfg)[model["features"]])
        part = monday_partition(bins, cfg) if day == "Monday" else pd.Series(role[day], index=bins.index)
        ends = eligible_ends(bins.index, part.values, W)
        ends = ends[bins["is_empty"].values[ends] == 0]
        t0 = time.perf_counter()
        E = window_energies(Z, ends, W, p)
        out = pd.DataFrame({"partition": part, "is_empty": bins["is_empty"], "label": bins["label"],
                            "attack_flows": bins["attack_flows"]})
        out["eligible"] = False
        out.iloc[ends, out.columns.get_loc("eligible")] = True
        out = out.join(E)
        out.to_csv(out_dir / f"{day}_{size}.csv")
        print(f"{day}: {len(bins)} bins, {len(ends)} eligible, {time.perf_counter() - t0:.1f} s; "
              f"first eligible per partition: "
              + ", ".join(f"{k} {out.index[(out.partition == k) & out.eligible][0]:%H:%M:%S}"
                          for k in out.partition.unique() if ((out.partition == k) & out.eligible).any()))


if __name__ == "__main__":
    main()
