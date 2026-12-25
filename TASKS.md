# TASKS.md — ordered work plan

Tick items as they are done. Each phase ends with something the user can see (a file, a plot, a printed table).
Always keep `CLAUDE.md` rules: no leakage, no invented results, explain in Sinhala with English technical terms.

## Timeline to the progress presentation (2 Feb 2027; ~75 % done by 1 Feb) — set 2026-12-25
| Week | Dates | Work | Ends with |
|---|---|---|---|
| 1 | 26 Dec – 1 Jan | Quantile secondary variant (I.1); `src/evaluate.py` (bin metrics, alarm-bin FPR, false-alarm episodes/h, episode recall + Wilson, delay, evaluation states); mrDMD detector on Wednesday as a pre-test check | metrics table for Wednesday |
| 2 | 2 – 8 Jan | Baselines: PCA-SPE, single-level DMD, RF aggregated, RF on PCA (train Tue, validate Wed) | baseline table on Wednesday |
| 3 | 9 – 15 Jan | **M5 freeze** (`results/frozen_config.yaml` + reasons), then Thu/Fri components and held-out evaluation **once** | held-out results table |
| 4 | 16 – 22 Jan | Core ablations (single-level vs mrDMD; level 1 in/out); interpretability (Phase 6) | ablation + dominant-level figures |
| 5 | 23 Jan – 1 Feb | Presentation slides, rehearsal; 1–2 secondary analyses only if time | slides |

Rule: if a week slips, cut secondary analyses, never the freeze-before-test rule.
## Phase 0 — Setup (first session)
- [x] Create a Python virtual environment; install `numpy pandas scipy scikit-learn matplotlib pyyaml pytest pydmd`. (2026-12-06, pinned in `requirements.txt`)
- [x] `git init`, check `.gitignore` keeps raw data and results out of git. (2026-12-06)
- [x] Put the raw Engelen CSVs under `data/raw/` (moved there 2026-12-06). Print row counts and column names for each day.
      (`scripts/check_raw_files.py`: 84 columns in every file, all 12 needed columns present; line counts
      Mon 371,749 · Tue 322,003 · Wed 496,779 · Thu 362,368 · Fri 547,915 — to be re-confirmed by the Phase 1 loader.)
- [x] Add `configs/default.yaml` with every parameter from `CLAUDE.md` §4. Code reads parameters only from this file.
      (2026-12-06; undecided values are `null` and are fixed in Phase 1 / M2.)
- [x] Confirm with the user: raw data path (`data/raw/`), Python 3.12.0, **scripts** as the main workflow (notebooks for viewing only).
      D1 resolved: attempted labels = attack (primary). Final proposal = `docs/RESEARCH_PROPOSAL_Group15_final.pdf`.

## Phase 1 — Data audit and time bins (Objective 1, milestone M1)
- [x] Reproducible loader: parse timestamps (`%d/%m/%Y %I:%M:%S %p`), sort, apply the offset as a config value. (`src/loader.py`)
- [x] **Offset check script** (`scripts/offset_check.py`, 2026-12-06: -5 h confirmed for all 14 attacks; schedule in `configs/attack_schedule.yaml`): for every attack interval on every day, compare the first/last labelled flow time with the
      documented schedule and print a table (day, attack, documented, observed, difference). Save to `results/offset_check.csv`.
- [x] Per-day label counts (incl. `X - Attempted`), negative/invalid durations, NaN/inf, constant and duplicate features.
      Write everything to a **cleaning log** (`results/cleaning_log.md`). (`scripts/cleaning_audit.py`, 2026-12-06)
- [x] Decide: exact duplicate rows (3,141 Thu, 2 Fri) keep or drop. **Keep** (2026-12-06; all Thursday copies are inside
      the 15:04-15:45 scan interval; reasons in cleaning log §2b).
- [x] (Group decision 2026-12-25, DECISIONS I.5: excluded from benign denominator as primary, as labelled as secondary) Thursday Infiltration port scan (73,456 flows from 192.168.10.8, 15:04-15:45) labelled BENIGN —
      evaluation treatment must be fixed before M5 (cleaning log §2a).
- [x] Resolve discrepancy **D1** (attempted-label policy) with the user; implement as a config switch.
- [x] Build 10 s bins (and 60 s) for Monday–Friday with the features in `CLAUDE.md` §4, zero-fill empty bins, mark them.
      (2026-12-06: `src/binning.py`, `scripts/make_bins.py`, `tests/test_binning.py`; summary in `results/bins_summary.csv`.
      Monday 10 s bins cover 08:55:50–17:01:30 = 2,915 bins (8.10 h), 9 empty. Service-port counts still open: chosen
      from Monday fitting data after D2.)
- [x] Reference labels per bin (>= 1 attack flow starting in the bin) and **reference episodes** (gap <= 20 s). Print episode counts per day/attack.
      (2026-12-06: `src/episodes.py`, `scripts/make_episodes.py`, `results/episodes_audit.md`; 186 combined episodes.)
- [x] Audit isolated positive bins outside documented attack intervals; fix the minimum-flow rule for tiny episodes (D3).
      (2026-12-06: minimum 10 flows per combined episode; `results/episodes_audit.md`, `DECISIONS.md` E0.3.)
- [x] Monday: verify coverage, split into fitting and calibration partitions (D2). Fit scaler + PCA (95 %) on fitting only; save them.
      (2026-12-06: boundary 13:00:00 → fitting 1,465 / calibration 1,450 bins at 10 s. Service ports 53, 443, 80, 123
      (>= 1 % of fitting flows). No near-constant feature. 15 features → **k = 8 PCs** at 10 s (95.7 %), k = 7 at 60 s.
      `src/features.py`, `src/pca.py`, `scripts/fit_pca.py`, `tests/test_pca.py`.)
- [x] Decide and record the supervised train/validation boundary from attack schedule and label counts (not validation performance).
      (2026-12-06: train = Tuesday, validation = Wednesday, whole days; `DECISIONS.md` E1. Supervisor: optional
      secondary RF refit on Tue + Wed with frozen settings → group decision 2026-12-25 (DECISIONS I.3): no refit.)
- [x] Show the user: plots of Monday–Friday traffic with attack intervals, and the PCA explained-variance curve.
      (2026-12-06: `scripts/plot_traffic.py` → `results/figures/traffic_overview.png`, `traffic_<day>.png`;
      observations in `DECISIONS.md` F.)

## Phase 2 — Early feasibility check (milestone M2)
- [x] Pick a short period containing a documented DoS episode (Wednesday). (08:42–11:40: slowloris … GoldenEye)
- [x] Run Hankel-DMD and mrDMD on it; plot the level-wise reconstructions. Check run time per window.
      (2026-12-06: `scripts/m2_feasibility.py`; core code `src/hankel.py`, `src/dmd.py`, `src/mrdmd.py`, `src/windows.py`
      with synthetic tests — this also covers most of Phase 3.)
- [x] Write a short feasibility note: do the levels behave sensibly, what is the cost per window, which parameters look workable.
      (`notes/M2_feasibility_note.md`; `DECISIONS.md` G.)
- [x] (Group decision 2026-12-25, DECISIONS I.2) agree D5 (nominal values kept?), our reading of "subsampling factor 4", rank cap = none.

## Phase 3 — Hankel-DMD and mrDMD (Objective 2, milestone M3)
(Done during M2, commit f9f1af0; ticked 2026-12-07 after `pytest`: 37 passed.)
- [x] `hankel.py`: embedding within a window, delay ≈ 20 % of snapshots.
- [x] `dmd.py`: SVD with Gavish–Donoho truncation + rank cap, eigenvalues, modes, amplitudes, reconstruction at the current time.
- [x] `mrdmd.py`: recursive slow-mode removal, level count rule (> 16 snapshots in the deepest segment), contained-window rule.
- [x] **Tests** (`tests/test_mrdmd.py`): synthetic signal = slow sinusoid + fast burst + noise; slow part must land in level 1 and the burst in deeper levels;
      windows never cross partition boundaries; reconstruction error behaves as expected. Cross-check with PyDMD.
- [x] Show the user a plot like "window → level 1, 2, 3, remainder" for a normal and for an attack window.
      (`results/figures/m2_levels.png`)

## Phase 4 — Detector and calibration (Objective 3, milestone M4)
- [x] `scoring.py`: level-wise residuals, energy, `log(1+energy)`, median/MAD normalisation from calibration windows only.
- [x] Primary score = max over levels 2+ and the remainder (record the source); sum aggregation as a secondary option.
- [x] Threshold = 95th percentile on calibration scores; threshold-stability report (early vs late half).
      (2026-12-06: `scripts/compute_components.py`, `scripts/calibrate.py`, `results/m4_calibration.md`; DECISIONS H.)
- [x] (Group decision 2026-12-25, DECISIONS I.1: proposal method primary + quantile normalisation secondary) **MAD normalisation degenerate for level components (L5 decides 98 % of exceedances) — keep or
      documented deviation? (DECISIONS H2). Decide from Monday data only.**
      Note (2026-12-06): Monday morning (fitting) is busier than the afternoon (calibration): median flows per 10 s bin
      50–115 per half hour before 13:00 vs 24–72 after. Check and report whether this shifts calibration scores; do not tune it away.
- [x] Persistence (2 bins) and merging (<= 2 bins) into alarm episodes; detection time rule. (`src/alarms.py`)
- [x] Level-1 ablation switch (included vs excluded). (variant `level1_included` in `calibration_10s.json`)
- [x] Show the user: score time series with threshold and attack intervals for one validation day. (`results/figures/m4_scores.png`)

## Phase 4b — Open questions sent to Dr. Sathsara Dias (advice; not the supervisor)
- [x] Open-questions PDF (Q1–Q11) + email sent 2026-12-07 (`scripts/make_supervisor_pdf.py --to ...`).
- [x] Candidate-feature check on Monday fitting bins (`scripts/check_candidate_features.py`): only `median_dur_us` adds information.
- [x] Sinhala study guide for the group (`results/study/Group15_study_guide_si.pdf`).
- [ ] Commit and push the pending changes (2 unpushed commits + new scripts).
- [x] Reply from Dr. Dias expected 2026-12-20. **No reply from anyone by 2026-12-25**, so the group decided itself (DECISIONS I).
- [x] Decide `median_dur_us` (16th feature): **added 2026-12-25** (DECISIONS B4b). Bins, PCA (k = 9 at 10 s), M2 and M4 re-run; 39 tests pass.
- [x] Q1–Q3 applied 2026-12-25 (quantile primary, I.1b; mrDMD values kept, I.2; no RF refit, I.3). Q5–Q9: decided in DECISIONS I, applied when the evaluation code is written.
- [ ] Q4 ethics: no approval claimed; check university procedure. Q1 deviation, Q10–Q11: decided by the group (I.1b, I.10, I.11); inform the supervisor by email when possible.

- [x] Implement quantile normalisation as the labelled secondary variant (DECISIONS I.1), from Monday calibration only. (2026-12-25: no component dominates, about 19-21 % each; 0.99 false-alarm episodes per hour on calibration)

## Phase 5 — Baselines and evaluation (Objective 4, milestones M5–M6)
- [x] (2026-12-25: `src/baselines.py`, `scripts/baselines.py`, DECISIONS K) Baselines: PCA-subspace SPE, single-level DMD, RF on aggregated features, RF on PCA features (time-blocked validation).
- [x] (2026-12-25: `src/evaluate.py`, `scripts/evaluate_pretest.py`, DECISIONS J) Metrics: bin-level (precision, recall, F1, PR-AUC, ROC-AUC), alarm-bin FPR, false-alarm episodes per eligible benign hour,
      episode recall + Wilson intervals, detection delay. Evaluation states: Active / Post-attack tail / Eligible benign.
- [ ] Seen vs unseen attack families where labels permit.
- [ ] **M5 freeze:** write `results/frozen_config.yaml` + a short record of why each setting was chosen, **before** running Thursday/Friday.
- [ ] Run held-out Thursday–Friday once with the frozen configuration. Report everything, including failures.
- [ ] Core ablations: single-level DMD vs mrDMD; level 1 included vs excluded.

## Phase 6 — Interpretability (Objective 5, milestone M7)
- [ ] Dominant level per eligible alarm bin; share of alarm bins dominated by the remainder.
- [ ] Episode duration vs dominant level; false-alarm episodes compared in the same way. Descriptive only.

## Phase 7 — Secondary analyses (only if time permits, in the priority order of the methodology)
- [ ] 10 s vs 60 s · 30 vs 60 min window · PCA 90/95/99 % · 95th vs 99th percentile · persistence 1/3/6 · max vs sum ·
      attempted-label handling · matched FPR (~5 % and ~1 %).

## Phase 8 — Writing support (milestone M8)
- [ ] Results tables/figures generated by scripts (no manual copying). Export to CSV/PNG for the report.
- [ ] A `REPRODUCE.md` that lists the exact commands, config, data versions and commit used for each reported number.

(The 2026-12-07 timeline was replaced on 2026-12-25 by the timeline at the top of this file.)

## Not now (parked, see `CLAUDE.md` §9)
- UGR'16 secondary validation, CSE-CIC-IDS2018, any additional dataset. Only after the user says the supervisor approved.
