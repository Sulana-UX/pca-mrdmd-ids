"""
Contained analysis windows: a window of W bins ending at bin i is eligible only if all W bins are in the same
day and the same partition, with no missing bins in between. Windows never borrow bins from another partition/day.
"""
import numpy as np
import pandas as pd


def window_bins(cfg, bin_size=None):
    size = pd.Timedelta(bin_size or cfg["binning"]["bin_size"])
    return int(pd.Timedelta(minutes=cfg["window"]["length_minutes"]) / size)


def eligible_ends(index, partition, W):
    """Integer positions i whose window [i-W+1, i] lies in one day and one partition on a regular grid.

    index: DatetimeIndex of bin starts (sorted); partition: array-like of partition names, same length.
    """
    index = pd.DatetimeIndex(index)
    part = np.asarray(partition)
    step = index[1] - index[0]
    run_start = np.zeros(len(index), dtype=int)      # first position of the current contiguous run
    for i in range(1, len(index)):
        same = (part[i] == part[i - 1]) and (index[i] - index[i - 1] == step) \
            and (index[i].normalize() == index[i - 1].normalize())
        run_start[i] = run_start[i - 1] if same else i
    pos = np.arange(len(index))
    return pos[pos - run_start + 1 >= W]
