"""
Hankel-based multi-resolution DMD (mrDMD, Kutz, Fu & Brunton 2016) for ONE analysis window.

Level 1 fits the whole window, level 2 each half, level 3 each quarter, ... For every segment:
  1. subsample the segment so that about `subsampled_snapshots` points remain (step = len // that number,
     at least 1). Samples are aligned to the END of the segment, so the newest snapshot is always used.
  2. Hankel-embed the subsampled points (delay = delay_fraction of them), fit exact DMD (Gavish-Donoho rank).
  3. keep only SLOW modes: |angle(lam)| < slow_freq_threshold_rad (pi/4 = one quarter of the highest frequency
     the subsampled series can resolve). With 8 samples per cycle at that threshold this is "4x Nyquist",
     which is how we read the proposal's "subsampling factor of four" (nominal setting, D5).
  4. reconstruct the slow part at every original snapshot of the segment and subtract it; the rest goes down
     to the next level.
What is left after the deepest level is the unresolved remainder (a separate category, not a level).

current_only=True fits only the segments that contain the newest snapshot (one per level). Segments are fitted
independently, so this gives exactly the same values at the newest snapshot, much faster. Used for scoring.
"""
import numpy as np

from src.dmd import dmd
from src.hankel import hankel, n_delays


def n_levels(n_snapshots, min_segment, max_levels):
    """Largest L <= max_levels such that every deepest segment has at least min_segment snapshots."""
    L = 0
    while L < max_levels and n_snapshots // 2 ** L >= min_segment:
        L += 1
    return L


def segment_bounds(T, level):
    """[start, end) of the 2**(level-1) segments of a T-snapshot window (as equal as possible)."""
    edges = np.linspace(0, T, 2 ** (level - 1) + 1).round().astype(int)
    return list(zip(edges[:-1], edges[1:]))


def fit_segment(Xs, p):
    """Slow-mode reconstruction of one segment Xs (p, n). p = dict of mrDMD parameters. Returns (recon, info)."""
    n = Xs.shape[1]
    step = max(1, n // p["subsampled_snapshots"])
    idx = np.arange(n - 1, -1, -step)[::-1]           # aligned to the newest snapshot
    Y = Xs[:, idx]
    d = n_delays(len(idx), p["delay_fraction"])
    fit = dmd(hankel(Y, d), p.get("rank_cap"))
    lam = fit["lam"]
    slow = np.abs(np.angle(lam)) < p["slow_freq_threshold_rad"] if lam.size else np.zeros(0, bool)
    info = {"n": n, "step": step, "n_sub": len(idx), "delays": d, "rank": fit["rank"], "n_slow": int(slow.sum()),
            # slow modes that do not oscillate (real eigenvalue): a growing/decaying trend, not a rhythm
            "n_slow_real": int(np.sum(slow & (np.abs(lam.imag) < 1e-9))) if lam.size else 0,
            "slow_abs_lam_median": float(np.median(np.abs(lam[slow]))) if slow.any() else np.nan}
    recon = np.zeros_like(Xs)
    if slow.any():
        q = Xs.shape[0]
        lam_s = lam[slow]
        b = fit["b"][slow]
        omega = np.log(np.where(np.abs(lam_s) > 1e-12, lam_s, 1e-12)) / step   # per original snapshot
        t = np.arange(n)
        first, last = fit["Phi"][:q, slow], fit["Phi"][-q:, slow]
        t_first, t_last = idx[0], idx[d - 1]              # time of block 0 / last block in Hankel column 0
        late = t >= t_last
        recon[:, late] = (last @ (b[:, None] * np.exp(np.outer(omega, t[late] - t_last)))).real
        recon[:, ~late] = (first @ (b[:, None] * np.exp(np.outer(omega, t[~late] - t_first)))).real
    return recon, info


def decompose(X, p, current_only=False):
    """mrDMD of one window X (q PCs, T snapshots).

    Returns levels (L, q, T), remainder (q, T) and a list of per-segment info dicts.
    With current_only=True, values outside the newest segment of each level are NaN.
    """
    X = np.asarray(X, dtype=float)
    q, T = X.shape
    L = n_levels(T, p["min_segment_snapshots"], p["max_levels"])
    levels = np.full((L, q, T), np.nan)
    residual = X.copy()
    infos = []
    for lev in range(1, L + 1):
        bounds = segment_bounds(T, lev)
        if current_only:
            bounds = bounds[-1:]
        for a, e in bounds:
            recon, info = fit_segment(residual[:, a:e], p)
            levels[lev - 1, :, a:e] = recon
            infos.append({"level": lev, "start": int(a), **info})
        residual = residual - levels[lev - 1]
    return levels, residual, infos


def params(cfg, delay_fraction=None):
    """mrDMD parameters from the config (one flat dict)."""
    m = cfg["mrdmd"]
    return {"max_levels": m["max_levels"], "min_segment_snapshots": m["min_segment_snapshots"],
            "subsampled_snapshots": m["subsampled_snapshots"], "slow_freq_threshold_rad": m["slow_freq_threshold_rad"],
            "rank_cap": m["rank_cap"],
            "delay_fraction": cfg["hankel"]["delay_fraction"] if delay_fraction is None else delay_fraction}


def current_components(X, p):
    """Values at the newest snapshot: dict level -> (q,) vector, plus 'remainder'."""
    levels, rem, infos = decompose(X, p, current_only=True)
    out = {f"L{i + 1}": levels[i, :, -1] for i in range(levels.shape[0])}
    out["remainder"] = rem[:, -1]
    return out, infos
