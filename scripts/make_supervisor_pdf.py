"""
Build the PDF of open questions (request for advice), with figures. Run after the M1-M4 scripts:
    python scripts/make_supervisor_pdf.py --to "Dr. Sathsara Dias"
(--to is optional; without it the PDF names no recipient.)

Writes (git-ignored, regenerated): results/supervisor/Group15_open_questions.pdf and three extra figures
(fig_split.png, fig_mad.png, fig_episode_sizes.png) in results/supervisor/. Every number is read from the result
files written by the other scripts, or stated in DECISIONS.md.
"""
import json
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.loader import load_config  # noqa: E402
from src.scoring import aggregate, normalise  # noqa: E402

COMP_COLORS = {"L2": "#257de0", "L3": "#1baf7a", "L4": "#8a5cd6", "L5": "#f47230", "remainder": "#333333"}
ROLE_COLORS = {"fitting": "#9cc3f0", "calibration": "#257de0", "train": "#1baf7a", "validation": "#8a5cd6",
               "test": "#c8c8c8"}
EPISODE = "#f47230"


def style_axes(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5", lw=0.6)


# ------------------------------------------------------------------ figures
def fig_split(cfg, res, out):
    summ = pd.read_csv(res / "bins_summary.csv")
    summ = summ[summ.bin_size == cfg["binning"]["bin_size"]].set_index("day")
    ep = pd.read_csv(res / "episodes_combined.csv", parse_dates=["start", "end"])
    ep = ep[ep.primary]
    h = lambda t: pd.Timedelta(t) / pd.Timedelta("1h")          # noqa: E731
    days = cfg["data"]["days"]
    role = {"Tuesday": "train", "Wednesday": "validation", "Thursday": "test", "Friday": "test"}
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for r, d in enumerate(days):
        y = len(days) - 1 - r
        a, b = h(summ.loc[d, "first_bin"]), h(summ.loc[d, "last_bin"])
        if d == "Monday":
            m = h(cfg["monday_split"]["boundary"])
            ax.barh(y, m - a, left=a, color=ROLE_COLORS["fitting"], height=0.55)
            ax.barh(y, b - m, left=m, color=ROLE_COLORS["calibration"], height=0.55)
            ax.text((a + m) / 2, y, "fitting (scaler + PCA)", ha="center", va="center", fontsize=8)
            ax.text((m + b) / 2, y, "calibration (normaliser + threshold)", ha="center", va="center", fontsize=8,
                    color="white")
            starts = [a, m]
        else:
            ax.barh(y, b - a, left=a, color=ROLE_COLORS[role[d]], height=0.55)
            label = {"train": "RF train", "validation": "RF validation", "test": "held-out test (not touched yet)"}[role[d]]
            ax.text((a + 1.0 + b) / 2, y, label, ha="center", va="center", fontsize=8,
                    color="white" if role[d] in ("train", "validation") else "#333333")
            starts = [a]
        for s0 in starts:     # first 60 min of each partition: no complete window
            ax.barh(y, 1.0, left=s0, color="none", edgecolor="white", hatch="////", height=0.55, lw=0)
        for e in ep[ep.day == d].itertuples():
            s = h(e.start - e.start.normalize())
            w = max(h(e.end - e.start), 0.02)
            ax.barh(y - 0.4, w, left=s, color=EPISODE, height=0.12)
    ax.set_yticks(range(len(days)))
    ax.set_yticklabels(days[::-1])
    ax.set_xlim(8.5, 17.3)
    ax.set_xticks(range(9, 18))
    ax.set_xticklabels([f"{t:02d}:00" for t in range(9, 18)])
    ax.set_ylim(-0.7, len(days) - 0.4)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor="#777777", edgecolor="white", hatch="////",
                             label="first 60 min of a partition (no complete window)"),
               plt.Rectangle((0, 0), 1, 1, color=EPISODE, label="primary attack episode (â‰¥ 10 flows)")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


def fig_mad(cfg, res, out):
    size = cfg["binning"]["bin_size"]
    model = json.loads((res / "models" / f"calibration_{size}.json").read_text(encoding="utf-8"))["mad_proposal"]
    norm = model["normaliser"]
    comps = norm["components"]
    mon = pd.read_csv(res / "components" / f"Monday_{size}.csv", index_col="bin_start", parse_dates=True)
    cal = mon[(mon.partition == "calibration") & mon.eligible]
    Zn = normalise(cal, norm)
    s, src = aggregate(Zn, "max")
    thr = model["max"]["p95"]["all"]
    share = src[s > thr].value_counts(normalize=True).reindex(comps, fill_value=0)
    p95 = Zn.quantile(0.95)
    cols = [COMP_COLORS[c] for c in comps]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
    x = np.arange(len(comps))
    ax = axes[0]
    ax.bar(x - 0.2, [norm["median"][c] for c in comps], width=0.38, color=cols, label="median")
    ax.bar(x + 0.2, [norm["mad"][c] for c in comps], width=0.38, color=cols, alpha=0.45, label="MAD")
    ax.set_yscale("log")
    ax.set_title("(a) median (solid) and MAD (light) of\nlog(1+energy), Monday calibration", fontsize=9)
    ax = axes[1]
    ax.bar(x, p95.values, color=cols)
    ax.set_yscale("log")
    for i, v in enumerate(p95.values):
        ax.text(i, v * 1.3, f"{v:,.0f}", ha="center", fontsize=8)
    ax.set_title("(b) 95th percentile of the normalised score\n(x âˆ’ median)/(1.4826Â·MAD)", fontsize=9)
    ax = axes[2]
    ax.bar(x, share.values * 100, color=cols)
    for i, v in enumerate(share.values):
        ax.text(i, v * 100 + 2, f"{v * 100:.1f} %", ha="center", fontsize=8)
    ax.set_ylim(0, 112)
    ax.set_title("(c) component that gives the max score,\ncalibration bins above the threshold", fontsize=9)
    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels(comps, fontsize=8)
        style_axes(ax)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return {"share": share, "p95": p95, "thr": thr, "n_cal": len(cal)}


def fig_episode_sizes(cfg, res, out):
    ep = pd.read_csv(res / "episodes_combined.csv")
    m = cfg["evaluation"]["min_flows_per_episode"]
    edges = np.logspace(0, np.log10(ep.flows.max()) + 0.1, 30)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.hist(ep.flows[ep.flows < m], bins=edges, color="#c8c8c8", label=f"small (< {m} flows): {int((ep.flows < m).sum())}")
    ax.hist(ep.flows[ep.flows >= m], bins=edges, color=EPISODE, label=f"primary (â‰¥ {m} flows): {int((ep.flows >= m).sum())}")
    ax.axvline(m, color="#333333", ls="--", lw=1)
    ax.text(m * 1.08, ax.get_ylim()[1] * 0.9, f"{m} flows", fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("attack flows in the episode (log scale)")
    ax.set_ylabel("number of episodes")
    ax.legend(frameon=False, fontsize=8)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ------------------------------------------------------------------ PDF
def main(recipient=""):
    cfg = load_config()
    res = ROOT / cfg["data"]["results_dir"]
    figs = res / "figures"
    out_dir = res / "supervisor"
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_split(cfg, res, out_dir / "fig_split.png")
    mad = fig_mad(cfg, res, out_dir / "fig_mad.png")
    fig_episode_sizes(cfg, res, out_dir / "fig_episode_sizes.png")

    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, spaceAfter=4)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    cap = ParagraphStyle("cap", parent=small, spaceBefore=2, spaceAfter=8)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=16, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=10, spaceAfter=4,
                        textColor=colors.HexColor("#1a3d6e"), keepWithNext=1)
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], fontSize=10.5, spaceBefore=8, spaceAfter=3, keepWithNext=1)
    qstyle = ParagraphStyle("q", parent=body, fontName="Helvetica-Bold", spaceAfter=0)
    title_c = ParagraphStyle("tc", parent=body, alignment=TA_CENTER)
    W = A4[0] - 3.6 * cm

    def img(path, width=W):
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(str(path)).getSize()
        return Image(str(path), width=width, height=width * ih / iw)

    def question_box(lines):
        t = Table([[Paragraph(line, qstyle)] for line in lines], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef4fc")),
                               ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#257de0")),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def table(rows, widths, header=True):
        t = Table([[Paragraph(str(c), small if not (header and i == 0) else ParagraphStyle(
            "th", parent=small, fontName="Helvetica-Bold", textColor=colors.black)) for c in r]
                   for i, r in enumerate(rows)], colWidths=widths)
        st = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
        if header:
            st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0f0")))
        t.setStyle(TableStyle(st))
        return t

    P = lambda t: Paragraph(t, body)                     # noqa: E731
    S = []
    # ---------------- page 1: title, status, summary ----------------
    to_line = f"To: {recipient} Â· " if recipient else ""
    S += [Paragraph("Open questions and request for advice", h1),
          Paragraph("<b>Multi-Resolution Dynamic Mode Decomposition with Principal Component Analysis for "
                    "Interpretable Network Intrusion Detection</b>", body),
          Paragraph("IIT 474-6 Research Project Â· Group 15 (S.V. Uduwana, T.M.M.G.I.U. Thennakoon) Â· "
                    f"{to_line}{date.today():%d %B %Y}", small),
          Spacer(1, 8),
          Paragraph("Where we are", h2),
          P("Milestones <b>M1</b> (data audit, chronological splits, PCA on Monday fitting data) and <b>M2</b> (early "
            "mrDMD feasibility check) are complete, ahead of the plan. The <b>M4</b> detector (Monday calibration, "
            "threshold, alarm persistence) is implemented. <b>Thursday and Friday (held-out test days) have not been "
            "processed at all.</b> Every number below is produced by scripts in our repository; each decision and its "
            "reason is recorded in our decision log (DECISIONS.md, section given in brackets)."),
          P("We would be grateful for your advice on the eleven questions below. Questions 1-4 block our next steps; "
            "5-9 must be settled before the M5 freeze (March 2027), before any test-day score is computed; 10-11 "
            "concern scope."),
          Spacer(1, 4)]
    summary = [["#", "Topic", "Our proposal", "Needed"],
               ["1", "Score normalisation is degenerate for mrDMD levels", "Keep proposal method as primary; add quantile normalisation as a documented deviation", "Now"],
               ["2", "mrDMD nominal parameters after the feasibility check (D5)", "Keep nominal values; confirm our reading of 'subsampling factor 4'; no extra rank cap", "Now"],
               ["3", "Train/validation split for the Random Forest", "Train Tuesday, validate Wednesday; optional secondary refit on both", "Now"],
               ["4", "Ethics determination (D4)", "Your advice on the procedure", "Now"],
               ["5", "Thursday port scan labelled BENIGN", "Exclude 15:04-15:45 from the benign denominator; report separately", "Before M5"],
               ["6", "Attempted labels: citation wording (D1)", "Cite Engelen et al. only as the label source", "Before M5"],
               ["7", "Minimum episode size = 10 flows (D3)", "Keep 10", "Before M5"],
               ["8", "Wilson interval level", "95 %", "Before M5"],
               ["9", "Friday Bot split into 102 episodes", "Report recall per family and pooled", "Before M5"],
               ["10", "Demo / user interface", "Offline figures; replay demo only if expected", "Scope"],
               ["11", "Online / real-time use", "Future work only", "Scope"]]
    S += [table(summary, [0.8 * cm, 6.0 * cm, 8.2 * cm, 2.0 * cm]), Spacer(1, 10),
          KeepTogether([Paragraph("Context: the data", h2), img(figs / "traffic_overview.png", W),
          Paragraph("Figure 1. Flows per 10-s bin, Monday-Friday (regenerated CIC-IDS2017, Engelen et al. 2021; "
                    "timestamps shifted by -5 h, verified for all 14 attacks). Shaded: reference attack episodes "
                    "(attack flows grouped with a 20-s gap). Each day's role is in its title.", cap)]),
          PageBreak()]

    # ---------------- 1 ----------------
    sh, p95 = mad["share"], mad["p95"]
    S += [Paragraph("Questions that block the next steps", h2),
          Paragraph("1. Score normalisation is degenerate for the mrDMD level components (H2)", h3),
          P("As in the proposal, each scored component (levels L2-L5 and the unresolved remainder) is turned into "
            "log(1 + energy) at the current bin and normalised with the median and MAD of the eligible Monday "
            f"calibration bins ({mad['n_cal']:,} bins). On Monday, the level energies at the current bin are almost "
            "always close to zero, so their median and MAD are tiny (about 1e-6 for L5, 3e-4 for L3), while the remainder has "
            "median 0.93 and MAD 0.37 (Fig. 2a). After normalisation the level scores become very large: the 95th "
            f"percentile is {p95['L5']:,.0f} for L5 but only {p95['remainder']:.1f} for the remainder (Fig. 2b)."),
          P(f"With max aggregation, <b>L5 decides {sh['L5'] * 100:.1f} % of the calibration bins above the threshold</b> "
            f"(L2 {sh['L2'] * 100:.1f} %, remainder {sh['remainder'] * 100:.1f} %; Fig. 2c). The detector therefore works "
            "in practice as an 'L5 energy' detector, and the level attribution of Objective 5 would mostly name the "
            "component with the smallest MAD. A likely cause is item 2: most slow modes decay, so their "
            "reconstruction is close to zero at the end of the segment, where the score is read."),
          P("We found this from <b>Monday calibration statistics only</b>, before looking at any Wednesday score."),
          KeepTogether([img(out_dir / "fig_mad.png", W),
          Paragraph("Figure 2. Monday calibration bins, primary detector (levels L2-L5 + remainder). (a) Median and MAD "
                    "used for normalisation (log scale). (b) Size of the normalised scores. (c) Which component "
                    "produces the maximum when the score exceeds the 95th-percentile threshold.", cap)]),
          KeepTogether([img(figs / "m4_scores.png", W),
          Paragraph("Figure 3. Primary score per bin (log scale) with the 95th-percentile threshold from Monday "
                    "calibration (dashed). Ticks at the bottom are alarm bins after 2-bin persistence. Monday: 7 alarm "
                    "episodes in the calibration part (2.3 per hour) and 7 in the fitting part (2.3 per hour). "
                    "Wednesday is shown for illustration only; no metric was computed and nothing was tuned on it.", cap)]),
          P("<b>Options.</b> (a) Keep the proposal's normalisation as the primary method and report the issue. "
            "(b) Add a documented deviation, e.g. normalise each component by its empirical calibration quantile "
            "(the share of Monday calibration bins below the value), or apply a floor to the MAD."),
          P("<b>Our proposal:</b> keep (a) as primary, as pre-registered, and add (b) with quantile normalisation as a "
            "clearly labelled deviation, reporting both. The choice would rest on Monday data and reasoning only."),
          question_box(["Q1. Is a documented deviation (b) acceptable? Should it be the primary or a secondary analysis?"])]

    # ---------------- 2 ----------------
    S += [Paragraph("2. mrDMD nominal parameters after the feasibility check (D5; G1, G2)", h3),
          P("<b>Feasibility check</b> (proposal M2): Hankel-DMD and mrDMD on Wednesday 08:42-11:40 (slowloris, "
            "Slowhttptest, Hulk, GoldenEye; 706 contained 60-min windows) and on 1,091 Monday calibration windows. "
            "Results: (i) the computation is tractable, with a median of 2.2 ms per window, or about 6 s for a full day "
            "at 10 s; (ii) every level is populated, with each segment subsampled to 17-23 points, ranks 3-5 (max 7) "
            "and almost never zero; (iii) a synthetic test passes: a slow sine lands in level 1 and a fast burst does "
            "not, with level-1 error 2-16 %. The rank cut can lose the slow part when a strong burst fills a sixth of "
            "the window."),
          P("<b>Observation:</b> 54-86 % of the slow modes per level are real and decaying, not oscillating, so a "
            "level reconstruction looks like a jump that fades (Fig. 4). In the report we would describe a level as a "
            "<i>time scale of change</i>, not as a rhythm. During DoS episodes L3/L4/L5 rise above the Monday range, "
            "most clearly for Hulk, but they also rise outside the episodes (Fig. 5)."),
          KeepTogether([img(figs / "m2_levels.png", W * 0.92),
          Paragraph("Figure 4. mrDMD of one 60-min Wednesday window, PC1 only: before slowloris (left) and 9 minutes "
                    "into slowloris (right). Rows: observation, level 1 (local background), levels 2-5, unresolved "
                    "remainder.", cap)]),
          KeepTogether([img(figs / "m2_current_energy.png", W * 0.92),
          Paragraph("Figure 5. log(1 + energy) of each component at the current bin, Wednesday. Grey band: Monday "
                    "calibration range up to the 95th percentile (reference only, not a threshold). Shaded: DoS "
                    "episodes.", cap)]),
          P("<b>Our interpretation needing confirmation:</b> 'subsampling factor of four' is read as sampling at "
            "4 x Nyquist, i.e. 8 samples per cycle at the pi/4 threshold, as in Kutz et al. (2016). Each segment is "
            "therefore subsampled to about 16 points, which matches the '> 16 snapshots per deepest segment' rule."),
          question_box(["Q2a. Is this reading of 'subsampling factor of four' correct?",
                        "Q2b. May we keep the nominal values (pi/4 threshold, 20 % delay, 5 levels) unchanged?",
                        "Q2c. May we document the rank cap as 'none beyond the Hankel matrix size' (max observed rank 7)?"])]

    # ---------------- 3, 4 ----------------
    S += [Paragraph("3. Train / validation split for the Random Forest baselines (E1)", h3),
          P("Fixed from the attack schedule and label counts only, before any model was trained: <b>train = Tuesday</b> "
            "(FTP/SSH-Patator: 3 primary episodes, 736 positive bins), <b>validation = Wednesday</b> (DoS: 10 primary "
            "episodes, 358 positive bins). All 10 Wednesday episodes start more than 60 minutes after the first bin, "
            "so the mrDMD detector can evaluate them from onset (Fig. 6)."),
          KeepTogether([img(out_dir / "fig_split.png", W),
          Paragraph("Figure 6. Role of each day and the primary attack episodes. Hatched: first 60 minutes of a "
                    "partition, where no complete analysis window exists.", cap)]),
          table([["Option", "Train", "Validation", "Primary episodes in validation", "Evaluable from onset"],
                 ["1 (chosen)", "Tuesday", "Wednesday", "10 (358 positive bins)", "10"],
                 ["2", "Wednesday", "Tuesday", "3 (736 positive bins)", "2 (FTP starts 09:19:20; data from 08:53:40)"],
                 ["3", "Tue + Wed before 10:40", "Wed from 10:40", "5 (139 positive bins)", "0 (all end by 11:19:49)"]],
                [2.0 * cm, 3.2 * cm, 2.8 * cm, 4.2 * cm, 4.8 * cm]),
          Spacer(1, 4),
          P("<b>Limitation:</b> the RF never sees DoS in training. The mrDMD detector sees no attack at all before "
            "testing. Thursday/Friday results would be reported separately for families seen and unseen in RF training."),
          question_box(["Q3a. Do you agree with this split?",
                        "Q3b. May we add a secondary RF refitted on Tuesday + Wednesday with the settings frozen from "
                        "validation? (The proposal says class weights come from training data only.)"]),
          Paragraph("4. Ethics determination (D4)", h3),
          P("The proposal states that no ethics determination has been made, and we claim no approval. The work is an "
            "offline analysis of a public, recorded dataset; no traffic is generated and no system is accessed."),
          question_box(["Q4. Is an ethics determination or approval needed under university procedures, and from whom?"])]

    # ---------------- 5-9 ----------------
    S += [Paragraph("Questions to settle before the M5 freeze (before any test-day score)", h2),
          Paragraph("5. Thursday port scan labelled BENIGN (A8)", h3),
          P("73,456 Thursday flows from 192.168.10.8 between 15:04 and 15:45, to 411 hosts and 1,106 ports, are "
            "labelled BENIGN, although the CIC documentation describes an Infiltration port scan from this host at "
            "that time (hatched area, Fig. 7). We do not change labels."),
          KeepTogether([img(figs / "traffic_Thursday.png", W),
          Paragraph("Figure 7. Thursday traffic (held-out test day; labels and traffic only, no detector output).", cap)]),
          P("<b>Options:</b> (a) evaluate as labelled, so alarms there count as false alarms; (b) exclude 15:04-15:45 "
            "from the benign false-alarm denominator and report alarms there separately; (c) both, with (b) primary. "
            "<b>Our proposal:</b> (c)."),
          question_box(["Q5. Which treatment should we fix before testing?"]),
          Paragraph("6. Attempted labels: citation wording (D1; A9)", h3),
          P("Our policy, as in the proposal, counts 'X - Attempted' flows as attack in the primary analysis, with "
            "exclusion as a secondary analysis. Engelen et al. (2021) introduced this label 'to decouple intent from "
            "effect' and treat Attempted flows as BENIGN in their own benchmark, yet the proposal cites them next to "
            "our policy. We would cite them only as the source of the label, and justify the policy on its own: a "
            "bin-level detector sees the aggregated campaign traffic. In our release only 9,144 of 433,977 "
            "attack-labelled flows are Attempted."),
          question_box(["Q6. Do you agree with this wording?"]),
          Paragraph("7. Minimum episode size = 10 attack flows (D3; E0.3)", h3),
          P("Combined reference episodes with fewer than 10 attack flows are reported separately, giving 98 primary "
            "and 88 small episodes. The threshold was fixed from labels and Monday benign statistics only. The sizes "
            "show a natural gap (Fig. 8): only 1 episode has 10-19 flows. Fewer than 10 flows is also far below the "
            "normal change between neighbouring Monday bins (median 53 flows). Consequence: no primary episode "
            "remains for Heartbleed or Web Attack - SQL Injection, and Thursday has only 3 primary episodes."),
          KeepTogether([img(out_dir / "fig_episode_sizes.png", W * 0.8),
          Paragraph("Figure 8. Attack flows per combined reference episode (186 episodes, Tuesday-Friday).", cap)]),
          question_box(["Q7. Do you agree with the threshold of 10 flows?"]),
          Paragraph("8. Wilson interval level", h3),
          P("The proposal does not state the confidence level for the episode-recall intervals. We use 95 %."),
          question_box(["Q8. Is 95 % acceptable?"]),
          Paragraph("9. Friday Bot traffic splits into 102 episodes (E0.2)", h3),
          P("The Bot sends a burst of about 21 flows every ~100 s from 10:53 to 12:59 (Fig. 9). The 20-s gap rule "
            "therefore turns one campaign into 102 episodes, 74 of them primary, out of 82 primary episodes on Friday. "
            "A pooled Friday episode recall would be dominated by Bot. We propose to report recall per family as well "
            "as pooled."),
          KeepTogether([img(figs / "traffic_Friday.png", W),
          Paragraph("Figure 9. Friday traffic (held-out test day; labels and traffic only). The many thin shaded "
                    "bands between 10:53 and 12:59 are Bot episodes.", cap)]),
          question_box(["Q9. Is reporting per family plus pooled acceptable, or should Bot bursts be grouped differently "
                        "(decided before testing)?"]),
          Paragraph("Scope", h2),
          Paragraph("10. Demonstration / user interface", h3),
          P("The study is planned as offline, script-based analysis with figures and tables."),
          question_box(["Q10. Is a demonstration or interface expected for the final presentation? If so, we would "
                        "show a replay of recorded data only."]),
          Paragraph("11. Online / real-time use", h3),
          P("Real-time deployment is outside the proposal. We would mention a replay-based (streaming) evaluation "
            "only as future work."),
          question_box(["Q11. Do you agree?"]),
          Spacer(1, 10),
          Paragraph("Thank you. Details, code and the full decision log are in our project repository and can be "
                    "shared on request.", small)]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(1.8 * cm, 1.1 * cm, "Group 15 - open questions")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f"page {doc.page}")
        canvas.restoreState()

    pdf = out_dir / "Group15_open_questions.pdf"
    SimpleDocTemplate(str(pdf), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                      bottomMargin=1.6 * cm, title="Group 15 - open questions",
                      author="Group 15").build(S, onFirstPage=footer, onLaterPages=footer)
    print(f"Saved {pdf}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Build the PDF of open questions.")
    ap.add_argument("--to", default="", help='recipient shown on page 1, e.g. "Dr. Sathsara Dias" (optional)')
    main(ap.parse_args().to)
