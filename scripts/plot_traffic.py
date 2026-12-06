"""
Plot Monday-Friday traffic per 10 s bin with the reference attack episodes (Phase 1 / M1).

Run from the project folder (after make_bins.py and make_episodes.py):
    python scripts/plot_traffic.py

Writes (git-ignored, regenerated):
    results/figures/traffic_overview.png    5 rows, one per day, same clock-time axis
    results/figures/traffic_{day}.png       one larger figure per day

Shows: total flows per bin (blue), attack-labelled flows per bin (orange), primary reference episodes (shaded),
small episodes (< min_flows_per_episode, ticks at the bottom), the Monday fitting/calibration boundary, the role
of each day (fitting/calibration, train, validation, held-out test), and the Thursday 15:04-15:45 port scan that
is labelled BENIGN (DECISIONS.md A8). Labels and traffic only; no detector output. Nothing here is used to choose
any setting.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config  # noqa: E402

TOTAL = "#257de0"      # all flows
ATTACK = "#f47230"     # attack-labelled flows
SHADE = "#fbd9c6"      # primary episode
TEXT = "#333333"
MUTED = "#777777"
SHORT = {"FTP-Patator": "FTP", "SSH-Patator": "SSH", "DoS slowloris": "slowloris", "DoS Slowhttptest": "Slowhttptest",
         "DoS Hulk": "Hulk", "DoS GoldenEye": "GoldenEye", "Web Attack - Brute Force": "Web brute force",
         "Web Attack - XSS": "XSS", "Infiltration": "Infiltration", "Bot": "Bot", "PortScan": "PortScan",
         "DDoS": "DDoS"}
REF_DATE = pd.Timestamp("2000-01-01")   # all days drawn on one clock-time axis


def clock(ts):
    """Move timestamps to REF_DATE keeping the time of day, so every day shares the x-axis."""
    return REF_DATE + (ts - ts.dt.normalize()) if isinstance(ts, pd.Series) else REF_DATE + (ts - ts.normalize())


def roles(cfg):
    r = {"Monday": "Monday: fitting | calibration (unsupervised detector)"}
    r.update({d: f"{d}: RF train" for d in cfg["evaluation"]["supervised_train_days"]})
    r.update({d: f"{d}: RF validation" for d in cfg["evaluation"]["supervised_validation_days"]})
    r.update({d: f"{d}: held-out test" for d in cfg["evaluation"]["test_days"]})
    return r


def draw_day(ax, day, bins, comb, fam, cfg, big=False):
    t = clock(bins["bin_start"])
    width = pd.Timedelta(cfg["binning"]["bin_size"])
    ep = comb[comb["day"] == day]
    prim, small = ep[ep["primary"]], ep[~ep["primary"]]
    for r in prim.itertuples():
        ax.axvspan(clock(r.start), clock(r.end) + width, color=SHADE, lw=0, zorder=0)
    # all flows; +1 so empty bins can be drawn on the log axis
    ax.plot(t, bins["flows"] + 1, color=TOTAL, lw=0.8 if not big else 1.0, label="all flows", zorder=2)
    att = bins["attack_flows"].where(bins["attack_flows"] > 0)
    ax.plot(t, att + 1, color=ATTACK, lw=0.8 if not big else 1.0, label="attack-labelled flows", zorder=3)
    ax.set_yscale("log")
    ymax = max(10, (bins["flows"] + 1).max())
    ax.set_ylim(0.8, ymax * 8)
    # small episodes: ticks at the bottom
    for r in small.itertuples():
        ax.plot([clock(r.start)], [1.0], marker="|", ms=8, color=ATTACK, mew=1.2, zorder=4)
    # one label per family, at the middle of its primary episodes (staggered so neighbours do not collide)
    pf = fam[(fam["day"] == day) & (fam["flows"] >= cfg["evaluation"]["min_flows_per_episode"])]
    env = pf.groupby("family").agg(s=("start", "min"), e=("end", "max")).sort_values("s")
    for i, (name, r) in enumerate(env.iterrows()):
        mid = clock(r["s"] + (r["e"] - r["s"]) / 2)
        ax.text(mid, ymax * (2.2 if i % 2 == 0 else 4.8), SHORT.get(name, name), ha="center", va="center",
                fontsize=8 if not big else 9, color=TEXT)
    if day == "Monday":
        b = REF_DATE + pd.Timedelta(cfg["monday_split"]["boundary"])
        ax.axvline(b, color=MUTED, lw=1, ls="--", zorder=1)
        ax.text(b, ymax * 3.5, "  calibration →", fontsize=8, color=MUTED, va="center")
        ax.text(b, ymax * 3.5, "← fitting  ", fontsize=8, color=MUTED, va="center", ha="right")
    if day == "Thursday":   # DECISIONS.md A8: documented port scan, labelled BENIGN in the data
        s, e = REF_DATE + pd.Timedelta("15:04:00"), REF_DATE + pd.Timedelta("15:45:00")
        ax.axvspan(s, e, facecolor="none", edgecolor=MUTED, hatch="////", lw=0, zorder=0)
        ax.text(s + (e - s) / 2, ymax * 2.2, "scan labelled\nBENIGN (A8)", ha="center", va="center",
                fontsize=7 if not big else 8, color=MUTED,
                bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_ylabel("flows per bin + 1")


def main():
    cfg = load_config()
    size = cfg["binning"]["bin_size"]
    res = ROOT / cfg["data"]["results_dir"]
    bins_dir = ROOT / cfg["data"].get("bins_dir", "data/bins")
    comb = pd.read_csv(res / "episodes_combined.csv", parse_dates=["start", "end"])
    fam = pd.read_csv(res / "episodes_family.csv", parse_dates=["start", "end"])
    role = roles(cfg)
    days = cfg["data"]["days"]
    data = {d: pd.read_csv(bins_dir / f"{d}_{size}.csv", parse_dates=["bin_start"]) for d in days}
    xlim = (REF_DATE + pd.Timedelta("08:30:00"), REF_DATE + pd.Timedelta("17:15:00"))
    fmt = mdates.DateFormatter("%H:%M")
    (res / "figures").mkdir(parents=True, exist_ok=True)
    legend = [plt.Line2D([], [], color=TOTAL, lw=1.5, label="all flows"),
              plt.Line2D([], [], color=ATTACK, lw=1.5, label="attack-labelled flows"),
              plt.Rectangle((0, 0), 1, 1, color=SHADE, label=f"primary episode (≥ {cfg['evaluation']['min_flows_per_episode']} flows)"),
              plt.Line2D([], [], color=ATTACK, marker="|", ls="none", ms=8, mew=1.2, label="small episode")]

    fig, axes = plt.subplots(len(days), 1, figsize=(12, 2.3 * len(days)), sharex=True)
    for ax, d in zip(axes, days):
        draw_day(ax, d, data[d], comb, fam, cfg)
        ax.set_title(role[d], loc="left", fontsize=10, color=TEXT)
    axes[-1].set_xlim(*xlim)
    axes[-1].xaxis.set_major_formatter(fmt)
    axes[-1].set_xlabel("time of day (after the −5 h shift)")
    fig.suptitle(f"Flows per {size} bin, Monday–Friday (log scale)", y=0.995, fontsize=12)
    fig.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, 0.975), ncol=4, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.955))
    fig.savefig(res / "figures" / "traffic_overview.png", dpi=150)
    plt.close(fig)

    for d in days:
        fig, ax = plt.subplots(figsize=(13, 4.6))
        draw_day(ax, d, data[d], comb, fam, cfg, big=True)
        ax.set_xlim(*xlim)
        ax.xaxis.set_major_formatter(fmt)
        ax.xaxis.set_major_locator(mdates.MinuteLocator(byminute=[0, 30]))
        ax.tick_params(axis="x", labelsize=8)
        ax.set_xlabel("time of day (after the −5 h shift)")
        ax.set_title(f"{role[d]} — flows per {size} bin (log scale)", loc="left", fontsize=11, color=TEXT)
        ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, frameon=False, fontsize=8)
        fig.tight_layout()
        fig.savefig(res / "figures" / f"traffic_{d}.png", dpi=150)
        plt.close(fig)
    print(f"Saved traffic_overview.png and traffic_<day>.png to {res / 'figures'}")


if __name__ == "__main__":
    main()
