"""Hand-made cases for src/evaluate.py where the right answer is known in advance."""
import copy

import numpy as np
import pandas as pd
import pytest

from src.evaluate import bin_states, evaluate_day, per_family, wilson
from src.loader import load_config

CFG = load_config()


def test_wilson_known_values():
    lo, hi = wilson(2, 3)
    assert lo == pytest.approx(0.2077, abs=1e-3) and hi == pytest.approx(0.9385, abs=1e-3)
    assert wilson(0, 0)[0] != wilson(0, 0)[0]          # NaN when there is nothing to count


def make_day(n=60, eligible_from=6):
    idx = pd.date_range("2017-07-05 10:00:00", periods=n, freq="10s")
    D = pd.DataFrame({"is_empty": 0, "label": 0, "eligible": np.arange(n) >= eligible_from}, index=idx)
    return D


def episode(D, a, b, primary=True, fam="DoS Hulk"):
    D.iloc[a:b + 1, D.columns.get_loc("label")] = 1
    return {"start": D.index[a] + pd.Timedelta("3s"), "end": D.index[b] + pd.Timedelta("5s"), "flows": 50,
            "families": fam, "first_bin": D.index[a], "last_bin": D.index[b], "primary": primary}


def small_cfg(tail_min=1):
    c = copy.deepcopy(CFG)
    c["evaluation"]["post_attack_tail_minutes"] = tail_min      # 6 bins of 10 s
    c["alarms"]["persistence_bins"] = 2
    c["alarms"]["merge_gap_bins"] = 2
    return c


def test_states_priority_and_tail_length():
    D = make_day()
    E = pd.DataFrame([episode(D, 20, 24)])
    st = bin_states(D, E, "10s", tail_minutes=1, exclusions=[(D.index[40], D.index[45])])
    assert (st.iloc[:6] == "ineligible").all()
    assert (st.iloc[20:25] == "active").all()
    assert (st.iloc[25:31] == "tail").all() and st.iloc[31] == "benign"       # tail = 60 s = 6 bins
    assert (st.iloc[40:45] == "excluded").all() and st.iloc[45] == "benign"


def test_detection_delay_false_alarms_and_recall():
    D = make_day()
    E = pd.DataFrame([episode(D, 20, 24), episode(D, 50, 52, fam="DoS slowloris"), episode(D, 2, 3)])
    s = pd.Series(0.0, index=D.index)
    s.iloc[21:24] = 1.0          # bins 21, 22, 23 above -> alarm at 22, 23 (persistence 2)
    s.iloc[35:38] = 1.0          # benign run -> alarm bins 36, 37 = one false-alarm episode
    summ, Ep, eps = evaluate_day(D, E, s[D.eligible], 0.5, small_cfg(), "Wednesday")
    ep = summ["episodes"]
    # episode at bins 2-3 is before the first eligible bin -> not evaluable from onset
    assert ep["primary_evaluable"] == 2 and ep["detected"] == 1 and ep["recall"] == 0.5
    first = Ep.iloc[0]
    # onset = bin 20 + 3 s; detection = end of bin 22 = bin 23 start -> delay 30 - 3 = 27 s
    assert first.delay_s == pytest.approx(27.0)
    assert summ["benign"]["false_alarm_episodes"] == 1
    assert summ["bin_level"]["tp"] == 2 and summ["bin_level"]["fp"] == 2
    fam = per_family(Ep).set_index("family")
    assert fam.loc["DoS Hulk", "recall"] == 1.0 and fam.loc["DoS slowloris", "recall"] == 0.0


def test_tail_and_excluded_alarms_reported_separately():
    D = make_day()
    E = pd.DataFrame([episode(D, 20, 24)])
    s = pd.Series(0.0, index=D.index)
    s.iloc[26:29] = 1.0          # in the tail
    c = small_cfg()
    c["evaluation"]["benign_exclusions"] = [{"day": "Thursday", "start": "10:06:40", "end": "10:07:30"}]
    s.iloc[40:43] = 1.0          # 10:06:40-10:07:00, inside the exclusion
    summ, _, _ = evaluate_day(D, E, s[D.eligible], 0.5, c, "Thursday")
    assert summ["benign"]["false_alarm_episodes"] == 0
    assert summ["separate"]["tail_alarm_episodes"] == 1 and summ["separate"]["excluded_alarm_episodes"] == 1
    # secondary: evaluated exactly as labelled -> the excluded alarm becomes a false alarm
    summ2, _, _ = evaluate_day(D, E, s[D.eligible], 0.5, c, "Thursday", use_exclusions=False)
    assert summ2["benign"]["false_alarm_episodes"] == 1
