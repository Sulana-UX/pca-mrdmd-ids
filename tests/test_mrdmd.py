"""Synthetic-signal checks for Hankel, DMD, mrDMD and contained windows (proposal: validate on known signals first)."""
import numpy as np
import pandas as pd

from src.dmd import dmd, gd_rank
from src.hankel import hankel, n_delays
from src.loader import load_config
from src.mrdmd import decompose, current_components, n_levels, params, segment_bounds
from src.windows import eligible_ends

CFG = load_config()
P = params(CFG)
RNG = np.random.default_rng(42)


def test_hankel_blocks_and_newest_snapshot():
    X = np.arange(12, dtype=float).reshape(2, 6)       # 2 signals, 6 snapshots
    H = hankel(X, 3)
    assert H.shape == (6, 4)
    assert np.array_equal(H[2:4, 1], X[:, 2])          # block 1 of column 1 = snapshot 2
    assert np.array_equal(H[-2:, -1], X[:, -1])        # last block of last column = newest snapshot
    assert n_delays(360, 0.2) == 72 and n_delays(17, 0.2) == 3


def test_gavish_donoho_finds_low_rank():
    A = RNG.normal(size=(100, 3)) @ RNG.normal(size=(3, 80)) + 0.01 * RNG.normal(size=(100, 80))
    s = np.linalg.svd(A, compute_uv=False)
    assert gd_rank(s, A.shape) == 3
    assert gd_rank(s, A.shape, rank_cap=2) == 2


def test_dmd_recovers_frequencies():
    t = np.arange(120)
    X = np.vstack([np.cos(0.1 * t) + 0.5 * np.cos(0.6 * t), np.sin(0.1 * t) - 0.3 * np.sin(0.6 * t)])
    X += 1e-6 * RNG.normal(size=X.shape)
    fit = dmd(hankel(X, 10))
    freqs = np.sort(np.abs(np.angle(fit["lam"])))
    assert fit["rank"] == 4
    assert np.allclose(freqs, [0.1, 0.1, 0.6, 0.6], atol=1e-3)
    recon = (fit["Phi"] @ (fit["b"][:, None] * fit["lam"][:, None] ** np.arange(111))).real
    assert np.allclose(recon, hankel(X, 10), atol=1e-4)


def test_level_count_rule():
    assert n_levels(360, 17, 5) == 5      # deepest segments 22-23 snapshots
    assert n_levels(180, 17, 5) == 4
    assert n_levels(60, 17, 5) == 2
    assert [b - a for a, b in segment_bounds(360, 5)][-1] > 16


def synthetic(T=360, burst_from=320):
    """3 signals: slow trend (1 cycle per window) + offset, a fast burst near the end, small noise."""
    t = np.arange(T)
    load = np.array([1.0, -0.5, 0.8])
    slow = np.outer(load, 2 * np.sin(2 * np.pi * t / T)) + np.array([[1.0], [0.5], [-0.5]])
    burst = np.zeros((3, T))
    burst[:, burst_from:] = np.outer([0.5, 1.0, -0.7], 3 * np.sin(2 * np.pi * t[burst_from:] / 8))
    noise = 0.05 * RNG.normal(size=(3, T))
    return slow, burst, slow + burst + noise


def test_slow_part_lands_in_level1_and_burst_does_not():
    slow, burst, X = synthetic()
    levels, rem, _ = decompose(X, P)
    lvl1 = levels[0]
    # Note (M2 feasibility): with a 60-snapshot burst the Gavish-Donoho cut can drop the slow pair from level 1
    # for some noise draws (few singular values, median raised by the burst). Recorded in the feasibility note.
    before = slice(20, 310)
    rel = np.linalg.norm(lvl1[:, before] - slow[:, before]) / np.linalg.norm(slow[:, before])
    assert rel < 0.25, rel
    # the burst is not absorbed by the level-1 background
    burst_in_l1 = np.linalg.norm((lvl1 - slow)[:, 320:]) / np.linalg.norm(burst[:, 320:])
    assert burst_in_l1 < 0.5, burst_in_l1
    # levels and remainder add up to the input
    assert np.allclose(levels.sum(axis=0) + rem, X)


def test_burst_raises_non_background_energy_at_current_time():
    _, _, X = synthetic()
    _, _, Xquiet = synthetic(burst_from=360)           # same signal without a burst
    def energy(x):
        comp, _ = current_components(x, P)
        return sum(float(np.sum(v ** 2)) for k, v in comp.items() if k != "L1") / x.shape[0]
    assert energy(X) > 10 * energy(Xquiet)


def test_current_only_matches_full_decomposition():
    _, _, X = synthetic()
    full_levels, full_rem, _ = decompose(X, P)
    comp, _ = current_components(X, P)
    for i in range(full_levels.shape[0]):
        assert np.allclose(comp[f"L{i + 1}"], full_levels[i, :, -1])
    assert np.allclose(comp["remainder"], full_rem[:, -1])


def test_windows_never_cross_partition_or_day():
    idx = pd.date_range("2017-07-03 12:00", periods=12, freq="10s").append(
        pd.date_range("2017-07-04 12:00", periods=6, freq="10s"))
    part = ["fitting"] * 6 + ["calibration"] * 6 + ["test"] * 6
    ends = eligible_ends(idx, part, W=4)
    assert list(ends) == [3, 4, 5, 9, 10, 11, 15, 16, 17]
    for i in ends:
        assert len(set(part[i - 3:i + 1])) == 1
        assert idx[i - 3].normalize() == idx[i].normalize()


def test_eigenvalues_match_pydmd():
    """Cross-check of our exact DMD against PyDMD on the same Hankel matrix and rank."""
    from pydmd import DMD
    t = np.arange(120)
    X = np.vstack([np.cos(0.1 * t) + 0.5 * np.cos(0.6 * t), np.sin(0.1 * t) - 0.3 * np.sin(0.6 * t)])
    X += 1e-6 * RNG.normal(size=X.shape)
    H = hankel(X, 10)
    ours = dmd(H)
    ref = DMD(svd_rank=ours["rank"], exact=True)
    ref.fit(H)
    key = lambda z: (round(z.real, 6), round(z.imag, 6))
    assert np.allclose(sorted(ours["lam"], key=key), sorted(ref.eigs, key=key), atol=1e-8)
