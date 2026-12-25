"""
Anomaly score per bin (proposal, Objective 3).

1. components at the current bin (from mrdmd.current_components): L1 .. LL and the unresolved remainder
2. energy of each scored component = sum of squares / number of retained PCs, then log(1 + energy)
3. normalisation per component, fitted on eligible Monday CALIBRATION bins only:
   - PRIMARY (deviation from the proposal, DECISIONS I.1, 2026-12-25): quantile normalisation. Each component is
     replaced by its empirical CDF value over the calibration bins, on a 0-1 scale.
   - SECONDARY (as in the proposal): z = (x - median) / (1.4826 * MAD + eps). On Monday the MAD of the level
     components is almost zero, so L5 decides 98 % of the max scores above the threshold (DECISIONS H2).
4. score = max over the scored components (the arg-max is recorded); "sum" is the secondary aggregation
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


def fit_quantile_normaliser(E_cal, components):
    """Secondary variant (DECISIONS I.1): keep the sorted Monday calibration values of each component."""
    return {"components": list(components),
            "sorted": {c: np.sort(E_cal[c].to_numpy(dtype=float)).tolist() for c in components}}


def quantile_normalise(E, qnorm):
    """Empirical CDF of each component over the calibration bins: share of calibration values <= x.

    Divided by n + 1, so the score is always below 1, even for a value above every calibration value.
    All components end up on the same 0-1 scale.
    """
    out = {}
    for c in qnorm["components"]:
        ref = np.asarray(qnorm["sorted"][c])
        out[c] = np.searchsorted(ref, E[c].to_numpy(dtype=float), side="right") / (len(ref) + 1)
    return pd.DataFrame(out, index=E.index)


def quantile_aggregate(Fn, E, qnorm):
    """Max of the quantile scores, plus the component that gave it.

    Ties (most often several components above their calibration maximum) go to the component that is
    furthest past its calibration maximum, measured relative to its calibration range (max - median).
    """
    score = Fn.max(axis=1)
    c = qnorm["components"]
    ref = {k: np.asarray(qnorm["sorted"][k]) for k in c}
    rel = pd.DataFrame({k: (E[k] - np.median(ref[k])) / max(ref[k][-1] - np.median(ref[k]), 1e-12) for k in c},
                       index=E.index)
    rel = rel.where(Fn.eq(score, axis=0), -np.inf)          # only tied components compete
    return score, rel.idxmax(axis=1)


def aggregate(Zn, how="max"):
    """Score per bin and, for max, the component that gave it."""
    if how == "max":
        return Zn.max(axis=1), Zn.idxmax(axis=1)
    if how == "sum":
        return Zn.sum(axis=1), pd.Series("sum", index=Zn.index)
    raise ValueError(how)


def fit_variant(E_cal, components, method, cfg):
    """Normaliser for one variant. method: "quantile" (primary, DECISIONS I.1) or "mad" (as in the proposal)."""
    if method == "quantile":
        n = fit_quantile_normaliser(E_cal, components)
    elif method == "mad":
        n = fit_normaliser(E_cal, components, cfg)
    else:
        raise ValueError(method)
    n["method"] = method
    return n


def score_variant(E, norm, how="max"):
    """Score per bin and the component that gave it (for max), for either normalisation method."""
    if norm["method"] == "quantile":
        Fn = quantile_normalise(E, norm)
        return quantile_aggregate(Fn, E, norm) if how == "max" else aggregate(Fn, how)
    return aggregate(normalise(E, norm), how)


def threshold(cal_scores, percentile):
    return float(np.percentile(np.asarray(cal_scores, dtype=float), percentile))


def threshold_stability(cal_scores, percentile):
    """Threshold from the earlier and from the later half of the calibration scores (time order)."""
    s = np.asarray(cal_scores, dtype=float)
    h = len(s) // 2
    return {"all": threshold(s, percentile), "early_half": threshold(s[:h], percentile),
            "late_half": threshold(s[h:], percentile)}
