"""
Hankel (time-delay) embedding inside one segment.

X is (p, n): p signals (retained PCs), n snapshots in time order. With d delays the Hankel matrix is
(p*d, n-d+1); column k stacks X[:, k], X[:, k+1], ..., X[:, k+d-1]. Block j (rows j*p .. j*p+p-1) of
column k is X[:, k+j]. The LAST block of the LAST column is the newest snapshot (current observation).
Embedding never uses snapshots outside the X it is given (segment-local, contained-window rule).
"""
import numpy as np


def n_delays(n_snapshots, delay_fraction):
    """Number of delays: about delay_fraction of the snapshots, at least 2, and at most half of them."""
    d = int(round(delay_fraction * n_snapshots))
    return max(2, min(d, n_snapshots // 2))


def hankel(X, d):
    X = np.asarray(X, dtype=float)
    p, n = X.shape
    if not 1 <= d <= n:
        raise ValueError(f"delays d={d} must be between 1 and the number of snapshots {n}")
    m = n - d + 1
    return np.vstack([X[:, j:j + m] for j in range(d)])
