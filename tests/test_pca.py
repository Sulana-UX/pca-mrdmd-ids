"""Leakage and split checks for the Monday partition and the PCA fit."""
import numpy as np
import pandas as pd
import pytest

from src import pca as pca_mod
from src.features import monday_partition, select_service_ports, near_constant
from src.loader import load_config

CFG = load_config()


def monday_bins(start="2017-07-03 12:59:30", periods=6, freq="10s"):
    idx = pd.date_range(start, periods=periods, freq=freq)
    return pd.DataFrame({"flows": range(periods)}, index=idx)


def test_partition_splits_at_boundary_without_overlap():
    part = monday_partition(monday_bins(), CFG)
    assert list(part) == ["fitting"] * 3 + ["calibration"] * 3
    assert part.index[part == "calibration"][0] == pd.Timestamp("2017-07-03 13:00:00")


def test_partition_rejects_boundary_inside_a_bin():
    cfg = {**CFG, "monday_split": {**CFG["monday_split"], "boundary": "13:00:05"}}
    with pytest.raises(ValueError):
        monday_partition(monday_bins(), cfg)


def test_service_port_rule():
    flows = pd.DataFrame({"Dst Port": [53] * 60 + [443] * 30 + [80] * 9 + [22]})
    assert select_service_ports(flows, 0.05) == [53, 443, 80]


def test_near_constant():
    X = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [5.0, 5.0, 5.0]})
    assert near_constant(X, 0.01) == ["b"]


def test_pca_depends_only_on_fitting_rows():
    """Changing calibration / test rows must not change the fitted model (leakage check)."""
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(200, 5)), columns=list("abcde"))
    fit_rows = X.iloc[:100]
    m1 = pca_mod.fit_pca(fit_rows, CFG)
    X_changed = X.copy()
    X_changed.iloc[100:] = 1e6           # wildly different "other" data
    m2 = pca_mod.fit_pca(X_changed.iloc[:100], CFG)
    np.testing.assert_allclose(pca_mod.transform(m1, X), pca_mod.transform(m2, X))


def test_pca_keeps_smallest_k_reaching_target():
    rng = np.random.default_rng(1)
    base = rng.normal(size=(500, 2))
    X = pd.DataFrame(np.hstack([base, base + 0.01 * rng.normal(size=(500, 2))]), columns=list("abcd"))
    m = pca_mod.fit_pca(X, CFG)
    assert m["k"] == 2
    assert m["cumulative_explained_variance"][1] >= CFG["pca"]["explained_variance"]


def test_transform_rejects_other_columns():
    X = pd.DataFrame(np.random.default_rng(2).normal(size=(50, 3)), columns=list("abc"))
    m = pca_mod.fit_pca(X, CFG)
    with pytest.raises(ValueError):
        pca_mod.transform(m, X[["c", "b", "a"]])
