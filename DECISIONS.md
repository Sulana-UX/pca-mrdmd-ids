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

### A8. Known label problem — Thursday Infiltration port scan labelled BENIGN (OPEN)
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

### B4. Per-bin features (15)
- **What:** `flows, fwd_pkts, bwd_pkts, fwd_bytes, bwd_bytes, mean_dur_us, syn_count, rst_count, uniq_src_ip,
  uniq_dst_ip, uniq_dst_port` + flow counts to service ports `port_53, port_443, port_80, port_123`.
- **Source:** Proposal (feature types); exact list is ours, taken from the earlier prototype.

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
- **What:** Smallest number of components reaching 95 %. **Result:** 10 s → **k = 8** (95.7 %); 60 s → k = 7 (96.5 %).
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
- **Open (supervisor):** may a secondary RF be refitted on Tuesday + Wednesday with the settings frozen from validation,
  before testing? (Proposal says class weights come from training data only.) Primary result stays Tuesday-only.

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

### H2. Finding: MAD normalisation is degenerate for the level components (OPEN, supervisor)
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
- Wilson interval level 95 % (proposal does not state the level; confirm with supervisor).

---

## E. Open decisions (to be added here when decided)
- Supervisor: secondary RF refit on Tuesday + Wednesday (E1.2).
- Thursday scan evaluation treatment (A8, with supervisor).
- D4: ethics determination (supervisor). D5: mrDMD nominal parameters (M2 feasibility check).
