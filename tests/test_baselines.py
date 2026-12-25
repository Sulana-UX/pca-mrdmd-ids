"""Known-answer checks for src/baselines.py."""
import numpy as np
import pandas as pd

from src.baselines import best_f1_threshold, spe_scores


def test_spe_zero_inside_subspace_positive_outside():
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(0)
    t = rng.normal(size=(500, 1))
    X = pd.DataFrame(np.hstack([t, 2 * t, -t]) + rng.normal(scale=1e-6, size=(500, 3)), columns=list("abc"))
    sc = StandardScaler().fit(X.values)
    model = {"features": list("abc"), "scaler": sc, "pca": PCA(n_components=1).fit(sc.transform(X.values))}
    inside = X.iloc[:5]
    outside = pd.DataFrame([[1.0, -2.0, 1.0]], columns=list("abc"))      # breaks the a = b/2 = -c pattern
    assert spe_scores(model, inside).max() < 1e-6
    assert spe_scores(model, outside).iloc[0] > 1.0


def test_best_f1_threshold_separates_clean_case():
    y = np.array([0, 0, 0, 1, 1])
    p = np.array([0.1, 0.2, 0.3, 0.8, 0.9])
    t, f1 = best_f1_threshold(y, p)
    assert 0.3 <= t < 0.8 and f1 == 1.0
