"""
From bins to the numbers that go into PCA, and the Monday fitting/calibration split.

- monday_partition: which Monday bins are "fitting" and which are "calibration" (D2)
- select_service_ports: the rule that picks the service ports, from Monday fitting flows only
- feature_matrix: the per-bin feature columns, log(1 + x) transformed
- near_constant: features whose spread on the fitting bins is below the tolerance
"""
import numpy as np
import pandas as pd

from src.binning import feature_names


def _boundary(bins_index, cfg):
    day = bins_index[0].normalize()
    return day + pd.Timedelta(cfg["monday_split"]["boundary"])


def monday_partition(bins, cfg):
    """Series 'fitting' / 'calibration' for every Monday bin (by bin start time).

    The boundary must fall on a bin edge, so that no bin is shared by both partitions.
    """
    boundary = _boundary(bins.index, cfg)
    step = bins.index[1] - bins.index[0]
    if (boundary - boundary.floor(step)) != pd.Timedelta(0):
        raise ValueError(f"Monday boundary {boundary} is not on a {step} bin edge")
    return pd.Series(np.where(bins.index < boundary, "fitting", "calibration"), index=bins.index, name="partition")


def select_service_ports(fitting_flows, min_share):
    """Destination ports carrying at least min_share of the given flows, most used first."""
    share = fitting_flows["Dst Port"].value_counts(normalize=True)
    return [int(p) for p in share.index[share >= min_share]]


def feature_matrix(bins, cfg):
    """DataFrame of the feature columns (in config order), log1p-transformed if configured."""
    X = bins[feature_names(cfg)].astype(float)
    return np.log1p(X) if cfg["features"]["log1p_transform"] else X


def near_constant(X_fit, tolerance):
    """Names of columns whose standard deviation on the fitting bins is below tolerance."""
    sd = X_fit.std()
    return list(sd.index[sd < tolerance])
