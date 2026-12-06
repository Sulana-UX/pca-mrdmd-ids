"""
Exact DMD on one data matrix (here: a Hankel matrix), with Gavish-Donoho rank truncation.

dmd(Y) fits Y[:, k+1] ~ A Y[:, k] and returns eigenvalues lam (per column step), modes Phi and amplitudes b
such that Y[:, k] ~ Phi @ (b * lam**k). Amplitudes are fitted by least squares over ALL columns (not only the
first one), because the score is taken at the newest snapshot, at the end of the segment.
"""
import numpy as np


def gd_omega(beta):
    """Gavish & Donoho (2014) approximation of omega(beta) for an unknown noise level."""
    return 0.56 * beta ** 3 - 0.95 * beta ** 2 + 1.82 * beta + 1.43


def gd_rank(s, shape, rank_cap=None):
    """Number of singular values above omega(beta) * median(s). shape = (rows, cols) of the matrix."""
    s = np.asarray(s)
    if s.size == 0 or s[0] <= 0:
        return 0
    beta = min(shape) / max(shape)
    r = int(np.sum(s > gd_omega(beta) * np.median(s)))
    return min(r, rank_cap) if rank_cap else r


def dmd(Y, rank_cap=None):
    Y = np.asarray(Y, dtype=float)
    X1, X2 = Y[:, :-1], Y[:, 1:]
    U, s, Vh = np.linalg.svd(X1, full_matrices=False)
    r = gd_rank(s, X1.shape, rank_cap)
    out = {"rank": r, "singular_values": s, "lam": np.zeros(0, complex),
           "Phi": np.zeros((Y.shape[0], 0), complex), "b": np.zeros(0, complex)}
    if r == 0:
        return out
    Ur, sr, Vr = U[:, :r], s[:r], Vh[:r].conj().T
    Atil = Ur.conj().T @ X2 @ Vr / sr
    lam, W = np.linalg.eig(Atil)
    Phi = X2 @ Vr @ np.diag(1.0 / sr) @ W
    # amplitudes: least squares over all columns, Y[:, k] = (Phi * lam**k) @ b
    m = Y.shape[1]
    A = np.vstack([Phi * lam ** k for k in range(m)])
    b = np.linalg.lstsq(A, Y.T.reshape(-1).astype(complex), rcond=None)[0]
    out.update(lam=lam, Phi=Phi, b=b)
    return out
