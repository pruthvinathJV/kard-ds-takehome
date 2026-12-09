# Phase 6 Dry Run (placebo outcome)

**DRY RUN.** Placebo features and placebo outcome from Phase 5 replace the real inputs. No real outcome (day 0 onward) has been accessed. A known effect tau = 2.0 was added to exposed users' placebo outcome (code check).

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

**AIPW ATT: +1.918 sessions per included exposed user over the 7-day window (95% CI +1.540 to +2.280; bootstrap percentile,
1000 replicates, full refit, group-stratified, seed 20261208).**

## 3. Secondary result

AIPW ATC: +2.004 sessions per included unexposed user (95% CI +1.782 to +2.247). ATC trimming drops 6 of 2,175 unexposed users (0.28%).

## 4. Reconciliation (supporting estimates)

| block | method | estimate | ci_95 | interval | adjusts_for | placebo_note |
|---|---|---|---|---|---|---|
| estimators | Naive difference | +7.990 | +7.492 to +8.488 | Welch SE | nothing (difference in means) | Phase 5 placebo +5.990: FAIL |
| estimators | Regression adjustment (ATT) | +2.221 | +1.875 to +2.558 | bootstrap percentile, 1000 replicates | pre-period features and index week, through a linear outcome model fit on unexposed users | Phase 5 placebo +0.221: PASS |
| estimators | Matching 1:1 on logit e, caliper (ATT) | +1.950 | +1.396 to +2.504 | Abadie-Imbens SE | propensity score e(x) from the pre-period features: nearest unexposed user on logit e | Phase 5 placebo -0.050: PASS |
| estimators | IPW, ATT weights | +1.669 | +1.046 to +2.068 | bootstrap percentile, 1000 replicates | propensity score e(x): unexposed users weighted by e/(1-e) | Phase 5 placebo -0.331: PASS |
| estimators | AIPW (ATT, primary) | +1.918 | +1.540 to +2.280 | bootstrap percentile, 1000 replicates | both: propensity weights and the linear outcome model (doubly robust) | Phase 5 placebo -0.082: PASS |
| DiD, supporting context | DiD, spike-anchored (supporting context) | +2.353 | +2.032 to +2.674 | Welch SE | stable user differences, using the sum over days -21 to -15 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.353: PASS; placebo interval +0.032 to +0.674 indicates a pre-trend this estimate carries; not a formal bound |
| DiD, supporting context | DiD, baseline-anchored (supporting context) | +2.471 | +2.165 to +2.777 | Welch SE | stable user differences, using 7 x the mean of days -28 to -20 as the pre value; no covariates; ATT-trimmed population | Phase 5 placebo +0.471: PASS; placebo interval +0.165 to +0.777 indicates a pre-trend this estimate carries; not a formal bound |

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
The result to cite is the primary AIPW estimate with its interval: +1.918 (95% CI +1.540 to +2.280).

Figure: `outputs/phase6_dryrun_known_effect/reconciliation.png`.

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

No disagreement is material, so the investigation diagnostics were not triggered.


## 6. Lifts

| Quantity | Estimate | 95% CI (same bootstrap replicates) |
|---|---|---|
| Absolute lift (AIPW ATT), sessions per included exposed user over the 7-day window | +1.918 | +1.540 to +2.280 |
| Observed mean Y, included exposed users | 22.385 | 21.974 to 22.735 |
| Counterfactual mean Y(0), same users (observed mean minus ATT) | 20.468 | 19.966 to 20.967 |
| Relative lift, ATT / counterfactual mean | +9.37% | +7.36% to +11.32% |
| Total incremental sessions, ATT x 2,816 included exposed users | +5,400 | +4,337 to +6,421 |

The incremental-sessions interval scales the ATT interval by the fixed included count. Figure:
`outputs/phase6_dryrun_known_effect/observed_vs_counterfactual.png`.

**Re-trimming inside the bootstrap (Change Log 15.1 clarification (5)).** Each replicate refits e(x) and reapplies the
common-support rule, so the number of exposed users trimmed varies across replicates: minimum 0, median
10, maximum 91 (full sample: 9). Correlation of the trimmed count with the replicate's
observed mean: -0.29; with the replicate's ATT: +0.05. The variation mainly widens the
observed-mean and counterfactual-mean intervals; the pre-registered intervals above include it and are not altered.

## 7. Known-effect recovery (code check)

tau = 2.0 added to exposed users' placebo outcome. Each estimator should return tau plus its placebo estimate; the
counterfactual mean should not change. Largest absolute recovered minus expected: 4.4e-16.

| quantity | placebo_estimate | expected | recovered | recovered_minus_expected |
|---|---|---|---|---|
| Naive difference | +5.9898 | +7.9898 | +7.9898 | +0.0e+00 |
| Regression adjustment (ATT) | +0.2208 | +2.2208 | +2.2208 | +0.0e+00 |
| Matching 1:1 on logit e, caliper (ATT) | -0.0501 | +1.9499 | +1.9499 | +0.0e+00 |
| IPW, ATT weights | -0.3310 | +1.6690 | +1.6690 | +0.0e+00 |
| AIPW (ATT, primary) | -0.0824 | +1.9176 | +1.9176 | -2.2e-16 |
| DiD, spike-anchored (supporting context) | +0.3530 | +2.3530 | +2.3530 | +0.0e+00 |
| DiD, baseline-anchored (supporting context) | +0.4710 | +2.4710 | +2.4710 | +0.0e+00 |
| AIPW (ATC, secondary) | +0.0040 | +2.0040 | +2.0040 | -4.4e-16 |
| Counterfactual mean (should not change) | +20.4677 | +20.4677 | +20.4677 | +0.0e+00 |

## Files

`outputs/phase6_dryrun_known_effect/`: reconciliation.csv, agreement.csv, lifts.json, bootstrap.csv, matching.json,
reconciliation.png, observed_vs_counterfactual.png, runtime_log.json (wall-clock, machine-dependent).

Interpretation rules (plan Change Log, fixed before unlock): the with-score AIPW ATT is the primary result; the
without-score ATT (Phase 7) is an alternative estimate, not a guaranteed upper bound (Change Log correction to
interpretation rule 2); the DiD estimates are supporting context with the pre-trend caveat;
the primary interval, not only gate results, is what gets cited.

No real outcome (day 0 onward) has been accessed.
