"""Checks for scoring (normalisation, aggregation, threshold) and alarm persistence / merging."""
import numpy as np
import pandas as pd

from src.alarms import confirm, alarm_episodes
from src.loader import load_config
from src.scoring import (aggregate, fit_normaliser, log_energy, normalise, scored_components, threshold,
                         threshold_stability)

CFG = load_config()


def test_log_energy():
    e = log_energy({"L2": np.array([3.0, 4.0]), "remainder": np.zeros(2)}, q=2)
    assert np.isclose(e["L2"], np.log1p(12.5)) and e["remainder"] == 0.0


def test_scored_components_exclude_level1_unless_ablation():
    cols = ["L1", "L2", "L3", "remainder"]
    assert scored_components(cols, False) == ["L2", "L3", "remainder"]
    assert scored_components(cols, True) == ["L1", "L2", "L3", "remainder"]


def test_normaliser_uses_only_the_data_it_is_given():
    cal = pd.DataFrame({"L2": [1.0, 2.0, 3.0, 4.0, 100.0], "remainder": [0.0, 1.0, 2.0, 3.0, 4.0]})
    norm = fit_normaliser(cal, ["L2", "remainder"], CFG)
    assert norm["median"]["L2"] == 3.0 and norm["mad"]["L2"] == 1.0
    z = normalise(pd.DataFrame({"L2": [3.0 + 1.4826], "remainder": [2.0]}), norm)
    assert np.isclose(z["L2"].iloc[0], 1.0, atol=1e-6) and np.isclose(z["remainder"].iloc[0], 0.0)


def test_max_aggregation_records_source():
    Zn = pd.DataFrame({"L2": [1.0, 5.0], "remainder": [3.0, 2.0]})
    s, src = aggregate(Zn, "max")
    assert list(s) == [3.0, 5.0] and list(src) == ["remainder", "L2"]


def test_threshold_and_stability():
    s = np.arange(100, dtype=float)
    assert np.isclose(threshold(s, 95), 94.05)
    st = threshold_stability(s, 95)
    assert st["early_half"] < st["late_half"]


def test_persistence_is_causal_and_needs_eligible_bins():
    above = [1, 1, 1, 0, 1, 0, 1, 1]
    elig = [1, 1, 1, 1, 1, 1, 0, 1]
    assert list(confirm(above, elig, 2)) == [0, 1, 1, 0, 0, 0, 0, 0]
    assert list(confirm(above, [1] * 8, 1)) == [1, 1, 1, 0, 1, 0, 1, 1]


def test_merging_gap_of_two_bins():
    idx = pd.date_range("2017-07-05 10:00", periods=12, freq="10s")
    alarm = np.array([0, 1, 1, 0, 0, 1, 0, 0, 0, 1, 1, 0], bool)   # gaps: 2 bins (merge), then 3 bins (split)
    ep = alarm_episodes(alarm, idx, "10s", merge_gap=2)
    assert len(ep) == 2
    assert ep.loc[0, "detection_time"] == idx[1] + pd.Timedelta("10s")
    assert ep.loc[0, "end"] == idx[5] + pd.Timedelta("10s") and ep.loc[0, "n_alarm_bins"] == 3


def test_quantile_normaliser_same_scale_and_tie_break():
    import numpy as np
    import pandas as pd
    from src.scoring import fit_quantile_normaliser, quantile_normalise, quantile_aggregate
    rng = np.random.default_rng(0)
    cal = pd.DataFrame({"L5": rng.normal(0, 1e-6, 999), "remainder": rng.normal(1, 0.4, 999)})
    qn = fit_quantile_normaliser(cal, ["L5", "remainder"])
    F = quantile_normalise(cal, qn)
    assert F.min().min() > 0 and F.max().max() < 1                   # 0-1 scale for every component
    assert abs(F["L5"].median() - F["remainder"].median()) < 0.01     # same scale despite very different spread
    # both components above their calibration max -> tie; remainder is further past its range
    new = pd.DataFrame({"L5": [cal.L5.max() * 1.01], "remainder": [cal.remainder.max() + 5]})
    s, src = quantile_aggregate(quantile_normalise(new, qn), new, qn)
    assert s.iloc[0] == 999 / 1000 and src.iloc[0] == "remainder"
