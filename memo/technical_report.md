# Technical Report: Causal Effect of Ad Exposure on 7-Day App Sessions

- **Status:** Final, 2026-12-08. Every phase passed internal review. Post-hoc items are labeled as such and collected in `reports/posthoc_disclosures.md`.
- **Repository:** https://github.com/pruthvinathJV/kard-ds-takehome (code, data, notebook, every phase report, and the commit history).
- **Sources:** pre-analysis plan `00_pre_analysis_plan_2026-12-04.md` (Sections 1 to 15, including the Change Log), phase reports in `reports/`, outputs in `outputs/`. Every number below is copied from those reports.

---

## 1. Executive summary

| Quantity | Estimate | 95% CI |
|---|---|---|
| **Primary: AIPW ATT**, sessions per included exposed user, days 0 to +6 | **+3.913** | +3.461 to +4.358 |
| Relative lift (ATT / counterfactual mean 21.679) | +18.05% | +15.83% to +20.48% |
| Incremental sessions (ATT x 2,817 included exposed users) | +11,022 | +9,749 to +12,277 |
| Secondary: AIPW ATC | +3.235 | +2.970 to +3.524 |
| Naive difference (biased reference) | +10.315 | +9.768 to +10.862 |

- **Supporting estimators agree:** regression adjustment +3.922, matching +3.961, IPW +3.789; 0 of 3 agreement tests disagree.
- **Outcome-blind placebo (days -14 to -8, true effect zero):** AIPW -0.082 (-0.460 to +0.280) against a 0.974 threshold; the naive comparison fails at +5.990.
- **Robustness:** Phase 7 gate 7 of 7; all robustness variants lie between +3.567 and +4.103 (persistence window excluded). Cinelli-Hazlett on the OLS coefficient (+3.643): RV (q = 1) 28.9%; a confounder 3 times as strong as prior_engagement_score leaves +2.615. Label: "Robust to unobserved confounding" (OLS coefficient).
- **Heterogeneity:** high minus low engagement tier +1.739 sessions (Holm p 0.0145); H9 rejected on the pre-specified absolute scale (the descriptive relative lift reverses: low +23.2%, high +13.8%). The spike difference is borderline (pre-registered Holm p 0.0501; significant under post-hoc robust SEs). The week difference is null.
- **Persistence:** days +7 to +14 add +1.326 (+0.970 to +1.725); the daily effect falls from +0.718 on day 0 to -0.034 on day 14.
- **Process:** every analytic choice was pre-registered; post-period data stayed mechanically locked until 15:23 PST on 2026-12-08, and Phase 6 ran once.

---

## 2. Question and estimand

- **Question:** did ad exposure cause more app sessions in the 7 days starting on the exposure date?
- **Primary estimand: ATT**, the effect among users the campaign reached. **Secondary: ATC** ("should we widen targeting?"), estimated only because its own design gate passed. ATE not estimated: it needs unexposed heavy users, who are scarce.
- **Day 0:** exposure_date for exposed users; the index date for unexposed users.
- **Outcome Y:** total sessions, days 0 to +6 (readme suggestion). **Sensitivity Y_sens:** days +1 to +7 (day-0 sessions may precede the impression).
- **Treatment:** "entered the campaign on date d" (Feb 1 to 14, 2026). Dose varies with entry date and is not observed.

---

## 3. Data and integrity

- **Files:** users (5,000; signup_date, country, device, prior_engagement_score), exposure (2,825 exposed, 2,175 unexposed), daily activity (43 days per user, day -28 to +14; 215,000 rows).
- **Phase 1 gate: 29 of 29 checks pass** (`reports/phase1_gate.md`): unique keys, unchanged row counts after joins, 43 consecutive days per user, no duplicates, no missing, negative, or non-integer sessions; no exposure dates outside Feb 1 to 14; no signups after exposure; no category level under 50 users (smallest AU, 340); zero dormant users.
- **Distribution:** pre28 skewness 0.73; top 1% of users hold 2.4% of pre-period sessions. Information only; no exclusions.
- **signup_date is unreliable:** 732 users have 7,338 user-days before signup_date, 84.7% with non-zero sessions. Mean sessions per day before vs after signup (same users, pre-period): 2.407 vs 2.602, **ratio 0.925** against the pre-set 0.50 rule (robustness: median per-user ratio 0.900; baseline days only 0.966). Affected users are balanced (14.4% exposed vs 14.9% unexposed). Consequence: no tenure feature, no truncation logic, sessions kept as recorded, and a sensitivity run excluding these users (Section 9: +3.976).
- **Not in the data:** dose (ads seen), cost (no ROI), feature adoption, the exact targeting rule, time of day of exposure.

---

## 4. Assignment mechanism

`reports/phase2_gate.md`

- **Gate A, index date validity: PASS.** Index-day SMD 0.045 (rule < 0.10); largest daily share gap 1.45 pp (rule <= 3 pp); spike start day -5 in both groups. Unexposed index dates behave like targeting-evaluation moments.
- **Gate B, targeting rule: PASS.** 24 of 27 covariates have unadjusted |SMD| >= 0.1. Largest gaps: prior_engagement_score +0.75, pre28 +0.74, baseline +0.71, pre7 +0.70, spike5 +0.68; spike_ratio +0.23; iOS +0.26, US +0.18. Engagement level drives most of the separation; the relative spike is secondary.
- **Spike:** both groups step up on day -5 (+0.49 sessions/day exposed, +0.21 unexposed). Spike size vs days -28 to -6: **+24% exposed, +16% unexposed.** Because unexposed users show the same spike, the ads did not cause it.
- **Calendar trend (unexposed):** raw slope +0.075 sessions/day per week is a composition effect; holding relative day fixed, -0.023 (95% CI -0.102 to +0.055). Calendar drift is not separately identified from an index-date cohort difference; index dates are balanced and index week enters the outcome model.
- **Figures:** `outputs/phase2/daily_curves.png` (**key visual 1a**), `outputs/phase2/love_plot_unadjusted.png`, `outputs/phase2/dag.png`.

---

## 5. Design

`reports/phase3_gate.md`, `reports/phase4_gate.md`

- **Features (days -28 to -1 only):** 23 features in 7 families (level 3, spike 10, consistency 4, given 3, recency 1, trend 1, calendar 1); 18 enter the propensity model. Four exact linear dependencies (spike5, pre7, pre28, spike_diff) stay out of the model but in every balance check. Each of days -7 to -1 enters separately. A code firewall raises an error for any feature window ending after day -1.
- **Score timing (pre-period only):** correlation of prior_engagement_score with weekly mean sessions 0.857, 0.857, 0.863, then 0.825; no rise toward day -1. Kept in the model as locked; timing after day 0 cannot be tested with pre-period data.
- **Propensity model:** logistic regression with natural cubic splines (4 df; features with tied quantile knots enter linearly, per a dated Change Log clarification). **AUC 0.721.** Passed both gates on the first attempt; no fallback.

| Gate criterion | ATT | ATC | Rule |
|---|---|---|---|
| Max \|SMD\| (all covariates and squared terms) | 0.040 (index_week) | 0.038 (index_week) | < 0.10 |
| Worst variance ratio | 0.934 | 0.782 | 0.5 to 2 |
| Held-out max_daily_sessions SMD | -0.017 | n/a | < 0.10 |
| Kish ESS of weighted group | 1,082.7 of 2,175 | 1,332.4 of 2,825 | >= 25% |
| Max single weight share | 0.60% | 0.59% | <= 1% |
| Trimmed for common support | 8 exposed (0.28%) | 12 unexposed (0.55%) | relabel if > 10% |

- prior_engagement_score SMD moves from +0.748 to -0.012 under ATT weights. The held-out check is weak by construction (max_daily_sessions has R-squared 0.910 on the other features). The active-day variance ratios below 0.5 before weighting (ceiling effect) are resolved by weighting.
- **Figures:** `outputs/phase4/love_plot_att.png` (**key visual 2**), `outputs/phase4/weighted_curves.png` (**key visual 1b**; agreement is expected by construction because the lags are model inputs, so it is descriptive only), `outputs/phase4/overlap.png`.

---

## 6. Pre-registration and outcome-blind safeguards

- **Disclosure (plan Section 1).** In an initial exploratory look, three outcome-based results were seen once: the naive difference (about 10.3), a simple OLS estimate (about 3.6), and daily means by group for days 0 to 14. They drove no decision. The formal naive estimate is +10.315.
- **Pre-analysis plan:** drafted 2026-12-04, signed off 2026-12-08 with all thresholds, and committed before any outcome analysis. Every phase has a mechanical gate fixed in advance.
- **Outcome lock:** Phases 1 to 5 read only a derived pre-period file (days -28 to -1); the loader for day 0 onward raises an error while `OUTCOME_UNLOCKED` is False. Before Phase 6, the loader also checks that the raw file's days -28 to -1 match the derived file exactly.
- **Change Log:** every change after sign-off is dated with a reason. Key entries: spike start day and SMD definitions (before Phase 2); tied-knot spline rule; full placebo specification (before Phase 5); estimator implementation, agreement tests, materiality rule, interpretation rules, and DiD on the trimmed population (before unlock); plan Section 15 fixing every Phase 7 and 8 choice (before unlock); Phase 7 clarifications (after the Phase 6 run, before any Phase 7 result); a wording-only report correction with all 71 CSV and JSON outputs byte-identical (`reports/d1_checksum_proof.md`).
- **Pre-unlock dry run:** the Phase 6 script, run on the placebo outcome, reproduced every Phase 5 number exactly. In internal review, the real-mode script run on a synthetic stand-in file with a planted +3.0 effect returned +2.772 (95% CI +2.412 to +3.135).
- **Unlock timeline:** project owner approval and unlock recorded at **15:23 PST on 2026-12-08 (commit [33e0404](https://github.com/pruthvinathJV/kard-ds-takehome/commit/33e0404))**; Phase 6 real mode **ran once** with the reviewed script **(commit [261168a](https://github.com/pruthvinathJV/kard-ds-takehome/commit/261168a))**. The full timeline is in the repository history (`git log --format='%h %ad %s' --date=iso`): the signed plan and every specification precede the unlock commit.
- **Internal review:** each phase passed an internal review before the next began, including independent recomputation of reported numbers, file-access tracing of the outcome lock, and byte-identical reruns.

---

## 7. Method choice

`reports/phase5_gate.md`, `reports/phase6_dryrun_forced_diagnostics.md`

**Placebo:** a fake day 0 at day -14, features ending at day -15, fake outcome days -14 to -8. Pass rule: |estimate| <= 0.1 SD of the placebo outcome among exposed users = **0.974**.

| Method (with score; decides the gate) | Placebo estimate | 95% interval | Result |
|---|---|---|---|
| **AIPW (ATT, primary)** | **-0.082** | -0.460 to +0.280 | PASS |
| IPW | -0.331 | -0.954 to +0.068 | PASS |
| Regression adjustment | +0.221 | -0.125 to +0.558 | PASS |
| Matching 1:1, caliper | -0.050 | -0.604 to +0.504 | PASS |
| DiD, spike-anchored (trimmed population) | +0.353 | +0.032 to +0.674 | PASS (CI excludes zero) |
| DiD, baseline-anchored (trimmed population) | +0.471 | +0.165 to +0.777 | PASS (CI excludes zero) |
| Naive difference | +5.990 | +5.492 to +6.488 | FAIL |

- **AIPW confirmed as primary** by the plan's mechanical rule (placebo pass plus Phase 4 gate pass).
- **Without the score**, every placebo ATT estimator shifts up (AIPW +0.689); all still pass, but the without-score ATC design fails balance. Fourteen days of placebo history measure engagement with noise, and the score fills that gap. In the real design (28 days plus spike features) the score is better captured.
- **Why AIPW:** doubly robust, and the most stable in pre-set diagnostics on the placebo. Capping 22 control weights at the 99th percentile moved IPW by +0.338 but AIPW by +0.033; regression adjustment diverged in the top two propensity quintiles (+0.708, +1.208) where controls are scarce; adding squared terms moved regression adjustment by -0.239 and AIPW by +0.049.
- **Why DiD is context only:** spike targeting breaks parallel trends, and both placebo DiD estimates are positive with CIs excluding zero (a pre-trend). DiD is reported as supporting context, not as a bound or bracket.
- **Figure:** `outputs/phase5/placebo_forest.png`.

---

## 8. Results

`reports/phase6_report.md`. Estimand ATT; 8 of 2,825 exposed users trimmed (0.28%); 2,817 included.

| Method | Estimate | 95% CI | Interval | Phase 5 placebo |
|---|---|---|---|---|
| Naive difference | +10.315 | +9.768 to +10.862 | Welch | +5.990, FAIL |
| Regression adjustment (ATT) | +3.922 | +3.566 to +4.296 | bootstrap | +0.221, PASS |
| Matching 1:1 on logit e, caliper (ATT) | +3.961 | +3.389 to +4.532 | Abadie-Imbens | -0.050, PASS |
| IPW, ATT weights | +3.789 | +3.103 to +4.146 | bootstrap | -0.331, PASS |
| **AIPW (ATT, primary)** | **+3.913** | **+3.461 to +4.358** | bootstrap | -0.082, PASS |
| DiD, spike-anchored (context) | +2.738 | +2.353 to +3.123 | Welch | +0.353, pre-trend |
| DiD, baseline-anchored (context) | +4.587 | +4.296 to +4.878 | Welch | +0.471, pre-trend |

- **Agreement (pre-registered):** AIPW minus IPW +0.123 (-0.035 to +0.576); minus regression adjustment -0.010 (-0.264 to +0.283); minus matching -0.048 (-0.894 to +0.798; z = -0.11, lenient). **0 of 3 disagree**; materiality threshold 1.094 (0.1 x SD of Y among included exposed users) not reached.
- **Lifts:** observed mean 25.591 vs counterfactual 21.679; relative lift +18.05% (+15.83% to +20.48%); incremental sessions +11,022 (+9,749 to +12,277). Bootstrap replicates re-trim 0 to 124 exposed users, which mainly widens the observed-mean interval.
- **Bootstrap:** 1,000 replicates, full pipeline refit, group-stratified, seed 20261208. Matching uses the Abadie-Imbens (2006) SE, treating e(x) as known.
- **Post-hoc disclosure (bootstrap stability).** In 4 of 1,000 replicates, one control receives a near-1 refit propensity and up to 41.5% of control weight. This inflates the AIPW bootstrap SD (0.318 vs a robust 0.217) but leaves the percentile interval essentially unchanged (+3.460 to +4.342 without those replicates). The matching agreement test is unaffected (z -0.111 vs -0.132). See `reports/posthoc_disclosures.md`.
- **Figures:** `outputs/phase6/reconciliation.png` (**key visual 3**), `outputs/phase6/observed_vs_counterfactual.png`.

---

## 9. Robustness and sensitivity

`reports/phase7_report.md`. Every variant reruns the full AIPW pipeline with the same 1,000-replicate bootstrap.

| Gated variant | Estimate | 95% CI | Gate |
|---|---|---|---|
| Days +1 to +7 | +3.567 | +3.173 to +3.986 | PASS |
| Winsorized (Y capped at 50, pooled 99th percentile) | +3.862 | +3.424 to +4.309 | PASS |
| Poisson outcome model | +3.954 | +3.470 to +4.453 | PASS |
| Without prior_engagement_score | +4.103 | +3.678 to +4.558 | PASS |
| Symmetric trimming, e in [0.05, 0.95] | +3.912 | +3.457 to +4.266 | PASS |
| Symmetric trimming, e in [0.10, 0.90] | +3.817 | +3.503 to +4.238 | PASS |
| Overlap weights (overlap population, not ATT) | +3.628 | +3.349 to +3.910 | PASS |

- **Not gated:** without spike features +3.964; leave-one-family-out from +3.901 (consistency) to +4.091 (given block); excluding the 732 pre-signup users +3.976. Without spike features the spike features are left imbalanced (max |SMD| 0.126), yet the estimate moves only +0.052.
- **Without-score estimate (+4.103)** is an alternative estimate, not a guaranteed upper bound: if the score were computed after day 0, the direction of bias is not guaranteed.
- **Cinelli-Hazlett** (implementation validated against the published Darfur example): OLS of Y on exposure plus outcome-model features (lags replaced by pre7), ATT-trimmed sample (n = 4,992). Exposure coefficient **+3.643** (+3.347 to +3.938); **RV (q = 1) 28.9%**, RV (q = 1, alpha = 0.05) 26.9%.

| Benchmark confounder | 1x | 2x | 3x |
|---|---|---|---|
| prior_engagement_score | +3.303 (+3.024 to +3.583) | +2.961 (+2.699 to +3.222) | +2.615 (+2.373 to +2.858) |
| pre7 (stress case) | +3.636 (+3.342 to +3.931) | +3.630 (+3.336 to +3.924) | +3.624 (+3.331 to +3.917) |

  Label: **"Robust to unobserved confounding"**, referring to the OLS exposure coefficient, not the AIPW estimate. The informative numbers are RV = 28.9% and the score benchmark. The pre7 benchmark is uninformative: given the level and consistency features, its partial R-squared is 0.0001 with exposure and 0.0052 with the outcome, so its bounds barely move because of collinearity, not robustness (post-hoc note).
- **Shuffled-label placebo (code check):** 200 permutations, mean -0.002 (SD 0.138); PASS; permutation p-value 0.0050.
- **Persistence (descriptive):** days +7 to +14 +1.326 (+0.970 to +1.725); daily ATT +0.718 (day 0), +0.424 (day 6), +0.373 (day 7), +0.025 (day 13), -0.034 (day 14).
- **Figures:** `outputs/phase7/robustness_forest.png` (**key visual 4**), `outputs/phase7/sensitivity_contour.png`, `outputs/phase7/persistence_daily.png`.

---

## 10. Heterogeneity

`reports/phase8_report.md`. Pre-specified segments with cutoffs on all 5,000 users before trimming; segment AIPW from full-sample predictions; absolute scale is the pre-specified one.

| Segment | Exposed | Control ESS | ATT | 95% CI | Relative lift (descriptive) |
|---|---|---|---|---|---|
| Engagement: low tercile | 599 | 789.8 | +2.456 | +2.088 to +2.831 | +23.2% |
| Engagement: middle tercile (descriptive) | 978 | 585.3 | +4.441 | +3.984 to +4.912 | +25.5% |
| Engagement: high tercile | 1,240 | 289.3 | +4.196 | +3.284 to +5.090 | +13.8% |
| Spike ratio at or below median | 1,323 | 650.2 | +3.294 | +2.796 to +3.795 | +15.9% |
| Spike ratio above median | 1,494 | 484.8 | +4.459 | +3.748 to +5.082 | +19.8% |
| Exposure week 1 (Feb 1 to 7) | 1,367 | 525.6 | +4.114 | +3.420 to +4.855 | +19.0% |
| Exposure week 2 (Feb 8 to 14) | 1,450 | 559.1 | +3.721 | +3.129 to +4.252 | +17.1% |

| Confirmatory test (Holm across three) | Difference | 95% CI | Holm p | Significant |
|---|---|---|---|---|
| Engagement: high minus low | +1.739 | +0.717 to +2.694 | 0.0145 | yes |
| Spike: high minus low | +1.165 | +0.315 to +1.929 | 0.0501 | no |
| Exposure week: early minus late | +0.393 | -0.454 to +1.377 | 0.5010 | no |

- **H9 rejected on the pre-specified absolute scale:** the high tercile gains more sessions than the low tercile. On the descriptive relative scale the ordering reverses (low +23.2%, high +13.8%), so heavier users add more sessions but a smaller share of their counterfactual. The tiers are not monotone (middle +4.441 vs high +4.196; the middle tercile is descriptive). ATT (+3.913) exceeds ATC (+3.235), which is consistent with this pattern but is not by itself evidence that targeting was optimal. The ATC is the relevant expectation for currently unexposed users.
- **Spike test is borderline (post-hoc disclosure).** The pre-registered z-tests divide by the bootstrap SD, which a few degenerate replicates inflate by 20 to 26%. Post hoc, with a MAD-based SE or excluding replicates beyond 4 robust SD, the Holm p-values are 0.0008 to 0.0012 (engagement), 0.0090 to 0.0092 (spike) and 0.41 to 0.42 (week). The spike's pre-registered percentile interval (+0.315 to +1.929) already excludes zero. It is reported as neither a finding nor a null.
- No segment falls below 100 effective controls. **Figure:** `outputs/phase8/segment_forest.png`.

---

## 11. Assumptions and limitations

| Assumption or limitation | Evidence | Residual risk |
|---|---|---|
| Unconfoundedness | Balance on 32 covariates; placebo pass; RV 28.9%; 3x score benchmark leaves +2.615 | Unmeasured intent cannot be tested |
| Overlap | AUC 0.721; 0.28% of exposed trimmed | Thin support among the lightest users (12 unexposed trimmed for ATC) |
| Index date validity | Gate A pass; same day -5 spike in both groups | Evidence is indirect |
| First impression (H12) | Unexposed spike rules out the ads causing it | Larger exposed spike fits targeting or earlier impressions; inconclusive |
| prior_engagement_score timing | No rise toward day -1; without-score +4.103 | After-day-0 computation untestable |
| Placebo coverage | Tests level, consistency, trend handling | Cannot test confounding by the real spike; spike-feature removal moves the ATT only +0.052 |
| DiD | Placebo pre-trend +0.353, +0.471 | Context only, not a bound |
| Treatment misclassification | Not observable | Would bias toward zero |
| SUTVA | Individual-use app | Spillover assumed small |
| Data gaps | No dose, cost, adoption, or exposure time | No ROI; dose (week) test inconclusive |
| Calendar | Index dates balanced; index_week in outcome model | Drift not separately identified |
| Label scope | Robustness label is for the OLS coefficient (+3.643) | Not a statement about AIPW directly |
| Unbounded ATT weights | Full-sample max weight share 0.60%; 4 of 1,000 bootstrap replicates degenerate (post hoc) | SD-based tests conservative; percentile intervals unaffected |

---

## 12. Hunch log summary

`reports/hunch_log.md`. All 14 hunches are closed. The verdict rules were set at Phase 8, after the results, and are labeled as such.

| Verdict | Hunches | Key evidence |
|---|---|---|
| Supported | H1, H2 (DiD part), H8, H10, H11 | index-day SMD 0.045; DiD fade pattern (+2.738 below and +4.587 above AIPW), but immaterial for AIPW given level features (+0.052); signup ratio 0.925; spike start day -5 in both groups |
| Rejected | H4, H9 (absolute scale), H13 | winsorized -0.051 and Poisson +0.041 changes; high minus low tier +1.739 (Holm p 0.0145); control ESS 1,082.7 |
| Restated | H3, H5, H6, H7 | score timing after day 0 untestable; day-0 timing not observable but immaterial (days +1 to +7 +3.567); 0 dormant users; calendar drift not identified (index_week change -0.004) |
| Inconclusive | H12, H14 | first impression not verifiable; week difference +0.393 (Holm p 0.5010) |

---

## 13. Recommendations

1. **Randomized holdouts** in future campaigns to measure lift directly and remove reliance on unconfoundedness.
2. **Cost per incremental session** = spend / 11,022 overall, or cost per reached user / segment ATT (low tier 2.456, high tier 4.196), once cost data exist.
3. **Targeting:** engaged users deliver the largest absolute lift; extending to lighter users should be judged on cost per incremental session and tested with a holdout.
4. **Instrumentation:** log impressions per user with timestamps (dose, ordering on day 0) and measure feature adoption directly.
5. **Document the engagement score's computation date**, which would close the main remaining timing question.

---

## 14. Reproducibility

- **Environment:** Python 3.14 virtual environment (`.venv`); pinned packages in `requirements.txt` (including pandas 3.1.2, numpy 2.5.5, statsmodels 0.15.0, patsy 1.0.3, scipy 1.18.1, matplotlib 3.11.2, PySensemakr 0.0.8). Constants in `src/config.py`: seed 20261208, 1,000 bootstrap replicates, 200 permutations.
- **Get the code:** `git clone https://github.com/pruthvinathJV/kard-ds-takehome.git`, then `cd kard-ds-takehome`, create the environment (`python3.14 -m venv .venv` and `.venv/bin/pip install -r requirements.txt`).
- **Run order** (from the project root):

```
.venv/bin/python -m src.run_phase1
.venv/bin/python -m src.run_phase2
.venv/bin/python -m src.run_phase3
.venv/bin/python -m src.run_phase4
.venv/bin/python -m src.run_phase5
.venv/bin/python -m src.run_phase6 --mode dryrun   # placebo dry run
.venv/bin/python -m src.run_phase6 --mode real     # requires OUTCOME_UNLOCKED = True
.venv/bin/python -m src.run_phase7
.venv/bin/python -m src.run_phase8
```

- **Tests:** `src/test_diagnostics.py`, `src/test_estimators.py`, `src/test_features.py`, `src/test_phase6.py`, `src/test_phase7_8.py` (run as modules, for example `.venv/bin/python -m src.test_estimators`).
- **Outputs:** each phase writes `outputs/phaseN/` and `reports/phaseN_*.md`; runtime logs are machine-dependent and excluded from byte-identity checks. The repository stores the reports but not `outputs/` (except `outputs/memo/`), so figure paths cited above exist after running the scripts.
- **Post-hoc script:** `.venv/bin/python -m src.posthoc_disclosures` writes `reports/posthoc_disclosures.md` and `outputs/posthoc/`.
- **Notebook:** `notebooks/analysis.ipynb` (exported to `notebooks/analysis.html`), organized by phase. By default it loads saved outputs; set `FULL_RERUN = True` to recompute everything.
- **Package note:** PySensemakr 0.0.8's benchmark helper and contour plot fail under pandas 3. The analysis uses the package's own `partial_r2` in manual mode, validated against the published Darfur example (12 of 12 values within 5e-5).
