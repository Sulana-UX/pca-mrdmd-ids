"""
M2 early feasibility check (proposal: "apply Hankel-DMD and mrDMD to a limited period containing a documented
denial-of-service episode, to confirm that the level-wise components behave sensibly and that the computation is
tractable"). Run from the project folder:
    python scripts/m2_feasibility.py

Data: Wednesday 10 s bins from the first bin to 11:40 (slowloris, Slowhttptest, Hulk, GoldenEye), and, as a
benign reference, every eligible Monday CALIBRATION window. PC scores use the scaler + PCA fitted on Monday fitting.
Only contained windows (60 min = 360 bins, inside one day and partition) are used.

This looks at decomposition behaviour and run time only. It computes NO threshold, NO detection metric and
chooses NO setting from Wednesday detection performance.

Writes (git-ignored, regenerated):
    results/m2_components.csv            per window end: log(1 + energy) of each component at the current time
    results/m2_segments.csv              per window end and level: rank, slow modes, delays, step
    results/m2_feasibility.md            short note with the numbers
    results/figures/m2_levels.png        full mrDMD of two windows (before / during slowloris), PC1
    results/figures/m2_current_energy.png component energy at the current time, Wednesday, with episodes
"""
import sys
import time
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
from src.features import feature_matrix, monday_partition  # noqa: E402
from src import pca as pca_mod  # noqa: E402
from src.mrdmd import decompose, current_components, params  # noqa: E402
from src.windows import eligible_ends, window_bins  # noqa: E402

PERIOD_END = "11:40:00"
EXAMPLES = {"before slowloris (window ends 09:45:00)": "09:45:00",
            "during slowloris (window ends 09:58:00)": "09:58:00"}
SHADE = "#fbd9c6"
TEXT = "#333333"
# components: L1 = background (not scored in the primary score), L2..L5, remainder
COLORS = {"L1": "#9e9e9e", "L2": "#257de0", "L3": "#1baf7a", "L4": "#8a5cd6", "L5": "#f47230", "remainder": "#333333"}


def pc_scores(day, cfg, model, size):
    bins = pd.read_csv(ROOT / cfg["data"]["bins_dir"] / f"{day}_{size}.csv", index_col="bin_start", parse_dates=True)
    return pca_mod.transform(model, feature_matrix(bins, cfg)[model["features"]]), bins


def run(Z, ends, W, p):
    rows, segs, times = [], [], []
    for i in ends:
        X = Z.values[i - W + 1:i + 1].T                 # (PCs, 360), contained window ending at bin i
        t0 = time.perf_counter()
        comp, infos = current_components(X, p)
        times.append(time.perf_counter() - t0)
        q = X.shape[0]
        row = {"bin_start": Z.index[i]}
        row.update({k: float(np.log1p(np.sum(v ** 2) / q)) for k, v in comp.items()})
        rows.append(row)
        segs += [{"bin_start": Z.index[i], **s} for s in infos]
    return pd.DataFrame(rows).set_index("bin_start"), pd.DataFrame(segs), np.array(times)


def synthetic_sensitivity(p, T=360):
    """Level-1 error on the synthetic signal of tests/test_mrdmd.py for several burst lengths and sizes."""
    t = np.arange(T)
    load = np.array([1.0, -0.5, 0.8])
    slow = np.outer(load, 2 * np.sin(2 * np.pi * t / T)) + np.array([[1.0], [0.5], [-0.5]])
    rows = []
    for length in (20, 40, 60):
        for amp in (1.0, 3.0):
            burst = np.zeros((3, T))
            burst[:, T - length:] = np.outer([0.5, 1.0, -0.7], amp * np.sin(2 * np.pi * t[T - length:] / 8))
            errs = []
            for seed in range(20):
                X = slow + burst + 0.05 * np.random.default_rng(seed).normal(size=(3, T))
                levels, _, _ = decompose(X, p)
                b = slice(20, T - length - 10)
                errs.append(np.linalg.norm(levels[0][:, b] - slow[:, b]) / np.linalg.norm(slow[:, b]))
            rows.append({"burst_snapshots": length, "burst_amplitude": amp,
                         "l1_error_median": round(float(np.median(errs)), 3), "l1_error_worst": round(float(max(errs)), 3)})
    return pd.DataFrame(rows)


def main():
    cfg = load_config()
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    model = pca_mod.load(res / "models" / f"pca_{size}.pkl")
    p = params(cfg)
    W = window_bins(cfg)

    # Wednesday: one partition (validation day); windows end between the first eligible bin and PERIOD_END
    Zw, bw = pc_scores("Wednesday", cfg, model, size)
    day = Zw.index[0].normalize()
    ends_w = eligible_ends(Zw.index, ["validation"] * len(Zw), W)
    ends_w = ends_w[Zw.index[ends_w] <= day + pd.Timedelta(PERIOD_END)]
    # Monday calibration (benign reference)
    Zm, bm = pc_scores("Monday", cfg, model, size)
    part = monday_partition(bm, cfg)
    ends_m = eligible_ends(Zm.index, part.values, W)
    ends_m = ends_m[part.values[ends_m] == "calibration"]

    cw, sw, tw = run(Zw, ends_w, W, p)
    cm, sm, tm = run(Zm, ends_m, W, p)
    cw.assign(day="Wednesday").to_csv(res / "m2_components.csv")
    cm.assign(day="Monday").to_csv(res / "m2_components.csv", mode="a", header=False)
    pd.concat([sw.assign(day="Wednesday"), sm.assign(day="Monday")]).to_csv(res / "m2_segments.csv", index=False)

    # full decomposition of two example windows, timed as well
    full = {}
    t_full = []
    for name, hhmm in EXAMPLES.items():
        i = Zw.index.get_loc(day + pd.Timedelta(hhmm))
        X = Zw.values[i - W + 1:i + 1].T
        t0 = time.perf_counter()
        levels, rem, infos = decompose(X, p)
        t_full.append(time.perf_counter() - t0)
        full[name] = (Zw.index[i - W + 1:i + 1], X, levels, rem)

    # ---------------- figures ----------------
    comb = pd.read_csv(res / "episodes_combined.csv", parse_dates=["start", "end"])
    ep = comb[(comb["day"] == "Wednesday") & comb["primary"] & (comb["start"] <= day + pd.Timedelta(PERIOD_END))]
    width = pd.Timedelta(size)
    (res / "figures").mkdir(parents=True, exist_ok=True)

    names = [f"L{i}" for i in range(1, p["max_levels"] + 1)] + ["remainder"]
    fig, axes = plt.subplots(len(names) + 1, 2, figsize=(13, 11), sharex="col")
    for c, (title, (t, X, levels, rem)) in enumerate(full.items()):
        series = [("observation (PC1)", X[0], TEXT)] + \
                 [(n, (levels[k][0] if n != "remainder" else rem[0]), COLORS[n]) for k, n in enumerate(names)]
        for r, (label, y, col) in enumerate(series):
            ax = axes[r, c]
            for e in ep.itertuples():
                if e.end + width >= t[0] and e.start <= t[-1]:
                    ax.axvspan(max(e.start, t[0]), min(e.end + width, t[-1]), color=SHADE, lw=0)
            ax.plot(t, y, color=col, lw=1)
            ax.set_ylabel(label if label != "L1" else "L1 (background)", fontsize=8, rotation=0, ha="right", va="center")
            ax.tick_params(labelsize=7)
            ax.grid(axis="y", color="#e5e5e5", lw=0.6)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
        axes[0, c].set_title(f"Wednesday, {title}", fontsize=10, loc="left", color=TEXT)
        axes[-1, c].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.suptitle("mrDMD of one 60-min window, PC1 only (shaded = primary attack episode)", fontsize=11)
    fig.tight_layout()
    fig.savefig(res / "figures" / "m2_levels.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(len(names), 1, figsize=(13, 10), sharex=True)
    tt = cw.index
    for ax, n in zip(axes, names):
        for e in ep.itertuples():
            ax.axvspan(e.start, e.end + width, color=SHADE, lw=0)
        lo, hi = cm[n].quantile([0.5, 0.95])
        ax.axhspan(cm[n].min(), hi, color="#eeeeee", lw=0, zorder=0)
        ax.axhline(lo, color="#bbbbbb", lw=0.8, ls="--")
        ax.plot(tt, cw[n], color=COLORS[n], lw=1)
        ax.set_ylabel(n if n != "L1" else "L1 (backgr.)", rotation=0, ha="right", va="center", fontsize=9)
        ax.grid(axis="y", color="#e5e5e5", lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    axes[-1].set_xlabel("Wednesday, end of the 60-min window (= current bin)")
    labels = ep.assign(f=ep["families"].str.replace("DoS ", "")).groupby("f")["start"].min().sort_values()
    for j, (f, s) in enumerate(labels.items()):
        axes[0].text(s, 1.08 + 0.18 * (j % 2), f, transform=axes[0].get_xaxis_transform(), fontsize=8, color=TEXT)
    fig.suptitle("log(1 + energy) of each mrDMD component at the current bin. Grey band: Monday calibration "
                 "min to 95th percentile, dashed: median (reference only, not a threshold)", fontsize=10, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(res / "figures" / "m2_current_energy.png", dpi=150)
    plt.close(fig)

    # ---------------- note ----------------
    seg = pd.concat([sw, sm])
    per_level = (seg.groupby("level").agg(segment_len=("n", "median"), step=("step", "median"), n_sub=("n_sub", "median"),
                                          delays=("delays", "median"), rank_median=("rank", "median"),
                                          rank_max=("rank", "max"), rank0_share=("rank", lambda r: float((r == 0).mean())),
                                          slow_median=("n_slow", "median"),
                                          no_slow_share=("n_slow", lambda r: float((r == 0).mean())),
                                          slow_total=("n_slow", "sum"), slow_real=("n_slow_real", "sum"),
                                          slow_abs_lam_median=("slow_abs_lam_median", "median"))
                 .round(3).reset_index())
    per_level["slow_real_share"] = (per_level["slow_real"] / per_level["slow_total"]).round(3)

    def med_ratio(n, mask):
        return float(np.median(cw.loc[mask, n]) - np.median(cm[n]))

    in_attack = pd.Series(False, index=cw.index)
    for e in ep.itertuples():
        in_attack |= (cw.index >= e.start) & (cw.index <= e.end)
    comp_table = pd.DataFrame({
        "component": names,
        "Monday calib median": [round(float(cm[n].median()), 3) for n in names],
        "Monday calib p95": [round(float(cm[n].quantile(0.95)), 3) for n in names],
        "Wed outside episodes median": [round(float(cw.loc[~in_attack, n].median()), 3) for n in names],
        "Wed inside episodes median": [round(float(cw.loc[in_attack, n].median()), 3) for n in names],
    })
    by_episode = []
    for e in ep.itertuples():
        m = (cw.index >= e.start) & (cw.index <= e.end)
        if m.any():
            by_episode.append({"episode": f"{e.families} {e.start:%H:%M:%S}", "bins": int(m.sum()),
                               **{n: round(float(cw.loc[m, n].median()), 2) for n in names}})
    by_episode = pd.DataFrame(by_episode)

    def md(df):
        cols = list(df.columns)
        out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
        return "\n".join(out)

    note = [
        "# M2 feasibility check — numbers (generated by scripts/m2_feasibility.py)\n",
        f"Window {W} bins ({size}), delay fraction {p['delay_fraction']}, max levels {p['max_levels']}, "
        f"subsampled points per segment {p['subsampled_snapshots']}, slow threshold {p['slow_freq_threshold_rad']:.4f} rad, "
        f"rank: Gavish-Donoho, cap {p['rank_cap']}. PCs: {model['k']}.\n",
        f"Windows: Wednesday {len(cw)} (current bin {cw.index[0]:%H:%M:%S} to {cw.index[-1]:%H:%M:%S}); "
        f"Monday calibration {len(cm)} ({cm.index[0]:%H:%M:%S} to {cm.index[-1]:%H:%M:%S}).\n",
        "## Run time (this PC, one process)\n",
        f"- current-time scoring (one segment per level): median {np.median(np.r_[tw, tm]) * 1000:.1f} ms per window, "
        f"max {np.max(np.r_[tw, tm]) * 1000:.1f} ms; {len(tw) + len(tm)} windows in {np.sum(tw) + np.sum(tm):.1f} s.",
        f"- full decomposition (all {2 ** p['max_levels'] - 1} segments): {np.mean(t_full) * 1000:.1f} ms per window.",
        f"- a whole day at 10 s (~2,900 windows) would take about {np.median(np.r_[tw, tm]) * 2900:.0f} s.\n",
        "## Segments per level (Wednesday + Monday windows, newest segment of each level)\n",
        md(per_level), "",
        "`rank0_share`: share of segments where the Gavish-Donoho cut kept no singular value; "
        "`no_slow_share`: share with no slow mode (that level then contributes zero). `slow_real_share`: share of slow "
        "modes with a real eigenvalue (a decaying/growing trend, not an oscillation); `slow_abs_lam_median`: median "
        "|eigenvalue| of slow modes per subsampled step (< 1 = decaying).\n",
        "## Component energy at the current bin, log(1 + energy)\n",
        md(comp_table), "",
        "## Per Wednesday primary episode (median over the bins of the episode)\n",
        md(by_episode), "",
    ]
    note += ["## Synthetic sensitivity (slow sine, 1 cycle per window, + fast burst at the end, 20 noise draws)\n",
             md(synthetic_sensitivity(p)), "",
             "`l1_error`: relative error of level 1 against the true slow part before the burst (median and worst "
             "of 20 draws). A long, strong burst can make the Gavish-Donoho cut drop the slow pair from level 1.\n"]
    (res / "m2_feasibility.md").write_text("\n".join(note), encoding="utf-8")
    print("\n".join(note))


if __name__ == "__main__":
    main()
