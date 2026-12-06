# Questions for the supervisor — Group 15 (PCA + mrDMD intrusion detection)

Prepared 2026-12-06. Status: milestones M1 (data audit, splits, PCA) and M2 (mrDMD feasibility check) are complete;
M4 (Monday calibration) is implemented. Thursday and Friday (held-out test days) have not been processed.
Full reasons and numbers for every item: `DECISIONS.md` (section in brackets). All numbers come from scripts in the
repository and can be regenerated.

Items are ordered by urgency: 1–4 block the next steps; 5–9 are needed before the M5 freeze (March 2027);
10–11 are scope questions.

---

## Blocking the next steps

### 1. Score normalisation is degenerate for the mrDMD level components (H2)
- **Finding (Monday calibration data only):** the log-energies of levels L2–L5 at the current bin are mostly near zero.
  Their median and MAD are about 1e-6 (L5) to 3e-4 (L3); for the unresolved remainder they are 0.93 and 0.37.
  After the proposal's normalisation `(x − median) / (1.4826·MAD + eps)`, level scores reach 10^4–10^6 and the
  remainder at most about 6.
- **Effect:** with max aggregation, L5 decides **98.2 %** of the calibration bins above the 95th-percentile threshold
  (L2 1.8 %, remainder 0 %). The detector becomes in practice an "L5 energy" detector, and the level attribution of
  Objective 5 would mostly report the component with the smallest MAD.
- **Likely cause:** most slow modes are decaying (item 2), so their reconstruction is close to zero at the end of the
  segment, which is where the score is read.
- **Options:** (a) keep the proposal's normalisation as the primary method and report the issue;
  (b) add a documented deviation, e.g. normalise each component by its empirical calibration quantile, or apply a MAD
  floor, as primary or secondary.
- **Our proposal:** keep (a) as primary, as pre-registered; add (b, quantile normalisation) as a clearly labelled
  deviation and report both. The choice would rest on Monday data and reasoning only, not on Wednesday results.
- **Question:** is (b) acceptable, and should it be primary or secondary?

### 2. mrDMD nominal parameters after the feasibility check (D5; G1, G2)
- **Feasibility result:** the computation is tractable (median 2.2 ms per 60-min window; about 6 s for a full day at
  10 s). Every level is populated (each segment is subsampled to 17–23 points; the rank cut almost never removes
  everything). 54–86 % of the slow modes per level are real and decaying rather than oscillating. During Wednesday
  DoS episodes, L3/L4/L5 rise above the Monday range (most clearly for Hulk), but they also rise outside episodes.
- **Our interpretation needing confirmation:** "subsampling factor of four" is read as sampling at 4 × Nyquist, i.e.
  8 samples per cycle at the π/4 threshold (as in Kutz et al., 2016). Each segment is therefore subsampled to about
  16 points.
- **Questions:** (i) is this interpretation correct? (ii) May we keep the nominal values (π/4, 20 % delay, 5 levels)
  unchanged for the primary analysis? (iii) May we document the rank cap as "none beyond the Hankel matrix size"? The
  maximum observed rank is 7, so a cap is not needed for run time.
- **Note for interpretation:** since most slow modes decay, the report would describe a level as a *time scale* of
  change, not a rhythm.

### 3. Train / validation split for the Random Forest baselines (E1)
- **Decided from attack schedule and label counts only:** train = Tuesday (FTP/SSH-Patator: 3 primary episodes,
  736 positive bins); validation = Wednesday (DoS: 10 primary episodes, 358 positive bins, all evaluable with a
  complete 60-min window).
- **Alternatives rejected:** Wednesday → Tuesday gives 3 validation episodes, and FTP starts too soon after the day
  begins. A split inside Wednesday leaves no validation episode with a complete window.
- **Limitation:** the RF never sees DoS during training. The mrDMD detector sees no attack at all, and Thursday/Friday
  results would be reported separately for families seen and unseen in RF training.
- **Questions:** (i) Do you agree with the split? (ii) May we add a secondary RF refitted on Tuesday + Wednesday with
  the settings frozen from validation? The proposal states that class weights come from training data only.

### 4. Ethics determination (D4)
- The proposal states that no ethics determination has been made, and no approval is claimed. The work is an offline
  analysis of a public, recorded dataset.
- **Question:** is a determination or approval needed under university procedures, and from whom?

---

## Needed before the M5 freeze (March 2027)

### 5. Thursday port scan labelled BENIGN (A8)
- **Finding:** 73,456 Thursday flows from 192.168.10.8, 15:04–15:45, to 411 hosts and 1,106 ports, are labelled
  BENIGN. The CIC documentation describes an Infiltration port scan from this host at this time. Labels are not
  changed.
- **Options:** (a) evaluate as labelled, so alarms there count as false alarms; (b) exclude 15:04–15:45 from the
  Thursday benign false-alarm denominator and report alarms there separately; (c) both, with (b) as primary.
- **Our proposal:** (c). It must be fixed before any Thursday score is computed.

### 6. Attempted labels — citation wording (D1; A9)
- Policy confirmed: `X - Attempted` flows count as attack (primary); excluding them is a secondary analysis.
- Engelen et al. (2021) introduced the label "to decouple intent from effect" and treat Attempted as BENIGN in their
  own benchmark. The proposal's text cites them next to our policy.
- **Our proposal:** cite them only as the source of the label, and justify the policy separately: a bin-level
  detector sees the aggregated campaign traffic. In our release only 9,144 of 433,977 attack-labelled flows are
  Attempted. **Question:** agreed?

### 7. Minimum episode size (D3; E0.3)
- Combined reference episodes with fewer than **10** attack flows are reported separately, giving 98 primary and 88
  small episodes. This threshold was fixed from labels and Monday benign statistics only.
- Reasons: there is a natural gap (88 episodes have 1–9 flows, 97 have ≥ 20, only 1 has 10–19), and fewer than 10 flows
  is far below the normal bin-to-bin change on Monday (median 53 flows).
- Consequence: no primary episode remains for Heartbleed or Web Attack – SQL Injection. Thursday has only 3 primary
  episodes. **Question:** agreed?

### 8. Wilson interval level
- The proposal does not state the confidence level for episode-recall intervals. We use 95 %. **Question:** agreed?

### 9. Friday Bot episodes dominate episode counts (E0.2)
- The Bot traffic is periodic (a burst of about 21 flows every ~100 s), so the 20-s gap rule turns one campaign into 102
  episodes, 74 of them primary. **Our proposal:** report episode recall per family as well as pooled, and state this
  in the Results. **Question:** agreed, or should Bot be grouped differently? This must be decided before testing.

---

## Scope

### 10. Demonstration / user interface
- The plan is an offline, script-based study with figures and tables. **Question:** is a demo or interface expected
  for the final presentation? If so, we would show a replay of recorded data only.

### 11. Online / real-time use
- Real-time deployment is outside the proposal. **Our proposal:** mention a replay-based (streaming) evaluation only
  as future work. **Question:** agreed?
