"""
Evaluation metrics (proposal, Objective 4; docs/03_methodology.tex "Evaluation").

Inputs for one day:
    D        bins of the day (index = bin_start, columns: is_empty, label, eligible)
    episodes combined reference episodes of the day (results/episodes_combined.csv rows)
    score    detector score on the eligible bins (Series), and the threshold fixed on Monday calibration

Evaluation state of every bin, by priority (methodology):
    active    inside a reference episode (first_bin .. last_bin), small episodes included
    tail      within post_attack_tail_minutes after an episode's last bin (= analysis window length)
    excluded  inside a configured benign exclusion (Thursday port scan labelled BENIGN, DECISIONS I.5)
    benign    every other eligible bin
    ineligible  no complete contained window, or an empty bin -> left out of every primary metric

Metrics:
    bin level    precision, recall, F1 of confirmed alarm bins against the primary bin label (>= 1 attack flow),
                 PR-AUC and ROC-AUC of the score (where both classes exist); on eligible active + benign bins
                 (tail and excluded bins are left out and reported separately)
    benign       raw exceedance rate, alarm-bin FPR after persistence, false-alarm episodes per eligible benign hour
    episodes     recall of primary episodes evaluable from onset (eligible at their first bin), Wilson interval
                 (descriptive), undetected episodes listed, per family; delay = episode onset -> end of the first
                 confirmed alarm bin inside the episode (median over detected episodes)
Nothing here chooses a setting: thresholds come from Monday calibration.
"""
import math

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from src.alarms import alarm_episodes, confirm

STATES = ("active", "tail", "excluded", "benign", "ineligible")


def wilson(k, n, conf=0.95):
    """Wilson score interval for k successes out of n (descriptive)."""
    if n == 0:
        return (float("nan"), float("nan"))
    z = {0.90: 1.6448536, 0.95: 1.959964, 0.99: 2.5758293}.get(conf)
    if z is None:
        from scipy.stats import norm
        z = float(norm.ppf(0.5 + conf / 2))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def bin_states(D, episodes, bin_size, tail_minutes, exclusions=()):
    """Evaluation state of every bin. exclusions: list of (start, end) Timestamps, end exclusive."""
    idx = D.index
    size = pd.Timedelta(bin_size)
    active = np.zeros(len(idx), bool)
    tail = np.zeros(len(idx), bool)
    for e in episodes.itertuples():
        a, b = pd.Timestamp(e.first_bin), pd.Timestamp(e.last_bin)
        active |= (idx >= a) & (idx <= b)
        tail |= (idx > b) & (idx < b + size + pd.Timedelta(minutes=tail_minutes))
    excl = np.zeros(len(idx), bool)
    for s, t in exclusions:
        excl |= (idx >= s) & (idx < t)
    state = np.select([~D["eligible"].to_numpy(bool), active, tail, excl],
                      ["ineligible", "active", "tail", "excluded"], default="benign")
    return pd.Series(state, index=idx, name="state")


def exclusions_for_day(cfg, day, date, use=True):
    """Configured benign exclusions (DECISIONS I.5) for one day, as (start, end) Timestamps."""
    if not use:
        return []
    out = []
    for x in cfg["evaluation"].get("benign_exclusions") or []:
        if x["day"] == day:
            out.append((date + pd.Timedelta(x["start"]), date + pd.Timedelta(x["end"])))
    return out


def evaluate_day(D, episodes, score, thr, cfg, day, use_exclusions=True):
    """All primary metrics for one day. Returns (summary dict, per-episode DataFrame, alarm DataFrame)."""
    ev, al = cfg["evaluation"], cfg["alarms"]
    size = cfg["binning"]["bin_size"]
    width = pd.Timedelta(size)
    date = D.index[0].normalize()
    state = bin_states(D, episodes, size, ev["post_attack_tail_minutes"],
                       exclusions_for_day(cfg, day, date, use_exclusions))
    s = score.reindex(D.index)
    above = (s > thr).fillna(False).to_numpy(bool)
    elig = D["eligible"].to_numpy(bool)
    alarm = confirm(above, elig, al["persistence_bins"])
    y = D["label"].to_numpy(int)

    # ---- bin level (eligible active + benign) ----
    m = state.isin(["active", "benign"]).to_numpy()
    tp = int((alarm & m & (y == 1)).sum())
    fp = int((alarm & m & (y == 0)).sum())
    fn = int((~alarm & m & (y == 1)).sum())
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if (tp + fp) and (tp + fn) and (prec + rec) else float("nan")
    yy, ss = y[m], s.to_numpy()[m]
    two = len(np.unique(yy)) == 2
    pr_auc = float(average_precision_score(yy, ss)) if two else float("nan")
    roc_auc = float(roc_auc_score(yy, ss)) if two else float("nan")

    # ---- benign ----
    b = (state == "benign").to_numpy()
    hours = b.sum() * width / pd.Timedelta("1h")
    eps = alarm_episodes(alarm, D.index, size, al["merge_gap_bins"])
    kinds = []
    for e in eps.itertuples():
        st = state[(D.index >= e.start) & (D.index < e.end)][alarm[(D.index >= e.start) & (D.index < e.end)]]
        kinds.append("attack" if (st == "active").any() else "tail" if (st == "tail").any()
                     else "excluded" if (st == "excluded").any() else "false")
    eps["kind"] = kinds
    n_false = int((eps["kind"] == "false").sum()) if len(eps) else 0

    # ---- episodes ----
    rows = []
    for e in episodes.itertuples():
        a, z = pd.Timestamp(e.first_bin), pd.Timestamp(e.last_bin)
        inside = (D.index >= a) & (D.index <= z)
        onset_ok = bool(D["eligible"].get(a, False))
        hit = np.flatnonzero(alarm & inside)
        det_time = D.index[hit[0]] + width if hit.size else pd.NaT
        rows.append({"day": day, "start": pd.Timestamp(e.start), "end": pd.Timestamp(e.end), "families": e.families,
                     "flows": e.flows, "primary": bool(e.primary), "n_bins": int(inside.sum()),
                     "evaluable_from_onset": onset_ok, "evaluable_later": (not onset_ok) and bool((inside & elig).any()),
                     "detected": bool(hit.size), "detection_time": det_time,
                     "delay_s": (det_time - pd.Timestamp(e.start)).total_seconds() if hit.size else float("nan"),
                     "alarm_bins": int((alarm & inside).sum())})
    E = pd.DataFrame(rows)
    P = E[E.primary & E.evaluable_from_onset] if len(E) else E
    k, n = (int(P.detected.sum()), len(P)) if len(P) else (0, 0)
    lo, hi = wilson(k, n, ev["wilson_confidence"])

    summary = {
        "day": day, "threshold": thr,
        "bins": {st: int((state == st).sum()) for st in STATES},
        "bin_level": {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1,
                      "pr_auc": pr_auc, "roc_auc": roc_auc, "positive_bins": int((m & (y == 1)).sum())},
        "benign": {"eligible_benign_bins": int(b.sum()), "eligible_benign_hours": hours,
                   "raw_exceedance": float(above[b].mean()) if b.any() else float("nan"),
                   "alarm_bin_fpr": float(alarm[b].mean()) if b.any() else float("nan"),
                   "false_alarm_episodes": n_false,
                   "false_alarm_episodes_per_hour": n_false / hours if hours else float("nan")},
        "separate": {"tail_alarm_bins": int(alarm[(state == "tail").to_numpy()].sum()),
                     "tail_alarm_episodes": int((eps["kind"] == "tail").sum()) if len(eps) else 0,
                     "excluded_alarm_bins": int(alarm[(state == "excluded").to_numpy()].sum()),
                     "excluded_alarm_episodes": int((eps["kind"] == "excluded").sum()) if len(eps) else 0},
        "episodes": {"primary_evaluable": n, "detected": k, "recall": k / n if n else float("nan"),
                     "wilson_low": lo, "wilson_high": hi,
                     "median_delay_s": float(P.loc[P.detected, "delay_s"].median()) if k else float("nan"),
                     "primary_evaluable_later": int((E.primary & E.evaluable_later).sum()) if len(E) else 0,
                     "undetected": P.loc[~P.detected, ["start", "families"]].astype(str).values.tolist() if n else []},
    }
    return summary, E, eps


def per_family(E):
    """Episode recall per attack family (primary, evaluable from onset). A combined episode counts for each family in it."""
    P = E[E.primary & E.evaluable_from_onset]
    rows = []
    for fam in sorted({f for fs in P.families for f in str(fs).split("|")}):
        Q = P[P.families.str.split("|").apply(lambda x: fam in x)]
        k, n = int(Q.detected.sum()), len(Q)
        lo, hi = wilson(k, n)
        rows.append({"family": fam, "episodes": n, "detected": k, "recall": k / n,
                     "wilson_low": lo, "wilson_high": hi, "median_delay_s": Q.loc[Q.detected, "delay_s"].median()})
    return pd.DataFrame(rows)
