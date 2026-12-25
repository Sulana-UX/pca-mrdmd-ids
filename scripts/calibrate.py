"""
M4: calibrate the detector on Monday benign data (normalisation + threshold), check threshold stability,
and show score time series. Run after compute_components.py:
    python scripts/calibrate.py

Variants (DECISIONS I.1, 2026-12-25):
    primary                  quantile normalisation, levels 2-5 + remainder         (deviation from the proposal)
    primary_level1_included  same, with level 1                                    (core ablation)
    mad_proposal             median/MAD normalisation as in the proposal           (secondary)
    mad_level1_included      same, with level 1

Leakage rules: normalisers and thresholds come ONLY from eligible Monday CALIBRATION bins. Monday fitting bins
are scored only as a benign check (C6). Wednesday is plotted for the user; no metric is computed on it here and
nothing is tuned on it.

Writes (git-ignored, regenerated):
    results/models/calibration_{size}.json   normaliser + thresholds for every variant
    results/m4_calibration.md                numbers (thresholds, stability, dominant components, benign alarms)
    results/figures/m4_scores.png            primary score per bin, Monday and Wednesday, threshold, episodes, alarms
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config  # noqa: E402
from src.scoring import fit_variant, score_variant, scored_components, threshold_stability  # noqa: E402
from src.alarms import confirm, alarm_episodes  # noqa: E402

SHADE = "#fbd9c6"
SCORE = "#257de0"
THR = "#d6336c"
ALARM = "#333333"


def variants(sc):
    p, s = sc["normalisation"], sc["normalisation_secondary"]
    return {"primary": (p, False), "primary_level1_included": (p, True),
            f"{s}_proposal": (s, False), f"{s}_level1_included": (s, True)}


def md(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def rarity(s):
    """Display transform for quantile scores: -log10(1 - score); 1 = 1 in 10, 2 = 1 in 100, 3 = 1 in 1000."""
    return -np.log10(1 - s)


def benign_check(mon, parts, entry, thr, size, al):
    rows, dom = [], None
    for part, D in parts:
        s, src = score_variant(D, entry["normaliser"], "max")
        above = s > thr
        alarm = confirm(above.reindex(mon.index, fill_value=False).values,
                        mon.index.isin(D.index), al["persistence_bins"])
        eps = alarm_episodes(alarm, mon.index, size, al["merge_gap_bins"])
        hours = len(D) * pd.Timedelta(size) / pd.Timedelta("1h")
        rows.append({"Monday partition": part, "eligible bins": len(D), "raw exceedance": f"{above.mean():.3f}",
                     "alarm bins (after persistence)": f"{alarm.sum() / len(D):.3f}",
                     "alarm episodes": len(eps), "alarm episodes per hour": f"{len(eps) / hours:.2f}"})
        if part == "calibration":
            a, b = src.value_counts(normalize=True), src[above].value_counts(normalize=True)
            dom = pd.DataFrame({"component": entry["components"],
                                "share of calibration bins where it gives the max": [f"{a.get(c, 0):.3f}" for c in entry["components"]],
                                "share among calibration bins above threshold": [f"{b.get(c, 0):.3f}" for c in entry["components"]]})
    return pd.DataFrame(rows), dom


def main():
    cfg = load_config()
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    sc, al = cfg["scoring"], cfg["alarms"]
    pcs = (sc["threshold_percentile"], sc["threshold_percentile_secondary"])
    comp = {d: pd.read_csv(res / "components" / f"{d}_{size}.csv", index_col="bin_start", parse_dates=True)
            for d in ["Monday", "Wednesday"]}
    mon = comp["Monday"]
    cal = mon[(mon.partition == "calibration") & mon.eligible]
    fit = mon[(mon.partition == "fitting") & mon.eligible]
    columns = [c for c in mon.columns if c.startswith("L") or c == "remainder"]

    model = {}
    for name, (method, inc) in variants(sc).items():
        comps = scored_components(columns, inc)
        norm = fit_variant(cal, comps, method, cfg)
        entry = {"method": method, "include_level1": inc, "components": comps, "normaliser": norm}
        for how in ("max", "sum"):
            s_cal, _ = score_variant(cal, norm, how)
            entry[how] = {f"p{pc}": threshold_stability(s_cal, pc) for pc in pcs}
        model[name] = entry
    (res / "models").mkdir(parents=True, exist_ok=True)
    (res / "models" / f"calibration_{size}.json").write_text(json.dumps(model, indent=2), encoding="utf-8")

    lines = ["# M4 calibration on Monday (generated by scripts/calibrate.py)\n",
             f"Eligible Monday calibration bins: **{len(cal)}** ({cal.index[0]:%H:%M:%S}–{cal.index[-1]:%H:%M:%S}); "
             f"eligible Monday fitting bins (benign check only): {len(fit)}.\n",
             f"Primary normalisation: **{sc['normalisation']}** (DECISIONS I.1); secondary: {sc['normalisation_secondary']} "
             "(as in the proposal).\n"]
    mad = model[f"{sc['normalisation_secondary']}_proposal"]["normaliser"]
    if "median" in mad:
        nt = pd.DataFrame({"component": list(mad["median"]), "median": [f"{v:.3g}" for v in mad["median"].values()],
                           "MAD": [f"{v:.3g}" for v in mad["mad"].values()]})
        lines += ["## Median / MAD of log(1+energy) on calibration bins (why MAD is degenerate, DECISIONS H2)\n", md(nt), ""]

    thr_rows = []
    for name, entry in model.items():
        for how in ("max", "sum"):
            for key, st in entry[how].items():
                thr_rows.append({"variant": name, "aggregation": how, "percentile": key,
                                 "threshold (all)": f"{st['all']:.4g}", "early half": f"{st['early_half']:.4g}",
                                 "late half": f"{st['late_half']:.4g}",
                                 "late / early": f"{st['late_half'] / st['early_half']:.2f}" if st['early_half'] else "n/a"})
    lines += ["## Thresholds and stability (earlier vs later half of the calibration scores)\n", md(pd.DataFrame(thr_rows)), ""]

    for name in ("primary", f"{sc['normalisation_secondary']}_proposal"):
        entry = model[name]
        thr = entry["max"][f"p{sc['threshold_percentile']}"]["all"]
        table, dom = benign_check(mon, (("calibration", cal), ("fitting", fit)), entry, thr, size, al)
        lines += [f"## Benign Monday check: {name} ({entry['method']}, max, threshold p{sc['threshold_percentile']} = "
                  f"{thr:.4g}, persistence {al['persistence_bins']}, merge gap {al['merge_gap_bins']})\n", md(table), "",
                  "Which component gives the max score (calibration bins):\n", md(dom), ""]
    lines += ["Fitting bins were not used for any normaliser or threshold; their rate shows whether the busier "
              "morning (C6) shifts the scores.\n",
              "Note: with quantile normalisation each component is roughly uniform on the calibration data, so near-equal "
              "shares on Monday are expected by construction and are not evidence of detection quality (DECISIONS I.1).\n"]
    (res / "m4_calibration.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

    # ---- figure: primary score ----
    prim = model["primary"]
    thr = prim["max"][f"p{sc['threshold_percentile']}"]["all"]
    quant = prim["method"] == "quantile"
    tf = rarity if quant else (lambda x: x)
    episodes = pd.read_csv(res / "episodes_combined.csv", parse_dates=["start", "end"])
    width = pd.Timedelta(size)
    fig, axes = plt.subplots(2, 1, figsize=(14, 7.5))
    for ax, day in zip(axes, ["Monday", "Wednesday"]):
        D = comp[day]
        E = D[D.eligible]
        s, _ = score_variant(E, prim["normaliser"], "max")
        alarm = confirm((s > thr).reindex(D.index, fill_value=False).values, D.eligible.values, al["persistence_bins"])
        for e in episodes[(episodes.day == day) & episodes.primary].itertuples():
            ax.axvspan(e.start, e.end + width, color=SHADE, lw=0)
        full = tf(s.reindex(D.index))                  # NaN at ineligible bins -> gaps, no line across them
        ax.plot(full.index, full.values, color=SCORE, lw=0.6)
        ax.axhline(tf(thr), color=THR, lw=1.2, ls="--")
        top = float(np.nanmax(full.values))
        y0 = -0.12 * top
        ax.set_ylim(y0 * 1.6, top * 1.1)
        ax.plot(D.index[alarm], np.full(alarm.sum(), y0), "|", color=ALARM, ms=7)
        if day == "Monday":
            b = D.index[0].normalize() + pd.Timedelta(cfg["monday_split"]["boundary"])
            ax.axvline(b, color="#777777", lw=1)
            ax.text(b, 0.97, "  calibration (threshold from here) →", transform=ax.get_xaxis_transform(),
                    fontsize=8, va="top", color="#555555")
            ax.text(b, 0.97, "fitting (benign check) ←  ", transform=ax.get_xaxis_transform(), fontsize=8,
                    va="top", ha="right", color="#555555")
        ax.set_title(f"{day}: primary score ({prim['method']} normalisation, max of L2–L5 + remainder); dashed = threshold "
                     f"p{sc['threshold_percentile']}; ticks at bottom = alarm bins; shaded = primary attack episode",
                     fontsize=9, loc="left")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        ax.set_ylabel("rarity −log10(1 − score)\n(2 = 1 in 100 Monday bins)" if quant else "score")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(res / "figures" / "m4_scores.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
