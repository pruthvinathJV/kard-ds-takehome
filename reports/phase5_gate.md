# Phase 5 Gate: Placebo and Method Lock

Plan reference: Section 11 and the Change Log placebo specification (2026-12-08), which is binding here.

**No real outcome (day 0 onward) has been accessed.** All inputs come from `load_activity_pre()` (days -28 to -1),
users, and exposure.

| Gate | Result |
|---|---|
| AIPW placebo, with-score version (decides the gate) | **PASS** (-0.082 vs threshold 0.974) |
| Phase 4 ATT design gate (recomputed) | **PASS** |
| Primary estimator | **AIPW confirmed** |

## 1. Placebo specification and firewall

Placebo index = day -14. Features come from the same builder (`features.build_features(..., shift=-14)`),
with every window moved 14 days earlier and clipped at day -28; days_since_active is counted from day -14 with cap 14.
The daily matrix is sliced to days <= -15 before any feature is computed, and
`features.window_cols` raises ValueError for any window ending after that day. Outcome: total sessions, days
-14 to -8. Gate threshold: 0.1 x SD of the placebo outcome among
exposed users = 0.1 x 9.740 = **0.974 sessions**.

| check | value | rule |
|---|---|---|
| Placebo index day | -14 | OUTCOME start + shift = PLACEBO_OUTCOME start |
| Placebo feature cutoff (ValueError if exceeded) | -15 | = PLACEBO_FEATURES end |
| Largest placebo feature window end | -15 | <= -15 |
| Placebo outcome window | -14 to -8 | starts after -15 |
| Placebo DiD pre window (spike-anchored) | -21 to -15 | DID_PRE_SPIKE shifted 14 days |
| Baseline-anchored placebo DiD pre value | 7 x mean of days -28 to -20 | 7 x baseline analog mean |

| feature | family | real_window | placebo_window |
|---|---|---|---|
| lag_m7 | spike | -7 to -7 | -21 to -21 |
| lag_m6 | spike | -6 to -6 | -20 to -20 |
| lag_m5 | spike | -5 to -5 | -19 to -19 |
| lag_m4 | spike | -4 to -4 | -18 to -18 |
| lag_m3 | spike | -3 to -3 | -17 to -17 |
| lag_m2 | spike | -2 to -2 | -16 to -16 |
| lag_m1 | spike | -1 to -1 | -15 to -15 |
| baseline | level | -28 to -6 | -28 to -20 |
| active_days_7 | consistency | -7 to -1 | -21 to -15 |
| active_days_28 | consistency | -28 to -1 | -28 to -15 |
| days_since_active | recency | -28 to -1 | -28 to -15 |
| sd_daily | consistency | -28 to -1 | -28 to -15 |
| max_daily_sessions | consistency | -28 to -1 | -28 to -15 |
| trend_slope | trend | -28 to -6 | -28 to -20 |
| spike_ratio | spike | -28 to -1 | -28 to -15 |
| prior_engagement_score | given | n/a (not activity) | n/a (not activity) |
| country | given | n/a (not activity) | n/a (not activity) |
| device_type | given | n/a (not activity) | n/a (not activity) |
| spike5 | spike | -5 to -1 | -19 to -15 |
| pre7 | level | -7 to -1 | -21 to -15 |
| pre28 | level | -28 to -1 | -28 to -15 |
| spike_diff | spike | -28 to -1 | -28 to -15 |
| index_week | calendar | n/a (not activity) | n/a (not activity) |

Exact linear dependencies are the same as in Phase 3 (pre28, pre7, spike5, spike_diff; rank check on the placebo
features: spike5, pre7, pre28, spike_diff), so the Phase 4 spec applies unchanged. Placebo features entering linearly because their
quantile knots tie (Change Log, Section 9 clarification): active_days_7, active_days_28, days_since_active.

## 2. Placebo design balance (Phase 4 diagnostics and thresholds)

The placebo test means something only if the placebo design balances. Same balance covariates (all placebo features,
squared terms, one-hot categoricals, index_week), fixed SMD denominators from the full placebo sample.

| version | estimand | auc | trimmed | max_abs_smd | worst_vr | ess | max_weight_share | held_out_smd | result |
|---|---|---|---|---|---|---|---|---|---|
| with score | ATT | 0.720 | 9 | 0.044 (spike5^2) | 0.907 (spike5^2) | 1085.1 vs 543.8 | 0.51% | -0.021 | PASS |
| with score | ATC | 0.720 | 6 | 0.050 (index_week) | 0.724 (days_since_active) | 1337.6 vs 706.2 | 0.56% | n/a | PASS |
| without score | ATT | 0.707 | 8 | 0.091 (prior_engagement_score) | 0.926 (prior_engagement_score) | 1200.9 vs 543.8 | 0.41% | -0.017 | PASS |
| without score | ATC | 0.707 | 13 | 0.144 (prior_engagement_score) | 0.823 (days_since_active) | 1637.3 vs 706.2 | 0.26% | n/a | FAIL |

## 3. Placebo results, with prior_engagement_score (decides the gate)

| method | estimate | interval_95 | se | interval | threshold | abs_over_threshold | result |
|---|---|---|---|---|---|---|---|
| AIPW (ATT, primary) | -0.082 | -0.460 to +0.280 | 0.192 | bootstrap percentile (1000 replicates) | 0.974 | 0.08 | PASS |
| IPW (ATT) | -0.331 | -0.954 to +0.068 | 0.248 | bootstrap percentile (1000 replicates) | 0.974 | 0.34 | PASS |
| Regression adjustment (ATT) | +0.221 | -0.125 to +0.558 | 0.170 | bootstrap percentile (1000 replicates) | 0.974 | 0.23 | PASS |
| Matching 1:1, caliper (ATT) | -0.050 | -0.604 to +0.504 | 0.283 | Abadie-Imbens SE | 0.974 | 0.05 | PASS |
| DiD, spike-anchored | +0.353 | +0.032 to +0.674 | 0.164 | Welch SE (change scores) | 0.974 | 0.36 | PASS |
| DiD, baseline-anchored | +0.471 | +0.165 to +0.777 | 0.156 | Welch SE (change scores) | 0.974 | 0.48 | PASS |
| Naive difference (reference) | +5.990 | +5.492 to +6.488 | 0.254 | Welch SE | 0.974 | 6.15 | FAIL |
| AIPW (ATC, secondary) | +0.004 | -0.218 to +0.247 | 0.124 | bootstrap percentile (1000 replicates) | 0.820 | 0.00 | PASS |

The ATC row uses its own threshold, 0.1 x SD of the placebo outcome among unexposed users = 0.820
(Change Log clarification (c), non-gating); against the exposed-SD threshold (0.974) it is at
0.00 of the threshold. Matching and regression adjustment use the ATT-trimmed exposed population, the
same as AIPW and IPW (clarification (a)). Matching: 2,816 of 2,816 eligible exposed users matched;
0 unmatched because of the caliper (0.2 x SD of logit e = 0.1814);
9 removed earlier by ATT trimming; 1,168 distinct controls used, maximum reuse 33.
The matching SE uses the Abadie-Imbens (2006) form, which treats e(x) as known rather than estimated (clarification (e));
the internal review's simulation (400 replications, n = 2,000, overlap similar to this design) found SE/SD
0.96 to 1.06 and 95% interval coverage 91.2% to 97.5%.

## 4. Placebo results, without prior_engagement_score (diagnostic)

| method | estimate | interval_95 | se | threshold | abs_over_threshold | result |
|---|---|---|---|---|---|---|
| AIPW (ATT, primary) | +0.689 | +0.301 to +1.082 | 0.202 | 0.974 | 0.71 | PASS |
| IPW (ATT) | +0.566 | +0.054 to +0.956 | 0.233 | 0.974 | 0.58 | PASS |
| Regression adjustment (ATT) | +0.746 | +0.377 to +1.134 | 0.189 | 0.974 | 0.77 | PASS |
| Matching 1:1, caliper (ATT) | +0.668 | +0.110 to +1.226 | 0.285 | 0.974 | 0.69 | PASS |
| DiD, spike-anchored | +0.363 | +0.042 to +0.684 | 0.164 | 0.974 | 0.37 | PASS |
| DiD, baseline-anchored | +0.483 | +0.177 to +0.789 | 0.156 | 0.974 | 0.50 | PASS |
| Naive difference (reference) | +5.990 | +5.492 to +6.488 | 0.254 | 0.974 | 6.15 | FAIL |
| AIPW (ATC, secondary) | +0.850 | +0.546 to +1.107 | 0.140 | 0.820 | 1.04 | FAIL |

Matching: 2,817 of 2,817 matched; 0 unmatched because of the caliper.

**Reading the two versions.**

- ATT methods: none fails in either version, so the Change Log caveat is not triggered for the gated methods.
- Secondary ATC: AIPW (ATC) fails only without the score (+0.850 vs 0.820), and the without-score ATC design leaves the score itself imbalanced (Section 2). This is recorded as a caveat for the ATC and for the Phase 7 run without the score.
- The score carries real adjustment weight: dropping it moves AIPW (ATT) from -0.082 to +0.689
  (+0.771 sessions, 0.79 of the threshold), and weighting on the activity features alone leaves
  the score at SMD +0.091 (ATT) and +0.144 (ATC) (Section 2). The score therefore holds engagement
  information beyond the placebo activity features.
- Two readings of that, which pre-period data cannot separate: (a) the score is a long-run engagement measure that the
  14-day placebo activity window captures only partly, in which case adjusting for it is correct; (b) the score was computed
  after day -14 and partly contains the placebo-outcome period (days -14 to -8), in which case the with-score placebo is
  optimistic. Under (b) the without-score version is an alternative check (not a guaranteed bound; Change Log correction to interpretation rule 2): its ATT estimates are +0.689 (AIPW)
  to +0.746 (largest), all inside the threshold. Phase 3 found the score tracks long-run activity more
  than the recent burst (reading a). The real-outcome analogue of (b), a score computed after day 0, is the Phase 7
  without-score run.

## 5. Known-effect code check (not a gate)

tau = 2.0 added to the placebo outcome of exposed users only. Each estimator should return tau plus its placebo
estimate. Largest absolute recovered minus expected: 4.4e-16 sessions.

| version | method | placebo_estimate | expected | recovered | recovered_minus_expected |
|---|---|---|---|---|---|
| with score | AIPW (ATT, primary) | -0.0824 | +1.9176 | +1.9176 | -2.2e-16 |
| with score | IPW (ATT) | -0.3310 | +1.6690 | +1.6690 | +0.0e+00 |
| with score | Regression adjustment (ATT) | +0.2208 | +2.2208 | +2.2208 | +0.0e+00 |
| with score | Matching 1:1, caliper (ATT) | -0.0501 | +1.9499 | +1.9499 | +0.0e+00 |
| with score | DiD, spike-anchored | +0.3530 | +2.3530 | +2.3530 | +0.0e+00 |
| with score | DiD, baseline-anchored | +0.4710 | +2.4710 | +2.4710 | +0.0e+00 |
| with score | Naive difference (reference) | +5.9898 | +7.9898 | +7.9898 | +0.0e+00 |
| with score | AIPW (ATC, secondary) | +0.0040 | +2.0040 | +2.0040 | -4.4e-16 |
| without score | AIPW (ATT, primary) | +0.6891 | +2.6891 | +2.6891 | +4.4e-16 |
| without score | IPW (ATT) | +0.5658 | +2.5658 | +2.5658 | +0.0e+00 |
| without score | Regression adjustment (ATT) | +0.7463 | +2.7463 | +2.7463 | +4.4e-16 |
| without score | Matching 1:1, caliper (ATT) | +0.6677 | +2.6677 | +2.6677 | +0.0e+00 |
| without score | DiD, spike-anchored | +0.3634 | +2.3634 | +2.3634 | +0.0e+00 |
| without score | DiD, baseline-anchored | +0.4833 | +2.4833 | +2.4833 | -4.4e-16 |
| without score | Naive difference (reference) | +5.9898 | +7.9898 | +7.9898 | +0.0e+00 |
| without score | AIPW (ATC, secondary) | +0.8496 | +2.8496 | +2.8496 | +0.0e+00 |

The check confirms the wiring (each estimator compares the right groups and the right outcome); it does not test
identification. Recovery of a known effect under confounding is tested on synthetic data in `src/test_estimators.py`
(naive estimate biased; IPW, regression, AIPW, matching recover tau; AIPW stays close to tau when either the outcome
model or the propensity model is misspecified).

## 6. Bootstrap

Full pipeline per replicate: stratified resample within exposed and within unexposed users (Change Log clarification
(b)), refit of the propensity
model (spline knots recomputed) and of the outcome models, trimming and weights reapplied. 1000 replicates per
version, seed 20261208, replicate seeds from `SeedSequence(seed).spawn(n)` (results do not depend on the number of
workers). Wall-clock runtime is machine-dependent, so it is written to `outputs/phase5/runtime_log.json` rather than
to this report (keeps the report byte-reproducible).
Failed replicates: 0 and 0. Re-trimming (Change Log 15.1 clarification (5)): each
replicate reapplies the common-support rule, so the exposed users trimmed per replicate range from 0 to 91
(median 10; with-score version); this mainly widens observed-mean intervals. Each replicate also records the counterfactual mean for
included exposed users (mean Y among them minus the AIPW ATT), the relative lift, the paired differences AIPW minus IPW
and AIPW minus regression adjustment, and both DiD estimates, so Phase 6 takes every derived CI from the same
replicates (Change Log, estimator agreement and relative lift). Matching uses Abadie-Imbens SEs, not the bootstrap
(plan Locked Decision 3). DiD intervals in this report use Welch SEs on change scores, unweighted, on the ATT-trimmed
population (plan Change Log 2026-12-08, superseding clarification (d)).

## 7. Limitations (plan Section 11.2)

- Actual exposure depended on the day -5 to -1 spike. The placebo reproduces the pipeline, including a spike-analog
  family (days -19 to -15), but no targeting decision was made on that analog, so the placebo tests the handling of
  level, consistency, and trend confounding, not confounding by the real spike. A placebo window inside the real spike
  would fail by design.
- The placebo outcome window (days -14 to -8) lies before the real spike; the real outcome follows it, where the spike's
  fade (regression to the mean) is largest.
- DiD is supporting context, not a formal lower bound or bracket (plan Change Log, interpretation rule 3). Spike-anchored placebo DiD: +0.353 (+0.032 to
  +0.674); baseline-anchored: +0.471 (+0.165 to +0.777).
  Both placebo DiD estimates have CIs excluding zero (+0.35, +0.47), which indicates a pre-trend: exposed users' activity was already growing faster before the placebo index (Phase 2 pre-spike trend +0.088 vs +0.056 sessions/day per week). The real DiD estimates will carry this differential trend, so they are reported as supporting context, not as bounds; the Phase 6 reconciliation states this next to each DiD row.
  Plan Section 11.3 expected the spike-anchored DiD to understate the effect; given this pre-trend it is not treated as a
  clean lower bound.
- **DiD population change (the only intended change to Phase 5 numbers).** The Change Log entry superseding
  clarification (d) moves DiD to the ATT-trimmed population (9 exposed users dropped in the with-score
  design). With-score values, ATT-trimmed vs the superseded full-sample values:
  DiD, spike-anchored +0.353 (+0.032 to +0.674) vs +0.346 (+0.025 to +0.667); DiD, baseline-anchored +0.471 (+0.165 to +0.777) vs +0.481 (+0.175 to +0.787).
  Every other Phase 5 number is unchanged. File: `outputs/phase5/did_population_comparison.csv`.
- The pass rule is the threshold, not the CI (plan Section 11): with n = 5,000 an interval can exclude zero for a trivially
  small bias. DiD, spike-anchored: interval +0.032 to +0.674 excludes zero, estimate at 0.36 of the threshold; DiD, baseline-anchored: interval +0.165 to +0.777 excludes zero, estimate at 0.48 of the threshold (with-score version).
- Methods that fail the placebo stay in the Phase 6 reconciliation table, labeled as failing. None of the six gated methods fails in the with-score version (the naive reference fails, as expected).

## 8. Primary estimator decision

**AIPW is confirmed as the primary estimator.** It passes the placebo in the with-score version (|-0.082| <= 0.974) and the Phase 4 ATT design gate passed (recomputed here: PASS).

Files: `outputs/phase5/placebo_results.csv`, `placebo_design_balance.csv`, `known_effect_check.csv`, `placebo_windows.csv`,
`placebo_firewall.csv`, `matching_details.csv`, `did_population_comparison.csv`, `bootstrap_with_score.csv`, `bootstrap_without_score.csv`,
`placebo_forest.png`, `phase5_summary.json`, `runtime_log.json`.

**No real outcome (day 0 onward) has been accessed.**
