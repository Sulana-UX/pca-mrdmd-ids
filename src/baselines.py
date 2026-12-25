"""
Baselines (proposal, Objective 4; docs/03_methodology.tex "Baseline methods").

PCA-subspace SPE   squared prediction error of a bin outside the Monday-fitted PCA subspace (same scaler + PCA as the
                   main pipeline). Unsupervised: threshold = p95 of Monday calibration bins, like mrDMD.
Single-level DMD   the same Hankel-DMD code with ONE level (max_levels = 1): level 1 = slow background over the whole
                   60-min window, scored component = everything else at the current bin. Only the multi-resolution
                   part differs from mrDMD, so the comparison isolates its contribution (core ablation). Built in
                   scripts/baselines.py with src.scoring.window_energies.
Random Forest      on the aggregated per-bin features, and on the PCA features. Trained on Tuesday (DECISIONS E1),
                   class_weight="balanced" (weights from training data only; unweighted = secondary). Hyperparameters
                   and the probability threshold are chosen on Wednesday (validation) and then fixed.
"""
import itertools

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score


def spe_scores(model, X):
    """SPE per bin: squared distance between the standardised bin and its projection on the kept PCs."""
    Xs = model["scaler"].transform(X[model["features"]].values)
    P = model["pca"].components_                       # k x features
    resid = Xs - (Xs - model["pca"].mean_) @ P.T @ P - model["pca"].mean_
    return pd.Series((resid ** 2).sum(axis=1), index=X.index, name="spe")


RF_GRID = {"max_depth": [None, 10, 5], "min_samples_leaf": [1, 5, 20]}


def fit_rf_select(X_tr, y_tr, X_va, y_va, class_weight, seed, n_estimators=300):
    """Train one RF per grid point on the training data; keep the one with the best validation PR-AUC.

    Returns (fitted model, chosen params, table of every grid point)."""
    rows, best = [], None
    for depth, leaf in itertools.product(RF_GRID["max_depth"], RF_GRID["min_samples_leaf"]):
        rf = RandomForestClassifier(n_estimators=n_estimators, max_depth=depth, min_samples_leaf=leaf,
                                    class_weight=class_weight, random_state=seed, n_jobs=-1).fit(X_tr, y_tr)
        ap = float(average_precision_score(y_va, rf.predict_proba(X_va)[:, 1]))
        rows.append({"max_depth": depth, "min_samples_leaf": leaf, "val_pr_auc": ap})
        if best is None or ap > best[0]:
            best = (ap, rf, {"max_depth": depth, "min_samples_leaf": leaf})
    return best[1], best[2], pd.DataFrame(rows)


def best_f1_threshold(y, p):
    """Probability threshold with the highest bin-level F1 on validation (raw bins, before persistence)."""
    best_t, best_f = 0.5, -1.0
    for t in np.unique(np.round(p, 4)):
        pred = p > t
        tp = int((pred & (y == 1)).sum())
        fp = int((pred & (y == 0)).sum())
        fn = int((~pred & (y == 1)).sum())
        f = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        if f > best_f:
            best_t, best_f = float(t), f
    return best_t, best_f
