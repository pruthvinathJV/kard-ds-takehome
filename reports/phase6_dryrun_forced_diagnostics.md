# Phase 6 Dry Run (placebo outcome)

**DRY RUN.** Placebo features and placebo outcome from Phase 5 replace the real inputs. No real outcome (day 0 onward) has been accessed.

Outcome: placebo outcome, total sessions, days -14 to -8. Plan reference: Section 12 (Phase 6) and the Change Log entries of 2026-12-08
(implementation clarifications (a) to (e); estimator agreement and relative lift).

## 1. Gate statement

| Prerequisite | Result |
|---|---|
| Phase 4 ATT design gate (recomputed on the real features) | PASS |
| Phase 4 ATC design gate (recomputed) | PASS |
| Phase 5: AIPW confirmed as primary (placebo -0.082 vs threshold 0.974) | YES |

Estimand: **ATT**. ATT trimming drops 9 of 2,825 exposed users (0.32%); 2,816 are
included. The estimates follow the pre-registered pipeline (`outputs/phase4/model_spec.json`, `src/estimators.py`).

## 2. Primary result

**AIPW ATT: -0.082 sessions per included exposed user over the 7-day window (95% CI -0.460 to +0.280; bootstrap percentile,
1000 replicates, full refit, group-stratified, seed 20261208).**

## 3. Secondary result

AIPW ATC: +0.004 sessions per included unexposed user (95% CI -0.218 to +0.247). ATC trimming drops 6 of 2,175 unexposed users (0.28%).

## 4. Reconciliation (supporting estimates)

| block | method | estimate | ci_95 | interval | adjusts_for | placebo_note |
|---|---|---|---|---|---|---|
| estimators | Naive difference | +5.990 | +5.492 to +6.488 | Welch SE | nothing (difference in means) | Phase 5 placebo +5.990: FAIL |
| estimators | Regression adjustment (ATT) | +0.221 | -0.125 to +0.558 | bootstrap percentile, 1000 replicates | pre-period features and index week, through a linear outcome model fit on unexposed users | Phase 5 placebo +0.221: PASS |
| estimators | Matching 1:1 on logit e, caliper (ATT) | -0.050 | -0.604 to +0.504 | Abadie-Imbens SE | propensity score e(x) from the pre-period features: nearest unexposed user on logit e | Phase 5 placebo -0.050: PASS |
| estimators | IPW, ATT weights | -0.331 | -0.954 to +0.068 | bootstrap percentile, 1000 replicates | propensity score e(x): unexposed users weighted by e/(1-e) | Phase 5 placebo -0.331: PASS |
| estimators | AIPW (ATT, primary) | -0.082 | -0.460 to +0.280 | bootstrap percentile, 1000 replicates | both: propensity weights and the linear outcome model (doubly robust) | Phase 5 placebo -0.082: PASS |
| DiD, supporting context | DiD, spike-anchored (supporting context) | +0.353 | +0.032 to +0.674 | Welch SE | stable user differences, using the sum over days -21 to -15 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.353: PASS; placebo interval +0.032 to +0.674 indicates a pre-trend this estimate carries; not a formal bound |
| DiD, supporting context | DiD, baseline-anchored (supporting context) | +0.471 | +0.165 to +0.777 | Welch SE | stable user differences, using 7 x the mean of days -28 to -20 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.471: PASS; placebo interval +0.165 to +0.777 indicates a pre-trend this estimate carries; not a formal bound |

Matching: 2,816 of 2,816 eligible exposed users matched; 0 unmatched because of the caliper
(0.2 x SD of logit e = 0.1814); 1,168 distinct controls, maximum reuse 33. The matching SE
uses the Abadie-Imbens (2006) form, which treats e(x) as known (Change Log clarification (e)). Matching and regression
adjustment use the ATT-trimmed exposed population (clarification (a)). The DiD estimates are unweighted, on the same
ATT-trimmed population, with Welch SEs (Change Log entry superseding clarification (d)).

**DiD caveat (Change Log interpretation rule 3).** The DiD estimates are supporting context, not a formal lower bound or
bracket. On the ATT-trimmed population, the Phase 5 placebo DiD estimates were +0.35 (spike-anchored,
+0.032 to +0.674) and +0.47 (baseline-anchored, +0.165 to +0.777); on the
full sample they were +0.35 and +0.48. Both intervals exclude zero, which indicates a
pre-trend: the DiD estimates carry a differential trend between groups. They are not tested for agreement (Change Log).
The result to cite is the primary AIPW estimate with its interval: -0.082 (95% CI -0.460 to +0.280).

Figure: `outputs/phase6_dryrun_forced_diagnostics/reconciliation.png`.

## 5. Estimator agreement (Change Log, fixed before unlock)

| comparison | difference | ci_95 | test | result | material |
|---|---|---|---|---|---|
| AIPW minus IPW, ATT weights | +0.249 | +0.048 to +0.668 | paired bootstrap of the difference (same replicates) | disagree | no |
| AIPW minus Regression adjustment (ATT) | -0.303 | -0.538 to -0.094 | paired bootstrap of the difference (same replicates) | disagree | no |
| AIPW minus Matching 1:1 on logit e, caliper (ATT) | -0.032 | -0.702 to +0.638 | z-test, sqrt(SE_AIPW^2 + SE_match^2); z = -0.09; lenient (ignores positive correlation) | agree | n/a (agree) |

2 of 3 comparisons disagree statistically; 0 are material. Rule: a comparison disagrees if its 95% interval excludes
zero (bootstrap) or abs(z) > 1.96 (matching, lenient). A disagreement is material only if abs(difference) >
0.1 x SD of Y among included exposed users = 0.1 x 9.704 = **0.970** (Change Log, agreement-test
materiality and investigation protocol); non-material disagreements are reported as such. A material disagreement
triggers the three pre-set diagnostics (Section 5a). The primary estimator is not switched in any case.

### 5a. Investigation diagnostics (Change Log protocol)

Run because the diagnostics were forced with `--force-diagnostics` (code-path check; no disagreement is material). The primary estimator does not change.

(a) Control weights capped at their 99th percentile:

| estimator | uncapped | capped | change | cap_value | n_controls_capped |
|---|---|---|---|---|---|
| IPW | -0.331 | +0.007 | +0.338 | 6.736 | 22 |
| AIPW | -0.082 | -0.049 | +0.033 | 6.736 | 22 |

(b) Estimates within propensity-score quintiles (quintiles of e among included exposed users; ATT-weighted average =
exposed-share weighted):

| bin | e_range | n_exposed | n_controls | control_ess | aipw | ipw | reg_adj | aipw_minus_ipw | aipw_minus_reg_adj |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.076 to 0.488 | 563 | 1073 | 878.8 | +0.160 | +0.192 | -0.122 | -0.032 | +0.282 |
| 2 | 0.488 to 0.597 | 563 | 457 | 449.7 | +0.093 | +0.029 | -0.639 | +0.065 | +0.732 |
| 3 | 0.598 to 0.690 | 563 | 340 | 335.6 | +0.124 | +0.243 | -0.054 | -0.120 | +0.177 |
| 4 | 0.690 to 0.775 | 563 | 189 | 186.1 | -0.142 | +0.170 | +0.708 | -0.312 | -0.850 |
| 5 | 0.775 to 0.936 | 564 | 116 | 100.2 | -0.525 | -0.890 | +1.208 | +0.365 | -1.733 |
| ATT-weighted average |  | 2816 | 2175 |  | -0.058 | -0.051 | +0.221 | -0.007 | -0.279 |

(c) Outcome model refit with squared terms of config.SQUARED_TERMS:

| estimator | linear_outcome_model | with_squared_terms | change | squared_terms |
|---|---|---|---|---|
| AIPW | -0.082 | -0.034 | +0.049 | baseline_sq, spike5_sq, pre28_sq, prior_engagement_score_sq |
| Regression adjustment | +0.221 | -0.018 | -0.239 | baseline_sq, spike5_sq, pre28_sq, prior_engagement_score_sq |


## 6. Lifts

| Quantity | Estimate | 95% CI (same bootstrap replicates) |
|---|---|---|
| Absolute lift (AIPW ATT), sessions per included exposed user over the 7-day window | -0.082 | -0.460 to +0.280 |
| Observed mean Y, included exposed users | 20.385 | 19.974 to 20.735 |
| Counterfactual mean Y(0), same users (observed mean minus ATT) | 20.468 | 19.966 to 20.967 |
| Relative lift, ATT / counterfactual mean | -0.40% | -2.22% to +1.39% |
| Total incremental sessions, ATT x 2,816 included exposed users | -232 | -1,295 to +789 |

The incremental-sessions interval scales the ATT interval by the fixed included count. Figure:
`outputs/phase6_dryrun_forced_diagnostics/observed_vs_counterfactual.png`.

**Re-trimming inside the bootstrap (Change Log 15.1 clarification (5)).** Each replicate refits e(x) and reapplies the
common-support rule, so the number of exposed users trimmed varies across replicates: minimum 0, median
10, maximum 91 (full sample: 9). Correlation of the trimmed count with the replicate's
observed mean: -0.29; with the replicate's ATT: +0.05. The variation mainly widens the
observed-mean and counterfactual-mean intervals; the pre-registered intervals above include it and are not altered.

## 7. Dry-run check: reproduction of Phase 5

Every placebo number from the same estimation code, compared with `outputs/phase5/placebo_results.csv` (with-score
version). Largest absolute difference across estimates and interval bounds: 0.0e+00.

| method | phase5_estimate | phase6_estimate | max_abs_diff |
|---|---|---|---|
| Naive difference | +5.9898 | +5.9898 | 0.0e+00 |
| Regression adjustment (ATT) | +0.2208 | +0.2208 | 0.0e+00 |
| Matching 1:1 on logit e, caliper (ATT) | -0.0501 | -0.0501 | 0.0e+00 |
| IPW, ATT weights | -0.3310 | -0.3310 | 0.0e+00 |
| AIPW (ATT, primary) | -0.0824 | -0.0824 | 0.0e+00 |
| DiD, spike-anchored (supporting context) | +0.3530 | +0.3530 | 0.0e+00 |
| DiD, baseline-anchored (supporting context) | +0.4710 | +0.4710 | 0.0e+00 |
| AIPW (ATC, secondary) | +0.0040 | +0.0040 | 0.0e+00 |

## Files

`outputs/phase6_dryrun_forced_diagnostics/`: reconciliation.csv, agreement.csv, lifts.json, bootstrap.csv, matching.json,
diagnostic_capped.csv, diagnostic_bins.csv, diagnostic_squared.csv, reconciliation.png, observed_vs_counterfactual.png, runtime_log.json (wall-clock, machine-dependent).

Interpretation rules (plan Change Log, fixed before unlock): the with-score AIPW ATT is the primary result; the
without-score ATT (Phase 7) is an alternative estimate, not a guaranteed upper bound (Change Log correction to
interpretation rule 2); the DiD estimates are supporting context with the pre-trend caveat;
the primary interval, not only gate results, is what gets cited.

No real outcome (day 0 onward) has been accessed.
