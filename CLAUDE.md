# CLAUDE.md — Project brief for the coding agent

Read this file fully before doing anything. It replaces a long earlier chat that you cannot see.
If something here conflicts with the accepted proposal (`docs/RESEARCH_PROPOSAL_Group15_final.pdf`, the final submitted version,
`docs/03_methodology.tex`), the proposal wins. Tell the user about the conflict instead of silently choosing.

---

## 0. How to work with the user

- The user writes **Singlish** (Sinhala in English letters). **Reply in Sinhala script, keeping technical terms in English.**
- Keep explanations simple, with a real-world example when a concept is new. They are not experts in DMD.
- They use **Windows 11 + PowerShell + VS Code**, Python 3.12, and are a beginner at the command line.
  Give exact commands, one step at a time, and say what the output should look like.
- Do not ask them to re-explain the research. Everything needed is here. Ask only when a real decision is missing.
- Never invent results, citations, DOIs or numbers. If something is unverified, say so. Negative or partial
  results are acceptable and must be reported honestly. Do not promise that PCA + mrDMD beats baselines.
- Do not edit the proposal (`docs/`) or its scope. Changes to scope need the supervisor.

## 1. The project in one paragraph

Group 15 (S.V. Uduwana, T.M.M.G.I.U. Thennakoon; supervisor Mr. S.J.M.D.P. Samarakoon, AIDICA Lab, Uva Wellassa
University, module IIT 474-6) investigates whether **PCA + Hankel-based multi-resolution Dynamic Mode Decomposition
(mrDMD)** can detect network intrusions and give a **temporal interpretation** (which mrDMD level raised the alarm).
It is an **offline experimental study on regenerated CIC-IDS2017 flow data** (Engelen et al., 2021). The proposal
was accepted. The plan runs September 2026 to June 2027 (10 months). The work is now starting at implementation.

Idea in plain words: normal traffic has slow background rhythms (office hours, steady downloads). mrDMD splits a
traffic window into levels from slow to fast. Level 1 is treated as the local background and removed. What is left
at deeper levels plus the unexplained remainder is scored. A sudden attack burst should leave large residual
energy at some level.

## 2. Scope

**In scope (core, do first):** Objectives 1–5 below, the two core ablations, the four baselines.
**Secondary (only if time permits, in the priority order listed under "Secondary analyses" in the Objective 4 section of `docs/03_methodology.tex`):**
10 s vs 60 s bins, 30 vs 60 min window, PCA 90/95/99 %, 95th vs 99th percentile threshold, persistence 1/3/6,
max vs sum aggregation, attempted-label handling, matched-FPR comparison.
**Out of scope (do NOT implement unless the user says the supervisor approved it):**
real-time deployment, payload inspection, deep learning, rule-based monitor for near-constant features,
mode-signature similarity / permutation / negative-control analyses, Random Forest with trailing-window temporal
features, 120-minute window, expanding causal-window analysis, **any additional dataset** (see §9).

### Objectives
1. Clean regenerated CIC-IDS2017, build 10-second time bins (60 s for sensitivity), reduce with PCA.
2. Implement Hankel-DMD and mrDMD (including an early feasibility check on a documented DoS episode).
3. Build a residual-based anomaly detector calibrated on Monday benign traffic.
4. Evaluate on chronological splits against baselines: bin-level and attack-episode-level metrics.
5. Descriptive temporal interpretability: which level dominated each alarm.

## 3. Data

- Dataset: **Engelen et al. (2021) regenerated CIC-IDS2017**, files `Monday-WorkingHours.csv` ... `Friday-WorkingHours.csv`
  (from `dataset.zip`). On the user's machine the raw CSVs are in `D:\dataset\research_group15\data\raw\`
  (moved there on 2026-12-06). Raw data is never committed to git (see `.gitignore`) and is not redistributed.
- Original attack schedule: CIC-IDS2017 page (Sharafaldin et al., 2018). Monday = benign only.
- Used columns: `Src IP, Dst IP, Dst Port, Timestamp, Label, Flow Duration, Total Fwd Packet, Total Bwd packets,
  Total Length of Fwd Packet, Total Length of Bwd Packet, SYN Flag Count, RST Flag Count`
  (note the exact spellings; they differ from the original CIC files).
- **Timestamp format:** `dd/mm/YYYY hh:mm:ss AM/PM` (`"%d/%m/%Y %I:%M:%S %p"`).
- **Timestamp offset:** the regenerated timestamps are **+5 h** versus the documented attack schedule
  (example: FTP-Patator documented 09:20–10:20 appears at 14:20–15:20). The existing script shifts by `-5` h.
  The proposal says to **re-verify this for every attack interval on every day** and record the evidence in the
  cleaning log. The user already compared attacks by eye; make it a reproducible check.
- **Rows are not time-ordered.** Sort by timestamp.
- Some `Flow Duration` values are negative (seen on Friday). Clip at 0 and log the count.
- Labels include `X - Attempted` variants (no payload). **See discrepancy D1 in §8.**
- Earlier inspection noted label quirks (for example: no PortScan label on Thursday). Verify with a per-day
  `Label.value_counts()` and record it in the cleaning log.
- Existing helper: `scripts/make_time_bins_engelen.py` (usage: `python make_time_bins_engelen.py Tuesday-WorkingHours.csv 10s`).
  It builds per-bin features (`flows, fwd_pkts, bwd_pkts, fwd_bytes, bwd_bytes, mean_dur_us, syn_count, rst_count,
  uniq_src_ip, uniq_dst_ip, uniq_dst_port`) plus `attack_frac, attempted_frac, label_any, label_majority`,
  zero-fills empty bins, and plots. Treat it as a prototype: refactor it into `src/` with tests.

## 4. Method specification (follow `docs/03_methodology.tex`; summary only)

**Preprocessing (Objective 1)**
- Bins: 10 s primary, 60 s secondary. Empty bins zero-filled for regular sampling, excluded from primary detection metrics.
- Features: flow count, packet and byte totals, duration summaries, TCP flag counts, distinct src/dst IPs,
  distinct dst ports, selected service-port counts. Heavy-tailed counts may use `log(1 + x)`.
- Monday split chronologically into **fitting** and **calibration** partitions (about 4 h each, subject to verified coverage).
  Scaler + PCA fitted **only on Monday fitting**. Calibration partition used only for score normalisation and thresholds.
- PCA keeps **95 %** explained variance (90/99 % secondary). Freeze before held-out testing.
- Primary positive bin label: at least one attack-labelled flow **starting** in the bin. Very small reference episodes
  (minimum flow count fixed after label audit) are reported separately and excluded from primary episode recall.

**Decomposition (Objective 2)**
- Hankel embedding inside each analysis window; delay ≈ **20 %** of the window snapshots (10 % secondary).
- Analysis window: **60 min at 10 s = 360 snapshots** (30 min secondary; 60 min at 60 s secondary).
- mrDMD levels: every deepest-level segment must have **more than 16 snapshots**, so 360 snapshots allow at most
  **5 levels**, 180 allow 4, and 60 allow only 2.
- Slow-mode screening: slow if frequency < one quarter of the highest frequency resolvable at that level
  (threshold π/4 rad per snapshot), subsampling factor 4 (nominal setting, to be examined, not assumed).
- Rank: Gavish–Donoho singular-value threshold plus a documented computational rank cap.
- mrDMD is fitted **independently per eligible window** (no fixed modal basis extrapolated across days).
  Current observation = last block of rows of the last Hankel column. This is **in-sample reconstruction, not forecasting**.
- **Contained-window rule:** every window lies fully inside its assigned partition. No borrowing across partitions or days.
  Incomplete day-start and partition-start windows are excluded from primary scoring.
- Implementation: PyDMD may be used for checking; the proposal says DMD/mrDMD components are implemented and
  checked with PyDMD. Validate any implementation on synthetic signals with known slow/fast components first.

**Scoring (Objective 3)**
- Level 1 = local background, excluded from the primary score (ablation: include it).
- Background-removed signal = observation − level-1 reconstruction at the current time.
- Scored components: levels 2…L, plus the **unresolved remainder** (observation minus all levels incl. level 1).
  The remainder is a separate category, not a level.
- Energy per component = sum of squares / number of retained PCs; use `log(1 + energy)`.
- Robust normalisation per component, from **Monday calibration** windows: `(x − median) / (1.4826 · MAD + eps)`.
  **DEVIATION 2026-12-25 (DECISIONS I.1b):** primary = quantile normalisation (empirical CDF over Monday calibration);
  the MAD formula above is the secondary 'as proposed' variant (MAD is ~0 for levels, so L5 dominated 98 % of exceedances).
- Primary score of a bin = **max** normalised component score (record which one). Sum aggregation is secondary.
- Threshold = **95th percentile** of calibration scores (99th secondary). Report threshold stability across the
  earlier vs later half of calibration scores. Report instability, do not hide it.
- Alarm: **2 consecutive** above-threshold eligible bins confirm an alarm; confirmed runs separated by ≤ **2 bins** are merged.
  Detection time = end of the bin that completes persistence. Persistence 1/3/6 secondary.

**Evaluation (Objective 4)**
- Chronological design only (no random bin splits). Monday = fitting + calibration; supervised training/validation
  use designated pre-test data; **Thursday and Friday are held-out test**. Fix the train/validation boundary from the
  attack schedule and label counts **before** looking at validation performance.
  RESOLVED 2026-12-06: supervised train = **Tuesday**, validation = **Wednesday** (whole days; DECISIONS.md E1).
- Baselines: **RF on aggregated features, RF on PCA features, PCA-subspace SPE, single-level DMD.**
  RF: `class_weight="balanced"` primary (unweighted secondary), time-blocked validation, class weights from training data only.
- Reference attack episodes: group attack flows by start timestamp with gaps ≤ **20 s**, then map to bins.
  Combine temporally overlapping episodes for primary episode-level evaluation.
- Metrics: precision, recall, F1, PR-AUC, ROC-AUC (where defined); raw exceedance rate, alarm-bin FPR after persistence,
  **false-alarm episodes per eligible benign hour**; episode recall with **Wilson intervals (descriptive only)**;
  detection delay (onset → end of first confirmed alarm bin; median over detected episodes).
- Evaluation states by priority: Active attack > Post-attack tail (length = window) > Eligible benign.
  Tails are excluded from the benign false-alarm denominator and reported separately.
- Core ablations: **single-level DMD vs mrDMD**, and **level 1 included vs excluded**.
- Where labels permit, report seen-family and unseen-family performance separately. No claim of generalisation.

**Interpretability (Objective 5)**
- For each eligible alarm bin, record the level with the largest normalised score; the unresolved remainder is its own category.
  Report how often the remainder dominates. Compare episode durations vs dominant levels and false-alarm episodes
  descriptively. Never present level attribution as causal.

## 5. Suggested repository layout

```
docs/        proposal PDF, methodology/plan tex (read-only reference)
scripts/     prototype scripts from the earlier chat
src/         binning.py, features.py, pca.py, hankel.py, dmd.py, mrdmd.py, scoring.py, baselines.py, episodes.py, evaluate.py
tests/       pytest: synthetic-signal tests for DMD/mrDMD, leakage tests for windows/partitions
configs/     one YAML with every parameter above (single source of truth; freeze a copy before held-out testing)
data/raw/    (git-ignored) original CSVs        data/bins/ (git-ignored) derived time series
results/     (git-ignored) metrics, figures, logs
notebooks/   exploration only, never the only copy of logic
```

Conventions: fixed random seeds; every run writes its config + git commit + counts to `results/`; a **cleaning log** and a
**frozen-configuration record** are required deliverables (milestones M1, M5). Keep code readable: the group members
must be able to explain every step.

## 6. Milestones (from the accepted plan; Month 1 = Sep 2026)

M1 Nov 2026 data audited, split boundaries fixed, PCA fitted · M2 Dec 2026 early mrDMD feasibility check on a DoS episode ·
M3 Jan 2027 Hankel-DMD + mrDMD implemented · M4 Feb 2027 detector calibrated on Monday · M5 Mar 2027 all settings frozen before
Thu–Fri testing · M6 Apr 2027 held-out evaluation, baselines, core ablations · M7 May 2027 interpretability + secondary analyses ·
M8 Jun 2027 final report and presentation. Responsibilities (proposed, to be confirmed): Uduwana leads Objectives 1–2,
Thennakoon leads Objectives 3–4, both do the literature review, Objective 5, report.

## 7. Leakage rules (strict)

Scaler/PCA fit on Monday fitting only. Thresholds and normalisation from Monday calibration only. Class weights and model
selection from training/validation only. Settings frozen **before** touching Thursday/Friday. Windows contained in their partition.
Never tune on the held-out test days.

## 8. Known discrepancies and open points (resolve with the user)

- **D1 — attempted labels. RESOLVED 2026-12-06:** user confirmed the proposal policy. Config `labels.attempted_as_attack: true`
  (primary); `false` only as the secondary analysis. The prototype script did the opposite; the new loader must follow the config.
  **Checked against the paper (2026-12-06, `wtmc2021_Engelen_Troubleshooting.pdf`):** Engelen et al. introduce `X - Attempted`
  "to decouple intent from effect", argue that labelling them as attacks is inappropriate for a flow-based NIDS that judges
  each flow in isolation, and in their own RF benchmark **assign all Attempted flows to BENIGN**; their conclusion leaves the
  right practice to future research. So the paper is the source of the label, **not** support for treating it as attack.
  The proposal's wording cites them next to the attack policy: raise this with the supervisor; the report must justify the
  primary choice on its own grounds (bin-level detector sees aggregated campaign traffic, not isolated flows) and keep the
  `false` secondary analysis. Paper's Table I lists 447,362 Attempted flows, but **our files contain only 9,144 Attempted
  flows vs 433,977 attack flows** (label counts, 2026-12-06; total 2,100,814 rows vs ~2.7M in the paper's table), so our
  `dataset.zip` release differs from the paper's Table I and the D1 choice affects few flows. Do not quote Table I as our counts.
- **Attack time frames.** Engelen et al. state that the time frames on the CIC dataset page are not precise and that they tuned
  them; their tuned frames are in the extended documentation (their ref. [10], `downloads.distrinet-research.be/WTMC2021`).
  Use that as a second reference in the Phase 1 offset check. They also report that the **DoS Hulk** tool was misimplemented
  (connections closed instead of kept alive) — keep this in mind when choosing the M2 DoS episode.
- **D2 — Monday coverage. RESOLVED 2026-12-06:** Monday 10 s bins cover 08:55:50–17:01:30 (8.10 h). Boundary 13:00:00
  (nearest full hour to the midpoint, chosen from coverage only): fitting 1,465 bins, calibration 1,450 bins. Config `monday_split.boundary`.
- **D3 — thresholds for tiny episodes. RESOLVED 2026-12-06:** `evaluation.min_flows_per_episode: 10` (combined episodes);
  98 primary episodes (Tue 3, Wed 10, Thu 3, Fri 82), 88 small ones reported separately. Reasons in `DECISIONS.md` E0.3.
- **D4 — ethics.** The proposal states that no ethics determination has been made and no approval is claimed. The group
  still needs the supervisor's answer. Do not claim approval anywhere.
- **D5 — mrDMD parameters** (π/4 threshold, subsampling 4, delay 20 %) are nominal; justify with the feasibility check (M2), not by assumption.

## 9. Parked ideas — do NOT implement without explicit approval

The panel suggested considering a real-traffic dataset because CIC-IDS2017 benign traffic is synthetic (generated from
user profiles; the attacks use real tools in a testbed). The supervisor was asked; **no decision yet.** The group's current
plan is to stay on CIC-IDS2017 and describe this as a limitation. Findings gathered, for later:
- **CSE-CIC-IDS2018 rejected.** Also synthetic benign traffic; the Processed CSVs (AWS, `ca-central-1`) have 12-hour timestamps
  without AM/PM, some 1970 timestamps, 6–7 files with exactly 1,048,575 rows (possible truncation), no IP columns, and every file
  contains attacks (no benign-only day).
- **UGR'16 (real ISP traffic) is the candidate for a possible secondary validation** (only after core results and supervisor
  approval). Official site `nesg.ugr.es/nesg-ugr16`; ready-made 1-minute feature data from `github.com/josecamachop/UGR16_FeatureData`
  (GPL-3.0; 134 features per minute; attack-count labels). Findings: use **variant v2** (March–May calibration; v1 includes a
  contaminated June); calibration block 2016-04-06 → 05-31 (~55 days, contiguous); test 2016-07-28 → 08-26 (30 days, no gaps);
  treat `blacklist` as background noise, not attack; test labels are imperfect (paper: Camacho et al., arXiv:2305.19770);
  v3/v4 have many gaps (not suited to Hankel windows). Resolution is 1 minute, so a 360-snapshot window would be 6 hours.

## 10. Citation notes

Cite Engelen et al. (2021) for the regenerated data, Sharafaldin et al. (2018) for the original dataset, Kutz, Fu and Brunton
(2016) for mrDMD, Gavish and Donoho (2014) for the rank threshold. The proposal's reference list is the source for the rest.
Goldschmidt and Chudá's survey (2025) reports CIC-IDS2017 as the most popular dataset in recent studies (journal details to
be confirmed before citing). Do not add references you cannot verify.

## 11. First session

Open `TASKS.md` and start at **Phase 0**. Summarise in Sinhala what you understood from this file in five lines, list anything
you could not find, then proceed.
