"""
Baselines on the pre-test days, compared with the mrDMD detector. Run after compute_components.py, calibrate.py:
    python scripts/baselines.py

- PCA-SPE and single-level DMD: unsupervised; normaliser/threshold from Monday calibration only (like mrDMD).
- RF (aggregated features; PCA features): trained on Tuesday, grid point and threshold chosen on Wednesday
  (validation). Their Wednesday numbers are therefore validation numbers (optimistic), not a fair test; the fair
  comparison is the held-out Thursday/Friday run after the M5 freeze. Tuesday is RF training data: not reported.
- Every method uses the same eligible bins, the same persistence/merging and the same evaluation code.
Thursday and Friday are never read here.

Writes (git-ignored, regenerated):
    results/models/baselines_{size}.pkl     fitted baselines + thresholds (to be frozen at M5)
    results/components/{day}_{size}_single_level.csv
    results/eval/baselines_summary.csv, baselines_episodes.csv, baselines.md
"""
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config  # noqa: E402
from src.features import feature_matrix  # noqa: E402
from src import pca as pca_mod  # noqa: E402
from src.mrdmd import params  # noqa: E402
from src.scoring import fit_variant, score_variant, threshold_stability, window_energies  # noqa: E402
from src.windows import window_bins  # noqa: E402
from src.baselines import best_f1_threshold, fit_rf_select, spe_scores  # noqa: E402
from src.evaluate import bin_states, evaluate_day  # noqa: E402

DAYS = ["Monday", "Tuesday", "Wednesday"]


def md(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def f(x, d=3):
    return "n/a" if pd.isna(x) else f"{x:.{d}f}"


def main():
    cfg = load_config()
    assert not set(DAYS) & set(cfg["evaluation"]["test_days"]), "held-out days must not be read before the M5 freeze"
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    pct = cfg["scoring"]["threshold_percentile"]
    seed = cfg.get("random_seed", 42)
    model = pca_mod.load(res / "models" / f"pca_{size}.pkl")
    calib = json.loads((res / "models" / f"calibration_{size}.json").read_text(encoding="utf-8"))
    episodes = pd.read_csv(res / "episodes_combined.csv", parse_dates=["start", "end", "first_bin", "last_bin"])
    W = window_bins(cfg)

    bins, comp, X, Z = {}, {}, {}, {}
    for d in DAYS:
        bins[d] = pd.read_csv(ROOT / cfg["data"]["bins_dir"] / f"{d}_{size}.csv", index_col="bin_start", parse_dates=True)
        comp[d] = pd.read_csv(res / "components" / f"{d}_{size}.csv", index_col="bin_start", parse_dates=True)
        X[d] = feature_matrix(bins[d], cfg)[model["features"]]
        Z[d] = pca_mod.transform(model, X[d])
    mon = comp["Monday"]
    cal_idx = mon.index[(mon.partition == "calibration") & mon.eligible]

    scores, thresholds, store = {d: {} for d in DAYS}, {}, {}

    # ---- PCA-SPE ----
    for d in DAYS:
        scores[d]["PCA-SPE"] = spe_scores(model, X[d])[comp[d].eligible]
    thresholds["PCA-SPE"] = threshold_stability(scores["Monday"]["PCA-SPE"].loc[cal_idx], pct)

    # ---- single-level DMD (mrDMD code, one level) ----
    p1 = dict(params(cfg), max_levels=1)
    for d in DAYS:
        path = res / "components" / f"{d}_{size}_single_level.csv"
        ends = np.flatnonzero(comp[d].eligible.values)
        t0 = time.perf_counter()
        E1 = window_energies(Z[d], ends, W, p1)
        E1.to_csv(path)
        print(f"single-level DMD {d}: {len(ends)} windows, {time.perf_counter() - t0:.1f} s")
        comp[d + "_1"] = E1
    norm1 = fit_variant(comp["Monday_1"].loc[cal_idx], ["remainder"], "quantile", cfg)
    for d in DAYS:
        scores[d]["single-level DMD"], _ = score_variant(comp[d + "_1"], norm1, "max")
    thresholds["single-level DMD"] = threshold_stability(scores["Monday"]["single-level DMD"].loc[cal_idx], pct)
    store["single_level_normaliser"] = norm1

    # ---- mrDMD (from calibrate.py) for the same table ----
    for name, label in (("primary", "mrDMD (quantile, primary)"), ("mad_proposal", "mrDMD (MAD, as proposed)")):
        e = calib[name]
        for d in DAYS:
            scores[d][label], _ = score_variant(comp[d][comp[d].eligible], e["normaliser"], "max")
        thresholds[label] = e["max"][f"p{pct}"]

    # ---- Random Forests ----
    tr, va = cfg["evaluation"]["supervised_train_days"][0], cfg["evaluation"]["supervised_validation_days"][0]
    trm = bins[tr]["is_empty"].values == 0                      # every non-empty training bin
    st_va = bin_states(comp[va], episodes[episodes.day == va], size, cfg["evaluation"]["post_attack_tail_minutes"])
    vam = st_va.isin(["active", "benign"]).values               # same bins as the bin-level metrics
    y_tr, y_va = bins[tr]["label"].values[trm], comp[va]["label"].values[vam]
    rf_rows = []
    for feat_name, F in (("aggregated features", X), ("PCA features", Z)):
        for cw, tag in ((cfg["baselines"]["random_forest"]["class_weight"], ""), (None, ", unweighted (secondary)")):
            label = f"RF on {feat_name}{tag}"
            rf, chosen, grid = fit_rf_select(F[tr].values[trm], y_tr, F[va].values[vam], y_va, cw, seed)
            p_va = rf.predict_proba(F[va].values[vam])[:, 1]
            t, f1 = best_f1_threshold(y_va, p_va)
            thresholds[label] = {"all": t}
            for d in (va,):
                el = comp[d].eligible
                scores[d][label] = pd.Series(rf.predict_proba(F[d].values[el.values])[:, 1], index=comp[d].index[el])
            store[label] = {"model": rf, "params": chosen, "threshold": t, "val_f1_raw": f1}
            rf_rows.append({"model": label, **{k: str(v) for k, v in chosen.items()},
                            "val PR-AUC": f(grid.val_pr_auc.max()), "threshold": f(t, 4), "val raw F1": f(f1)})
            print(f"{label}: {chosen}, threshold {t:.4f}")

    (res / "models").mkdir(parents=True, exist_ok=True)
    with open(res / "models" / f"baselines_{size}.pkl", "wb") as fh:
        pickle.dump({"thresholds": thresholds, **store}, fh)

    # ---- evaluate every method with the same code ----
    rows, eps = [], []
    for d in ("Tuesday", "Wednesday"):
        D = comp[d]
        for label, s in scores[d].items():
            summ, Ep, _ = evaluate_day(D, episodes[episodes.day == d], s, thresholds[label]["all"], cfg, d)
            b, bn, ep = summ["bin_level"], summ["benign"], summ["episodes"]
            rows.append({"day": d, "method": label + (" †" if label.startswith("RF") else ""),
                         "precision": f(b["precision"]), "recall": f(b["recall"]), "F1": f(b["f1"]),
                         "PR-AUC": f(b["pr_auc"]), "ROC-AUC": f(b["roc_auc"]),
                         "false-alarm ep. / benign h": f(bn["false_alarm_episodes_per_hour"], 2),
                         "alarm-bin FPR": f(bn["alarm_bin_fpr"]),
                         "episodes": f"{ep['detected']}/{ep['primary_evaluable']}",
                         "median delay (s)": f(ep["median_delay_s"], 0)})
            Ep["method"] = label
            eps.append(Ep)
    S = pd.DataFrame(rows)
    out = res / "eval"
    out.mkdir(parents=True, exist_ok=True)
    S.to_csv(out / "baselines_summary.csv", index=False)
    pd.concat(eps, ignore_index=True).to_csv(out / "baselines_episodes.csv", index=False)
    thr_tab = pd.DataFrame([{"method": k, "threshold": f(v["all"], 4),
                             "early / late half": (f"{f(v['early_half'], 4)} / {f(v['late_half'], 4)}" if "early_half" in v else "chosen on validation")}
                            for k, v in thresholds.items()])
    lines = ["# Baselines vs mrDMD on the pre-test days (generated by scripts/baselines.py)\n",
             "Same eligible bins, persistence 2, merge gap 2 and evaluation code for every method. Thursday/Friday not read.\n",
             "† RF: hyperparameters and threshold chosen on Wednesday, so its Wednesday row is a **validation** result "
             "(optimistic). Tuesday is RF training data and is not reported for RF.\n",
             "## Summary\n", md(S), "", "## Thresholds\n", md(thr_tab), "", "## RF model selection (on Wednesday)\n",
             md(pd.DataFrame(rf_rows)), ""]
    (out / "baselines.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
