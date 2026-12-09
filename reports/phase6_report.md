# Phase 6 Report: Estimation

Primary estimator and all specifications were fixed before the outcome was accessed (see plan Change Log).

Outcome: total sessions, days 0 to +6. Plan reference: Section 12 (Phase 6) and the Change Log entries of 2026-12-08
(implementation clarifications (a) to (e); estimator agreement and relative lift).

## 1. Gate statement

| Prerequisite | Result |
|---|---|
| Phase 4 ATT design gate (recomputed on the real features) | PASS |
| Phase 4 ATC design gate (recomputed) | PASS |
| Phase 5: AIPW confirmed as primary (placebo -0.082 vs threshold 0.974) | YES |

Estimand: **ATT**. ATT trimming drops 8 of 2,825 exposed users (0.28%); 2,817 are
included. The estimates follow the pre-registered pipeline (`outputs/phase4/model_spec.json`, `src/estimators.py`).

## 2. Primary result

**AIPW ATT: +3.913 sessions per included exposed user over the 7-day window (95% CI +3.461 to +4.358; bootstrap percentile,
1000 replicates, full refit, group-stratified, seed 20261208).**

## 3. Secondary result

AIPW ATC: +3.235 sessions per included unexposed user (95% CI +2.970 to +3.524). ATC trimming drops 12 of 2,175 unexposed users (0.55%).

## 4. Reconciliation (supporting estimates)

| block | method | estimate | ci_95 | interval | adjusts_for | placebo_note |
|---|---|---|---|---|---|---|
| estimators | Naive difference | +10.315 | +9.768 to +10.862 | Welch SE | nothing (difference in means) | Phase 5 placebo +5.990: FAIL |
| estimators | Regression adjustment (ATT) | +3.922 | +3.566 to +4.296 | bootstrap percentile, 1000 replicates | pre-period features and index week, through a linear outcome model fit on unexposed users | Phase 5 placebo +0.221: PASS |
| estimators | Matching 1:1 on logit e, caliper (ATT) | +3.961 | +3.389 to +4.532 | Abadie-Imbens SE | propensity score e(x) from the pre-period features: nearest unexposed user on logit e | Phase 5 placebo -0.050: PASS |
| estimators | IPW, ATT weights | +3.789 | +3.103 to +4.146 | bootstrap percentile, 1000 replicates | propensity score e(x): unexposed users weighted by e/(1-e) | Phase 5 placebo -0.331: PASS |
| estimators | AIPW (ATT, primary) | +3.913 | +3.461 to +4.358 | bootstrap percentile, 1000 replicates | both: propensity weights and the linear outcome model (doubly robust) | Phase 5 placebo -0.082: PASS |
| DiD, supporting context | DiD, spike-anchored (supporting context) | +2.738 | +2.353 to +3.123 | Welch SE | stable user differences, using the sum over days -7 to -1 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.353: PASS; placebo interval +0.032 to +0.674 indicates a pre-trend this estimate carries; not a formal bound |
| DiD, supporting context | DiD, baseline-anchored (supporting context) | +4.587 | +4.296 to +4.878 | Welch SE | stable user differences, using 7 x the mean of days -28 to -6 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.471: PASS; placebo interval +0.165 to +0.777 indicates a pre-trend this estimate carries; not a formal bound |

Matching: 2,817 of 2,817 eligible exposed users matched; 0 unmatched because of the caliper
(0.2 x SD of logit e = 0.1846); 1,151 distinct controls, maximum reuse 23. The matching SE
uses the Abadie-Imbens (2006) form, which treats e(x) as known (Change Log clarification (e)). Matching and regression
adjustment use the ATT-trimmed exposed population (clarification (a)). The DiD estimates are unweighted, on the same
ATT-trimmed population, with Welch SEs (Change Log entry superseding clarification (d)).

**DiD caveat (Change Log interpretation rule 3).** The DiD estimates are supporting context, not a formal lower bound or
bracket. On the ATT-trimmed population, the Phase 5 placebo DiD estimates were +0.35 (spike-anchored,
+0.032 to +0.674) and +0.47 (baseline-anchored, +0.165 to +0.777); on the
full sample they were +0.35 and +0.48. Both intervals exclude zero, which indicates a
pre-trend: the DiD estimates carry a differential trend between groups. They are not tested for agreement (Change Log).
The result to cite is the primary AIPW estimate with its interval: +3.913 (95% CI +3.461 to +4.358).

Figure: `outputs/phase6/reconciliation.png`.

## 5. Estimator agreement (Change Log, fixed before unlock)

| comparison | difference | ci_95 | test | result | material |
|---|---|---|---|---|---|
| AIPW minus IPW, ATT weights | +0.123 | -0.035 to +0.576 | paired bootstrap of the difference (same replicates) | agree | n/a (agree) |
| AIPW minus Regression adjustment (ATT) | -0.010 | -0.264 to +0.283 | paired bootstrap of the difference (same replicates) | agree | n/a (agree) |
| AIPW minus Matching 1:1 on logit e, caliper (ATT) | -0.048 | -0.894 to +0.798 | z-test, sqrt(SE_AIPW^2 + SE_match^2); z = -0.11; lenient (ignores positive correlation) | agree | n/a (agree) |

0 of 3 comparisons disagree statistically; 0 are material. Rule: a comparison disagrees if its 95% interval excludes
zero (bootstrap) or abs(z) > 1.96 (matching, lenient). A disagreement is material only if abs(difference) >
0.1 x SD of Y among included exposed users = 0.1 x 10.942 = **1.094** (Change Log, agreement-test
materiality and investigation protocol); non-material disagreements are reported as such. A material disagreement
triggers the three pre-set diagnostics (Section 5a). The primary estimator is not switched in any case.

No disagreement is material, so the investigation diagnostics were not triggered.


## 6. Lifts

| Quantity | Estimate | 95% CI (same bootstrap replicates) |
|---|---|---|
| Absolute lift (AIPW ATT), sessions per included exposed user over the 7-day window | +3.913 | +3.461 to +4.358 |
| Observed mean Y, included exposed users | 25.591 | 25.039 to 25.941 |
| Counterfactual mean Y(0), same users (observed mean minus ATT) | 21.679 | 21.073 to 22.135 |
| Relative lift, ATT / counterfactual mean | +18.05% | +15.83% to +20.48% |
| Total incremental sessions, ATT x 2,817 included exposed users | +11,022 | +9,749 to +12,277 |

The incremental-sessions interval scales the ATT interval by the fixed included count. Figure:
`outputs/phase6/observed_vs_counterfactual.png`.

**Re-trimming inside the bootstrap (Change Log 15.1 clarification (5)).** Each replicate refits e(x) and reapplies the
common-support rule, so the number of exposed users trimmed varies across replicates: minimum 0, median
18, maximum 124 (full sample: 8). Correlation of the trimmed count with the replicate's
observed mean: -0.47; with the replicate's ATT: -0.13. The variation mainly widens the
observed-mean and counterfactual-mean intervals; the pre-registered intervals above include it and are not altered.

## Files

`outputs/phase6/`: reconciliation.csv, agreement.csv, lifts.json, bootstrap.csv, matching.json,
reconciliation.png, observed_vs_counterfactual.png, runtime_log.json (wall-clock, machine-dependent).

Interpretation rules (plan Change Log, fixed before unlock): the with-score AIPW ATT is the primary result; the
without-score ATT (Phase 7) is an alternative estimate, not a guaranteed upper bound (Change Log correction to
interpretation rule 2); the DiD estimates are supporting context with the pre-trend caveat;
the primary interval, not only gate results, is what gets cited.

Primary estimator and all specifications were fixed before the outcome was accessed (see plan Change Log).
