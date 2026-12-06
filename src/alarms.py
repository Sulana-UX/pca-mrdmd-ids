"""
Alarm persistence and merging (proposal, Objective 3).

- A bin is an alarm bin when it and the (persistence - 1) bins before it are all eligible and above the threshold,
  and are consecutive in time (causal: the first bin of a run is not yet an alarm, because at that time persistence
  is not met). Detection time = end of the bin that completes persistence.
- Confirmed alarm runs separated by no more than merge_gap bins are merged into one alarm episode.
"""
import numpy as np
import pandas as pd


def confirm(above, eligible, persistence):
    """Boolean array: alarm bins after persistence. above/eligible: boolean arrays on a regular bin grid."""
    ok = np.asarray(above, bool) & np.asarray(eligible, bool)
    run = np.zeros(len(ok), dtype=int)
    for i in range(len(ok)):
        run[i] = (run[i - 1] + 1 if i > 0 else 1) if ok[i] else 0
    return run >= persistence


def alarm_episodes(alarm, index, bin_size, merge_gap):
    """Alarm episodes from alarm bins. index: bin starts (regular grid, one day).

    Returns DataFrame: start (start of first alarm bin), end (end of last alarm bin), detection_time
    (end of the first alarm bin), n_alarm_bins.
    """
    alarm = np.asarray(alarm, bool)
    pos = np.flatnonzero(alarm)
    cols = ["start", "end", "detection_time", "n_alarm_bins"]
    if pos.size == 0:
        return pd.DataFrame(columns=cols)
    size = pd.Timedelta(bin_size)
    groups = np.cumsum(np.r_[1, np.diff(pos) - 1 > merge_gap])
    rows = []
    for g in np.unique(groups):
        p = pos[groups == g]
        rows.append({"start": index[p[0]], "end": index[p[-1]] + size,
                     "detection_time": index[p[0]] + size, "n_alarm_bins": len(p)})
    return pd.DataFrame(rows, columns=cols)
