# Decision log — what we did and why

For writing the final report (Chapter: Methodology / Implementation, and Limitations).
One entry per decision. Each entry says **what** was decided, **why**, the **evidence** (a file that a script
regenerates), and the **source**: *Proposal* (stated in `docs/RESEARCH_PROPOSAL_Group15_final.pdf`) or
*Our choice* (not stated in the proposal; must be justified in the report).
All numbers below come from the scripts named; rerun them to reproduce. Parameters live in `configs/default.yaml`.

---

## A. Data and cleaning

### A1. Dataset version
- **What:** Regenerated CIC-IDS2017 by Engelen et al. (2021), files `Monday..Friday-WorkingHours.csv`, 84 columns each,
  2,100,814 flows in total.
- **Why:** Proposal. Engelen et al. fixed flow-construction and labelling errors of the original CIC-IDS2017.
- **Note for the report:** our release contains 9,144 `Attempted` flows and 433,977 attack flows, which differs from
  Table I of the paper (447,362 Attempted, ~2.7 M rows). Report our own counts, not Table I.
- **Evidence:** `results/cleaning_log.md` §1–2 (`scripts/cleaning_audit.py`). **Source:** Proposal.

### A2. Timestamp shift of −5 hours
- **What:** All timestamps are shifted by −5 h before any analysis.
- **Why:** With −5 h, 100 % of the flows of all 14 documented attacks fall inside Engelen et al.'s tuned attack windows;
  −5 h is the only whole-hour shift that is best for every attack (tested −12 … +12).
- **Evidence:** `results/offset_check.csv`, cleaning log §7 (`scripts/offset_check.py`). Schedules: `configs/attack_schedule.yaml`.
- **Source:** Proposal (asks for re-verification per attack and day); the check itself is ours.

### A3. Sorting
- **What:** Flows are sorted by timestamp after loading. **Why:** rows in the raw files are not in time order.
- **Source:** Our choice (necessary step).

### A4. Columns used (12 of 84)
- **What:** `Src IP, Dst IP, Dst Port, Timestamp, Label, Flow Duration, Total Fwd Packet, Total Bwd packets,
  Total Length of Fwd Packet, Total Length of Bwd Packet, SYN Flag Count, RST Flag Count`.
- **Why:** They give exactly the per-bin features listed in the proposal (flow count, packet/byte totals, duration,
  TCP flags, distinct IPs/ports, service-port counts). Most other columns are per-flow rates or statistics that do not
  aggregate meaningfully into bins.
- **Source:** Proposal (feature list); column mapping is ours.

### A5. Missing / infinite values
- **What:** No treatment needed. **Why:** NaN and inf occur only in `Flow Bytes/s`, `Flow Packets/s` and `Flow IAT *`,
  none of which we use. **Evidence:** cleaning log §3. **Source:** audit result.

### A6. Negative Flow Duration → 0
- **What:** Clip at 0. **Why:** 31 Friday flows have negative durations (min −13 µs), physically impossible.
- **Evidence:** cleaning log §4. **Source:** Our choice (counted and logged).

### A7. Exact duplicate rows are kept
- **What:** Keep all 3,141 (Thursday) + 2 (Friday) duplicate rows.
- **Why:** (1) two identical rows can be two real flows summarised identically (a port scan sends many near-identical
  probes); (2) Thursday is a held-out test day and is changed as little as possible. All Thursday copies come from
  192.168.10.8 inside the 15:04–15:45 scan interval (3.0 % of the 104,523 rows there).
- **Evidence:** cleaning log §2b. **Decided:** group, 2026-12-06. **Source:** Our choice.

### A8. Known label problem — Thursday Infiltration port scan labelled BENIGN (DECIDED 2026-12-25, see I.5)
- **What:** 73,456 flows from 192.168.10.8 on Thursday 15:04–15:45 (to 411 IPs, 1,106 ports) are labelled BENIGN although
  the CIC page documents a port scan from this host at that time. Labels are **not** changed.
- **Open:** evaluation treatment must be agreed with the supervisor **before** M5, without looking at detector scores.
- **Evidence:** cleaning log §2a. **For the report:** Limitations / label quality.

### A9. Attempted labels count as attacks (D1)
- **What:** `X - Attempted` flows count as attack in the primary analysis; excluding them is a secondary analysis.
- **Why:** Proposal policy, confirmed by the group 2026-12-06. A bin-level detector sees the aggregated campaign traffic,
  in which failed attempts are part of the attack.
- **Caution for the report:** Engelen et al. introduced the label "to decouple intent from effect" and treat Attempted as
  BENIGN in their own benchmark. Cite them as the source of the label, not as support for our policy. Raise with supervisor.
- **Source:** Proposal.

---

## B. Time bins

### B1. Bin size and assignment
- **What:** 10 s bins (primary), 60 s (secondary). A flow belongs to the bin in which it **starts**.
- **Why:** Proposal. Bin start times are aligned to whole 10 s / 60 s marks. Reasons to give in the report:
  (1) flows arrive at irregular times; DMD needs a regularly sampled series, which binning gives;
  (2) 10 s is a middle ground: on Monday fitting bins the median bin has 81 flows (enough to show a pattern), while
  short attack bursts still stand out (e.g. a Wednesday Hulk episode lasts 4 s, 11:07:17–11:07:21) and alarms are
  not delayed by long bins; (3) a 60-min analysis window has 360 snapshots at 10 s but only 60 at 60 s, so 10 s
  leaves room for more mrDMD levels. 10 s vs 60 s is compared as a secondary analysis.
- **Evidence:** `results/bins_summary.csv` (`scripts/make_bins.py`). Every flow and attack flow is kept (checked in the script).

### B2. Empty bins
- **What:** Bins with no flows are zero-filled and marked `is_empty = 1`.
- **Why:** DMD needs regular sampling (proposal); empty bins are excluded from primary detection metrics (proposal).
- **Result:** 10 s empty bins — Mon 9, Tue 11, Wed 23, Thu 37, Fri 30. **Source:** Proposal.

### B3. Positive bin label
- **What:** A bin is positive if ≥ 1 attack-labelled flow starts in it. **Source:** Proposal.
- **Result (10 s):** positive bins — Mon 0, Tue 736, Wed 358, Thu 403, Fri 711.

### B4. Per-bin features (15; 16 since 2026-12-25, see B4b)
- **What:** `flows, fwd_pkts, bwd_pkts, fwd_bytes, bwd_bytes, mean_dur_us, syn_count, rst_count, uniq_src_ip,
  uniq_dst_ip, uniq_dst_port` + flow counts to service ports `port_53, port_443, port_80, port_123`.
- **Source:** Proposal (feature types); exact list is ours, taken from the earlier prototype.

### B4b. 16th feature `median_dur_us` added (2026-12-25, group decision)
- **What:** the median Flow Duration of the flows starting in the bin, next to the existing mean (`mean_dur_us`).
- **Why:** the proposal asks for "flow-duration summaries" (plural), so this is not a scope change. The mean is pulled
  up by a few long flows; the median shows the typical flow. In the candidate check (`scripts/check_candidate_features.py`,
  `results/candidate_features_check.txt`, 2026-12-07), run on **Monday fitting bins only**, it was the only candidate with
  new information. Its largest |correlation| with the other 15 features was 0.42; FIN/PSH/ACK counts were 0.91–0.97 and
  max duration 0.72, so those were not added. It loads mainly on PC3 (0.71).
- **When:** before any metric on attack data was computed. No label and no attack day was used to choose it.
- **Effect (everything re-run on 2026-12-25 with `make_bins`, `fit_pca`, `compute_components`, `calibrate` and
  `m2_feasibility`):** k at 10 s went from 8 PCs (95.7 %) to 9 PCs (96.5 %); 60 s stayed at 7. Eligible bins are
  unchanged. Numbers written before this date in C5, G2, H2, H3 and I.1 refer to 15 features. The current values are:

  | Quantity (10 s, Monday) | 15 features (old) | 16 features (current) |
  |---|---|---|
  | PCA k (cumulative variance) | 8 (95.7 %) | 9 (96.5 %) |
  | M2: median time per window | 2.2 ms | 2.3 ms |
  | M2: slow modes that are real (per level) | 54–86 % | 53–85 % |
  | Quantile (primary): p95 threshold; late/early | 0.989; 0.99 | 0.989; 0.99 |
  | Quantile: calibration alarm episodes per hour | 0.99 (3) | 1.33 (4) |
  | Quantile: fitting alarm episodes per hour | 0.33 (1) | 0.33 (1) |
  | Quantile: share above threshold L2/L3/L4/L5/rem | 21/21/21/19/19 % | 21/21/19/19/21 % |
  | MAD (secondary): p95 threshold; late/early | 4.885e4; 1.25 | 2.642e4; 0.87 |
  | MAD: calibration / fitting alarm episodes per hour | 2.32 / 2.28 | 1.66 / 0.98 |
  | MAD: share of L5 among bins above threshold | 98.2 % | 83.6 % (L2 16.4 %, others 0 %) |

  The conclusion of H2 is unchanged: with MAD one component still decides most exceedances, and the remainder decides
  none.
- **Evidence:** `results/pca_10s_loadings.csv`, `results/m4_calibration.md`, `results/m2_feasibility.md`.

### B5. Service ports: 53, 443, 80, 123
- **What:** Every destination port carrying ≥ 1 % of the Monday **fitting** flows.
- **Why:** The proposal asks for "selected service-port counts" without naming them. Choosing them from Monday fitting
  data only avoids picking ports because attacks used them (leakage). Shares: 53 = 53.2 %, 443 = 33.1 %, 80 = 9.2 %,
  123 = 2.1 %; next is 137 with 0.46 %.
- **Limitation:** attacks on unlisted ports (FTP 21, SSH 22) have no own port column; they can still show through the
  other features (flows, SYN, RST, distinct ports).
- **Evidence:** `results/pca_run.txt` (`scripts/fit_pca.py` recomputes the rule and stops if the config differs).
- **Source:** Our choice (the 1 % threshold).

---

## C. Monday split and PCA

### C1. Monday fitting / calibration boundary at 13:00 (D2)
- **What:** Monday 10 s bins cover 08:55:50–17:01:30 (8.10 h). Fitting = bins before 13:00:00 (1,465 bins, ~4.07 h);
  calibration = from 13:00:00 (1,450 bins, ~4.03 h).
- **Why:** Proposal asks for ~4 h + ~4 h subject to coverage. 13:00 is the full hour nearest the midpoint (12:58:40).
  Chosen from coverage only, before any detector exists.
- **Evidence:** `results/bins_summary.csv`, `results/pca_run.txt`. **Source:** Proposal (approx. split); exact boundary is ours.

### C2. Near-constant features
- **What:** A feature would be dropped if its standard deviation after log1p on Monday fitting bins were < 0.01.
  None is dropped (smallest: `uniq_src_ip`, 0.29).
- **Source:** Proposal (tolerance fixed on Monday fitting data); value 0.01 is our choice.

### C3. Transform and scaling
- **What:** `log(1 + x)` on every feature, then standardisation (mean 0, sd 1), both fitted on Monday fitting bins only.
- **Why:** counts and byte totals are heavy-tailed (proposal allows log1p); PCA needs comparable scales. **Source:** Proposal.

### C4. Empty bins left out of the PCA fit
- **What:** 3 empty Monday fitting bins are excluded from the scaler/PCA fit but are still projected later.
- **Why:** a zero-filled bin is a gap marker, not observed traffic. **Source:** Our choice.

### C5. PCA keeps 95 % explained variance
- **What:** Smallest number of components reaching 95 %. **Result (15 features):** 10 s → k = 8 (95.7 %); 60 s → k = 7 (96.5 %). **Since 2026-12-25 (16 features, B4b): 10 s → k = 9 (96.5 %); 60 s → k = 7 (95.0 %).**
  PC1 alone explains 58 % at 10 s and loads almost equally on the volume features (flows, packets, bytes, SYN, port 53/443):
  it is an overall "traffic volume" component.
- **Evidence:** `results/figures/pca_explained_variance.png`, `results/pca_10s_variance.csv`, `results/pca_10s_loadings.csv`.
- **Source:** Proposal.

### C6. Observation to check later: Monday morning busier than afternoon
- **What:** Median flows per 10 s bin, per half hour: 50–115 before 13:00, 24–72 after.
- **Why it matters:** PCA learns from the morning; thresholds come from the afternoon. Check in M4 whether calibration
  scores shift because of this, and report it. Do not tune it away. **Source:** observation.

---

## E0. Reference episodes

### E0.1 Episode rule
- **What:** Attack flows of one family (Attempted included, D1), sorted by start time; a gap > 20 s starts a new
  episode. Episodes of different families that overlap in time are combined for the primary episode-level evaluation.
- **Result:** 187 family episodes → 186 combined (only one overlap: Bot + PortScan, Friday 12:37:32–12:38:00).
  Combined per day: Tue 6, Wed 24, Thu 39, Fri 117.
- **Evidence:** `results/episodes_audit.md`, `results/episodes_family.csv`, `results/episodes_combined.csv`
  (`scripts/make_episodes.py`, `src/episodes.py`). **Source:** Proposal.

### E0.2 Observations from the episode audit (for Results / Limitations)
- **Bot (Friday) is periodic:** after 10:53 it sends a burst of ~21 flows every ~100 s until 12:59, so the 20 s gap rule
  turns one Bot campaign into **102 episodes**. Any pooled Friday episode recall is dominated by Bot; report per family too.
- **Single-flow families:** Heartbleed = 11 episodes of 1 flow each; Infiltration = 30 episodes, 27 of them single flows.
- Size distribution of the 186 combined episodes: 68 with 1 flow, 11 with 2–4, 9 with 5–9, 1 with 10–19, 97 with ≥ 20.

### E0.3 Minimum 10 flows for a primary episode (D3)
- **What:** A combined episode with fewer than 10 attack flows is a *small episode*: it is reported in a separate table
  and excluded from primary episode recall (not deleted).
- **Result:** 98 primary episodes (Tue 3, Wed 10, Thu 3, Fri 82 — of which Bot 74), 88 small. No primary episode remains
  for Heartbleed (11 single-flow episodes) or Web Attack - Sql Injection (3 episodes, max 6 flows).
- **Why:** (1) episode sizes form two groups with a natural gap: 88 episodes have 1–9 flows, 97 have ≥ 20, only 1 has
  10–19, so any threshold from 10 to 20 gives the same split except one episode; (2) on Monday fitting bins the median
  bin has 81 flows and the normal change from one 10 s bin to the next is a median of 53 flows, so an episode of fewer
  than 10 flows is lost in normal variation for a traffic-volume detector.
- **Fixed:** 2026-12-06, from labels and Monday benign statistics only, before any detector was built.
- **Source:** Proposal (rule exists, value fixed after label audit); value 10 is our choice. **Decided:** group.

---

## E1. Supervised train / validation split (RF baselines)

### E1.1 Train = Tuesday, validation = Wednesday (whole days)
- **What:** RF baselines are trained on Tuesday and their settings (hyperparameters, alarm threshold) are chosen on
  Wednesday. Monday is used only by the unsupervised detectors (fitting + calibration). Thursday/Friday stay held out.
- **Candidates compared** (counts from `results/episodes_combined.csv` and `results/bins_summary.csv`, 10 s bins;
  "evaluable" = the episode starts ≥ 60 min after the first bin of its partition, contained-window rule):

  | Option | Train | Validation | Primary episodes in validation | Evaluable from onset |
  |---|---|---|---|---|
  | 1 (chosen) | Tuesday | Wednesday | 10 (358 positive bins) | 10 |
  | 2 | Wednesday | Tuesday | 3 (736 positive bins) | 2 (FTP starts 09:19:20, data from 08:53:40) |
  | 3 | Tuesday + Wednesday before 10:40 | Wednesday from 10:40 | 5 (139 positive bins) | 0 (all end by 11:19:49, before 11:40) |

- **Why:** (1) most validation episodes, and all of them evaluable by the 60-min-window detector (first Wednesday primary
  episode starts 09:48:46, Wednesday bins start 08:42:40); (2) whole days, no cut inside a day; (3) training (brute force)
  and validation (DoS) families differ, like the held-out days, where most families are new to the RF.
- **Fixed:** 2026-12-06, from attack schedule and label counts only; no model has been trained.
- **Source:** Proposal (rule: schedule + label counts, no random bin split); the choice of days is ours. **Decided:** group.

### E1.2 Known limitation: the RF never sees DoS in training
- Tuesday contains only FTP-Patator and SSH-Patator (3 primary episodes, 736 positive bins). The RF therefore meets DoS,
  web attacks, Bot, PortScan, DDoS and Infiltration for the first time at validation or test.
- Context for the report: the unsupervised mrDMD detector sees no attack at all before testing, so the RF is not
  disadvantaged relative to it. Thursday/Friday results are reported separately for families seen and unseen in RF
  training (proposal: seen vs unseen analysis).
- **Decided 2026-12-25 (group, I.3):** no secondary refit on Tuesday + Wednesday. The proposal says class weights come
  from training data only, and a refit would need an extra deviation. The primary result is Tuesday-only, and the
  limitation is reported.

---

## F. Observations from the traffic plots (descriptive, not used to choose any setting)
- **Figures:** `results/figures/traffic_overview.png`, `traffic_<day>.png` (`scripts/plot_traffic.py`), 10 s bins, log scale.
- Large-volume attacks stand far above normal traffic: Wednesday DoS Hulk (up to 3,166 flows in one bin; normal
  Wednesday median 43), Friday PortScan and DDoS.
- Low-volume attacks sit inside normal variation in the total flow count: Tuesday FTP/SSH-Patator and Thursday web
  attacks, Friday Bot (median attack flows per positive bin: FTP 10, SSH 9, web brute force 6, XSS 6, Bot 4). Whether other features (SYN, RST, distinct ports) or deeper mrDMD
  levels reveal them is a question for the results, not something to tune.
- Thursday 15:04–15:45 (scan labelled BENIGN, A8) is visibly busier than the surrounding hours.

---

## G. mrDMD implementation and M2 feasibility check (D5)

### G1. Implementation choices (our choices; the proposal does not fix these details)
- **Subsampling:** each segment is subsampled to about 16 points (step = segment length // 16), samples aligned to
  the newest snapshot. Our reading of the proposal's "subsampling factor of four": sampling at 4 × Nyquist =
  8 samples per cycle at the π/4 threshold, as in Kutz et al. (2016). 16 points = the "> 16 snapshots" level rule.
  **Confirm with supervisor.** (`configs/default.yaml` → `mrdmd.subsampled_snapshots`.)
- **Delays:** 20 % of the points fitted in the segment, at least 2 and at most half of them.
- **Amplitudes:** least squares over all Hankel columns (not only the first), because the score is read at the end.
- **Current-time scoring:** only the newest segment of each level is fitted (gives exactly the same current values
  as the full decomposition — tested).
- **Checks:** synthetic tests and a PyDMD eigenvalue cross-check, `tests/test_mrdmd.py`.

### G2. M2 feasibility result
- **What:** Wednesday 08:42–11:40 (DoS episodes) + Monday calibration as benign reference; decomposition behaviour
  and run time only, no thresholds or metrics.
- **Result:** tractable (median 2.2 ms per window); all levels populated; most current-bin energy is in the remainder;
  slow modes are mostly decaying trends (affects how level attribution is worded); L3/L4/L5 respond to some DoS
  episodes but also rise outside episodes. Details: `notes/M2_feasibility_note.md`, `results/m2_feasibility.md`.
- **Proposed (to agree):** keep nominal D5 values; no extra rank cap. **Source:** Proposal (check required); choices ours.

---

## H. M4 scoring, calibration and alarms

### H1. Implemented as in the proposal
- Scored components L2–L5 + remainder (L1 added only in the ablation); energy = sum of squares / 8 PCs, log(1 + ·);
  median/MAD from eligible Monday calibration bins (1,086 bins, 13:59:50–17:01:30); score = max (sum secondary);
  threshold p95 (p99 secondary) of calibration scores; persistence 2, merge gap 2.
- **Eligible bin (our definition):** complete contained 60-min window and the bin itself not empty.
- **Alarm bins are causal (our choice):** a bin is an alarm bin only when it completes the persistence run; the first
  bin of a run is not counted as alarmed. Detection time = end of that bin.
- Code: `src/scoring.py`, `src/alarms.py`, `scripts/compute_components.py` (Mon–Wed only; Thu/Fri not touched),
  `scripts/calibrate.py`; tests `tests/test_scoring_alarms.py`. Numbers: `results/m4_calibration.md`.

### H2. Finding: MAD normalisation is degenerate for the level components (DECIDED 2026-12-25: quantile primary, MAD secondary, see I.1b)
- On calibration bins the level energies are mostly near zero: median = MAD ≈ 1e-6 (L5) to 3e-4 (L3); remainder
  median 0.93, MAD 0.37. After normalisation the level scores reach 10^4–10^6, the remainder at most ~6.
- Consequence: the max score is decided by L5 in **98.2 %** of calibration bins above the threshold (L2 1.8 %,
  remainder 0 %). The primary detector is in practice an "L5 energy" detector, and level attribution (Objective 5)
  would be dominated by the smallest-MAD component. The level-1 ablation gives the same p95 threshold.
- **Found from Monday calibration statistics only**, before the Wednesday score plot was made.
- Likely reason (to check): slow modes are mostly decaying (G2), so their reconstruction is close to zero at the end
  of the segment, i.e. at the current bin; non-zero level energy then comes mainly from rare non-decaying modes.
- Options for the supervisor: (a) keep the proposal's normalisation as primary and report this; (b) a documented
  deviation, e.g. normalise each component by its calibration quantile (empirical CDF) or a MAD floor, as primary
  or secondary. Must be decided from Monday data and reasoning only, not from Wednesday results.

### H3. Other M4 results (benign Monday, primary detector)
- Threshold p95 = 4.885e4; earlier vs later half of calibration: 4.35e4 vs 5.44e4 (ratio 1.25); p99 ratio 0.85.
- Calibration: raw exceedance 5.1 %, alarm bins after persistence 0.9 %, 7 alarm episodes (2.32 per hour).
- Fitting partition (not used for calibration): 4.0 %, 1.3 %, 7 episodes (2.28 per hour) — the busier morning (C6)
  does not visibly shift the false-alarm rate.

---

## D. Other fixed values that are our choice (not in the proposal)
- Random seed 42.
- `mad_eps = 1e-9` in robust normalisation (avoids division by zero).
- Wilson interval level 95 % (proposal does not state the level; group decision I.8).

---

## E. Open decisions (to be added here when decided)
- D4: ethics determination. This is still the supervisor's to answer, and the group cannot decide it (see I.4).
- Everything else that was listed here was decided by the group on 2026-12-25 (section I).

---

## I. Group decisions taken without a supervisor reply (2026-12-25)

**Context.** The 11 open questions (`notes/supervisor_questions.md`; PDF made by `scripts/make_supervisor_pdf.py`) were
emailed on 2026-12-07 to Dr. Sathsara Dias for advice (TASKS Phase 4b). The group also asked about them repeatedly.
By 2026-12-25 **no reply had come from anyone** (neither Dr. Dias nor the supervisor). To keep to the plan (progress
presentation on 2027-02-02, about 75 % done by 1 Feb), the group decided as follows.
**Rule used for every decision:** take the most conservative option, meaning the one closest to the accepted proposal,
with no change of scope. Any new method is added only as a clearly labelled secondary analysis, never in place of the
proposal's method. Every choice uses Monday data, labels, the attack schedule or reasoning only. Thursday and Friday
are still unprocessed, so no decision can be affected by test results.

**Revision.** If the supervisor answers before the M5 freeze, the answer replaces the decision below and the change is
recorded here. After the freeze, nothing changes. Keep the sent emails and reminders as a record.

| # | Topic | Group decision | Why it is safe to decide without the supervisor |
|---|---|---|---|
| I.1 | MAD normalisation degenerate (H2) | **CHANGED 2026-12-25 (same day, see I.1b): quantile is now PRIMARY and MAD secondary.** First decision: primary = proposal normalisation, secondary (labelled deviation) = quantile normalisation: each component is replaced by its empirical CDF value over the eligible Monday calibration bins. The issue is reported in Results/Limitations. | The pre-registered primary method is untouched. The deviation is added and reported next to the primary, not used in its place. It was chosen from Monday statistics before any Wednesday metric. |
| I.1 result | (2026-12-25, Monday only) | Implemented as `fit_quantile_normaliser`, `quantile_normalise` and `quantile_aggregate` in `src/scoring.py`. The score is the CDF divided by n + 1. When components tie, the one furthest past its calibration maximum, relative to (max − median), is named. Threshold p95 = 0.989. Calibration: raw exceedance 4.9 %, alarm bins 0.3 %, 3 alarm episodes (0.99 per hour). Fitting: 1.0 %, 0.3 %, 1 episode (0.33 per hour). Among calibration bins above the threshold, the component giving the max is L2 20.8 %, L3 20.8 %, L4 20.8 %, L5 18.9 % and remainder 18.9 %, so no component dominates. Primary for comparison: L5 98.2 %. **Caution for the report:** these near-equal shares come from the method itself and are not evidence of detection quality. On the calibration data each quantile score is roughly uniform, so each of the 5 components is the max about 1/5 of the time (here 11, 11, 11, 10 and 10 of 53 bins). The result shows only that no component is favoured by its scale. Whether the attribution is informative can be judged only on attack data. Numbers: `results/m4_calibration.md`. | Wednesday was not used. Both variants go to the M5 freeze unchanged. |
| I.1b | **Quantile normalisation becomes PRIMARY (2026-12-25)** | **Primary = quantile normalisation** (config `scoring.normalisation: quantile`). **Secondary = MAD normalisation as in the proposal** (`normalisation_secondary: mad`), reported as "as proposed". The level-1 ablation is run for both (`primary_level1_included`, `mad_level1_included`). | Reason: with MAD, L5 decides 98.2 % of the max scores above the threshold, so the detector works as an L5-only detector and Objective 5 (which level raised the alarm) carries no information. Quantile normalisation puts every component on the same 0–1 scale. The p95 threshold is also more stable: late/early ratio 0.99, against 1.25 for MAD. **Decided from Monday calibration data only, before any metric on attack data was computed and before the quantile score plot for Wednesday was made.** The Wednesday plot in `m4_scores.png` was made after this decision and is for illustration only. It is a method detail, not a scope change, and it is reported openly as a deviation from the proposal. || I.2 | mrDMD parameters (D5, G1, G2) | Keep the nominal π/4, 20 % delay and 5 levels. "Subsampling factor 4" = 4 × Nyquist (about 16 points per segment), documented as **our interpretation** of Kutz et al. (2016). Rank cap = none beyond the Hankel size. | The proposal asks for the nominal values to be justified by the M2 check, and M2 gave no reason to change them. The interpretation is stated openly in the report. |
| I.3 | RF split (E1) | Train = Tuesday, validation = Wednesday (unchanged). **No secondary refit on Tuesday + Wednesday.** | The proposal says class weights come from training data only, and a refit would depart from that. Dropping it keeps the proposal as it is. |
| I.4 | Ethics (D4) | **Not decided by the group.** The report keeps the proposal wording: no ethics determination made, no approval claimed. The group checks university procedures itself and keeps asking (supervisor, then module coordinator). | The work is offline, on public recorded data, with no human participants, so it can continue meanwhile. |
| I.5 | Thursday scan labelled BENIGN (A8) | Option (c): **primary** = 15:04–15:45 excluded from the Thursday benign false-alarm denominator, with alarms in that interval reported separately. **Secondary** = evaluation exactly as labelled. Labels are not changed. | Both views are reported, so nothing is hidden. Fixed now, before any Thursday score exists. |
| I.6 | Attempted labels, citation (D1, A9) | Cite Engelen et al. (2021) only as the source of the label. Justify the attack policy separately (a bin-level detector sees aggregated campaign traffic). | This is report wording, and the policy itself does not change. |
| I.7 | Minimum episode size (D3) | Keep 10 flows (E0.3). | Already fixed from labels and Monday statistics. |
| I.8 | Wilson interval level | 95 %. | The proposal does not give a level, and 95 % is the usual default. |
| I.9 | Friday Bot = 102 episodes (E0.2) | Report episode recall **pooled (as in the proposal) and per attack family**. The episode rule stays unchanged. | This adds information and changes no rule. |
| I.10 | Demo / UI | No demo is planned. The final presentation uses offline figures and tables. A replay of recorded data is added only if requested. | A demo is not in the proposal. |
| I.11 | Real-time use | Out of scope. A replay-based streaming evaluation is mentioned as future work only. | Same as the proposal. |

---

## J. Evaluation code and the pre-test check (2026-12-25)

### J1. Implementation choices (`src/evaluate.py`, tests in `tests/test_evaluate.py`)
These follow the methodology. Where it leaves a detail open, the choice below is ours, and it was fixed before any
result was seen.
- **States, by priority:**
  - *active*: from an episode's first bin to its last bin. Small episodes (< 10 flows) count too, because an attack is
    happening even though they are left out of episode recall.
  - *tail*: 60 min after the last bin of an episode (= window length).
  - *excluded*: configured benign exclusions; the Thursday scan, I.5 (`evaluation.benign_exclusions`). The interval is
    15:04:00–15:46:00 with the end exclusive, so it covers the minute 15:45.
  - *benign*: every other eligible bin.
  - Ineligible and empty bins are left out of every primary metric.
- **Bin-level metrics:**
  - Computed on eligible active + benign bins.
  - Label = at least 1 attack flow in the bin (proposal's primary label).
  - Tail and excluded bins are left out and reported separately.
  - PR-AUC = average precision. PR-AUC and ROC-AUC are computed on the continuous score.
- **Benign metrics:**
  - Raw exceedance and alarm-bin FPR are computed on benign bins.
  - A false-alarm episode is a merged alarm episode whose alarm bins touch no active, tail or excluded bin.
  - Rate = false-alarm episodes / eligible benign hours.
- **Episode recall:**
  - Counts primary episodes evaluable from onset, i.e. the episode's first bin is eligible (complete contained window).
  - Detected = at least one confirmed alarm bin from first bin to last bin.
  - Delay = end of that alarm bin minus the episode's first flow time.
  - Episodes that become evaluable later are counted separately.
  - The Wilson interval (95 %, I.8) is descriptive.
  - Per family: a combined episode counts once for each family in it.

### J2. Pre-test check on Tuesday and Wednesday (`scripts/evaluate_pretest.py`, `results/eval/pretest.md`)
- **Purpose:** to see how the detector, with every setting fixed on Monday, behaves on the two pre-test attack days.
  **No setting was changed after these results**, and no setting may be chosen from them. Thursday and Friday were
  not read.
- **Primary (quantile), Wednesday:**
  - 4 of 10 primary episodes detected (recall 0.40, Wilson 95 % [0.17, 0.69]): slowloris, the first Slowhttptest,
    the large Hulk episode and the first GoldenEye. Median delay 135 s.
  - Bin level: precision 0.445, recall 0.148, PR-AUC 0.281, ROC-AUC 0.573.
  - 6.66 false-alarm episodes per eligible benign hour.
- **Primary, Tuesday:**
  - 0 of 2 evaluable SSH-Patator episodes detected. FTP-Patator starts before the first eligible bin, so it is not
    evaluable from onset.
  - ROC-AUC 0.398, i.e. below 0.5: attack bins score lower than benign bins.
  - 4.27 false-alarm episodes per hour.
- **MAD (secondary), Wednesday:** 3/10 episodes; precision 0.373, recall 0.062, ROC-AUC 0.538; 5.21 false-alarm episodes per hour.
- **Level-1 ablation:** including level 1 lowers Wednesday ROC-AUC (0.516 vs 0.573) and raises false alarms
  (9.26 vs 6.66 per hour).
- **Honest reading:**
  - The detector reacts clearly to the large DoS Hulk episode (58 alarm bins) but misses most small or slow episodes.
  - Brute force (Tuesday) is not separated at all.
  - False alarms on Tuesday and Wednesday (4–7 per benign hour) are much higher than on Monday calibration (1.33 per
    hour). The threshold fixed on Monday does not carry over well to other days (benign traffic changes from day to
    day).
  - All of this is reported as found; nothing is tuned away. Baselines (Phase 5) will show whether simpler methods do
    better or worse.

---

## K. Baselines on the pre-test days (2026-12-25)

### K1. Implementation choices (`src/baselines.py`, `scripts/baselines.py`, tests in `tests/test_baselines.py`)
These details are ours; the proposal names the methods only. They were fixed before any baseline result was seen.
- **PCA-SPE:**
  - Uses the same Monday-fitted scaler + PCA (k = 9).
  - SPE = squared distance of the standardised bin from its projection on the kept PCs.
  - Threshold = p95 of the eligible Monday calibration bins.
- **Single-level DMD:**
  - The same Hankel-DMD code with `max_levels = 1`. Level 1 = slow background over the whole 60-min window.
  - Scored component = everything else at the current bin, with quantile normalisation and p95 threshold on Monday
    calibration.
  - Only the multi-resolution part differs from mrDMD, so the comparison isolates its contribution (core ablation).
- **Random Forest:**
  - `n_estimators = 300`, seed 42.
  - Trained on every non-empty Tuesday bin, label = at least 1 attack flow.
  - `class_weight = balanced` is primary; unweighted is secondary.
  - Grid: max_depth {None, 10, 5} × min_samples_leaf {1, 5, 20}, chosen by PR-AUC on Wednesday (eligible active +
    benign bins).
  - Probability threshold = best raw bin-level F1 on Wednesday.
  - Two feature sets: the 16 aggregated features (log1p) and the 9 PCA scores.
- **Same rules for every method:** eligible bins, persistence 2, merge gap 2, `src/evaluate.py`.
- **Kept for the M5 freeze:** fitted baselines and thresholds in `results/models/baselines_10s.pkl`.

### K2. Results (`results/eval/baselines.md`)
| Wednesday | Episodes | ROC-AUC | PR-AUC | False-alarm ep./benign h | Median delay |
|---|---|---|---|---|---|
| PCA-SPE | **8/10** | 0.762 | 0.643 | 2.60 | 18 s |
| mrDMD (quantile, primary) | 4/10 | 0.573 | 0.281 | 6.66 | 135 s |
| mrDMD (MAD, as proposed) | 3/10 | 0.538 | 0.232 | 5.21 | 87 s |
| Single-level DMD | 1/10 | 0.530 | 0.230 | 3.47 | 137 s |
| RF on aggregated features † | 8/10 | 0.899 | 0.723 | 9.84 | 14 s |
| RF on PCA features † | 8/10 | 0.899 | 0.706 | 8.10 | 20 s |

† RF hyperparameters and threshold were chosen on Wednesday, so these are validation (optimistic) numbers.

- **Tuesday (brute force):** no unsupervised method detects the 2 evaluable SSH-Patator episodes. ROC-AUC is 0.35–0.45
  for all of them; MAD-mrDMD detects 1 of 2 with a delay of 1,369 s. PCA-SPE and single-level DMD raise no alarm at all
  on Tuesday (0 false alarms).
- **PCA-SPE threshold stability is poor:** the early half gives 3.53 and the late half 2.14 (late/early 0.61). This is
  reported.
- **Honest reading:**
  1. The multi-resolution decomposition helps compared with a single DMD level (4/10 vs 1/10 episodes; ROC-AUC 0.57 vs
     0.53). This is the core ablation.
  2. The simple PCA-SPE baseline does clearly better than mrDMD on Wednesday: more episodes, faster detection and fewer
     false alarms.
  3. Supervised RF ranks bins best, but its numbers are optimistic (chosen on the same day).
- **No change follows from these results.** The primary method and every setting stay as fixed on Monday. Changing
  the method now because a baseline did better would be tuning on validation data. The held-out Thursday/Friday run
  decides the final comparison. If mrDMD is worse there too, that is reported as a negative result (CLAUDE.md:
  "Do not promise that PCA + mrDMD beats baselines").
