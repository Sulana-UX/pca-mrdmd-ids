"""
Anomaly score per bin (proposal, Objective 3).

1. components at the current bin (from mrdmd.current_components): L1 .. LL and the unresolved remainder
2. energy of each scored component = sum of squares / number of retained PCs, then log(1 + energy)
3. robust normalisation per component with median and MAD from eligible Monday CALIBRATION bins only:
       z = (x - median) / (1.4826 * MAD + eps)
4. primary score = max over the scored components (the arg-max is recorded); "sum" is the secondary aggregation
Scored components: levels 2..L and the remainder; level 1 is added only in the level-1 ablation.
"""
import numpy as np
import pandas as pd

from src.mrdmd import current_components


def log_energy(comp, q):
    """dict name -> vector  ->  dict name -> log(1 + sum of squares / q)."""
    return {k: float(np.log1p(np.sum(np.asarray(v) ** 2) / q)) for k, v in comp.items()}


def window_energies(Z, ends, W, p):
    """Log-energies of every component for windows ending at the given positions. Z: DataFrame bins x PCs."""
    rows = []
    q = Z.shape[1]
    for i in ends:
        comp, _ = current_components(Z.values[i - W + 1:i + 1].T, p)
        rows.append({"bin_start": Z.index[i], **log_energy(comp, q)})
    return pd.DataFrame(rows).set_index("bin_start")


def scored_components(columns, include_level1):
    levels = [c for c in columns if c.startswith("L") and c[1:].isdigit()]
    deep = [c for c in levels if c != "L1"]
    return (["L1"] if include_level1 else []) + deep + ["remainder"]


def fit_normaliser(E_cal, components, cfg):
    """Median and MAD of each component on eligible Monday calibration bins."""
    med = E_cal[components].median()
    mad = (E_cal[components] - med).abs().median()
    return {"components": list(components), "median": med.to_dict(), "mad": mad.to_dict(),
            "mad_scale": cfg["scoring"]["mad_scale"], "eps": cfg["scoring"]["mad_eps"]}


def normalise(E, norm):
    c = norm["components"]
    med, mad = pd.Series(norm["median"])[c], pd.Series(norm["mad"])[c]
    return (E[c] - med) / (norm["mad_scale"] * mad + norm["eps"])


def aggregate(Zn, how="max"):
    """Score per bin and, for max, the component that gave it."""
    if how == "max":
        return Zn.max(axis=1), Zn.idxmax(axis=1)
    if how == "sum":
        return Zn.sum(axis=1), pd.Series("sum", index=Zn.index)
    raise ValueError(how)


def threshold(cal_scores, percentile):
    return float(np.percentile(np.asarray(cal_scores, dtype=float), percentile))


def threshold_stability(cal_scores, percentile):
    """Threshold from the earlier and from the later half of the calibration scores (time order)."""
    s = np.asarray(cal_scores, dtype=float)
    h = len(s) // 2
    return {"all": threshold(s, percentile), "early_half": threshold(s[:h], percentile),
            "late_half": threshold(s[h:], percentile)}
