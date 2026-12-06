"""
Scaler + PCA, fitted on Monday FITTING bins only (leakage rule), then applied unchanged to every other bin.

fit_pca   -> a small dict "model" with the scaler, the PCA and the feature names it expects
transform -> PC scores (bins x k) for any feature matrix with the same columns
"""
import pickle

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler


def fit_pca(X_fit, cfg):
    """Fit on the fitting-partition feature matrix. Keeps the smallest k reaching the explained-variance target."""
    target = cfg["pca"]["explained_variance"]
    scaler = StandardScaler(with_std=cfg["pca"]["standardise_before_pca"]).fit(X_fit.values)
    full = PCA(svd_solver="full").fit(scaler.transform(X_fit.values))
    cumulative = np.cumsum(full.explained_variance_ratio_)
    # small tolerance so that floating-point noise cannot push k up by one
    k = int(np.searchsorted(cumulative, target - 1e-12) + 1)
    pca = PCA(n_components=k, svd_solver="full").fit(scaler.transform(X_fit.values))
    return {
        "features": list(X_fit.columns),
        "scaler": scaler,
        "pca": pca,
        "k": k,
        "explained_variance_target": target,
        "cumulative_explained_variance": cumulative,   # for all components, for the plot / report
        "n_fit_bins": len(X_fit),
    }


def transform(model, X):
    """PC scores as a DataFrame (index kept, columns PC1..PCk)."""
    if list(X.columns) != model["features"]:
        raise ValueError("Feature columns differ from the ones the PCA was fitted on")
    Z = model["pca"].transform(model["scaler"].transform(X.values))
    return pd.DataFrame(Z, index=X.index, columns=[f"PC{i + 1}" for i in range(model["k"])])


def loadings(model):
    """Features x PCs table: how much each (standardised) feature contributes to each PC."""
    return pd.DataFrame(model["pca"].components_.T, index=model["features"],
                        columns=[f"PC{i + 1}" for i in range(model["k"])])


def save(model, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(model, f)


def load(path):
    with open(path, "rb") as f:
        return pickle.load(f)
