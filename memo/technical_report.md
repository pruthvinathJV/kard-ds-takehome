# Effect of ad exposure on 7-day app sessions: technical report

Question: did exposure to a non-randomized ad campaign (Feb 1 to 14, 2026) cause more app sessions in the 7 days starting on the exposure day?

Answer: yes. Among the 2,817 exposed users with comparable controls, exposure added **3.91 sessions per user (95% CI 3.46 to 4.36)**, an 18.0% lift (15.8% to 20.5%) over their counterfactual. The estimand is the ATT and the estimator is doubly robust AIPW, under a plan signed before analysis.

<img src="figures/workflow.png" style="width:95%">

## 1. The analysis, step by step

### Phases 0 and 1: question and data integrity

The primary estimand is the ATT, the effect on the users the campaign reached. The ATC, the effect of reaching today's unexposed users, is secondary and was estimated only because it passed its own design gate. The ATE was not attempted: it needs unexposed heavy users, who are scarce. Day 0 is the exposure date, or the assigned index date for unexposed users. The outcome is sessions on days 0 to +6.

The data cover 5,000 users (2,825 exposed) from day -28 to day +14. All 29 integrity checks passed; sessions are skewed but not concentrated, and no user is dormant. One field failed: 732 users have activity before their signup date, at 92.5% of their post-signup level. The plan's rule (50% or more) declared the date unreliable, so there is no tenure feature, sessions are kept as recorded, and Phase 7 reruns without these users, who are evenly split between groups.

### Phase 2: how targeting worked

Exposed users were heavier users before day 0: 24 of 27 pre-period covariates differ by an SMD of 0.1 or more, led by the engagement score (0.75) and 28-day sessions (0.74). Both groups step up on day -5 and stay high through day -1, by 24.4% over the earlier mean for exposed users and 15.6% for unexposed users. Because unexposed users spike on the same day, the ads did not cause the spike; the index date marks a moment of elevated activity in both groups, as a targeting evaluation would. Level drives most of the separation; the relative spike is secondary (SMD 0.23).

Gate A, on whether unexposed index dates are fair comparison moments, passed: index-day SMD 0.045, largest daily share gap 1.45 percentage points, same spike start day. A naive comparison therefore mixes the ad effect with heavier baseline use and with the fade of a short spike, and the design must condition on both.

<img src="figures/pre_period_curves.png" style="width:95%">

### Phase 3: features and the leakage guard

Twenty-three features from days -28 to -1 cover level, spike (each of days -7 to -1 separately), recency, consistency, trend, calendar week, and the provided engagement score, country and device. The code raises an error if any feature window ends after day -1.

The engagement score has no documented timestamp. Its correlation with weekly sessions is 0.86 in the first three pre-period weeks and 0.83 in the last, so it tracks long-run use rather than the recent burst. It stays in the model as planned; because computation after day 0 cannot be tested, Phase 7 drops it as a check.

### Phase 4: propensity design and balance

A logistic propensity model with natural cubic splines on 18 features (AUC 0.72) passed both design gates on the first attempt, so the planned fallbacks were not needed. Common support trimmed 8 exposed users (0.3%), well under the 10% that would change the estimand's label.

| Gate criterion (32 covariates and squared terms) | ATT weights | ATC weights | Rule |
|---|---|---|---|
| Largest absolute SMD | 0.04 | 0.04 | below 0.1 |
| Worst variance ratio | 0.93 | 0.78 | 0.5 to 2 |
| Effective sample size of the weighted group | 1,083 of 2,175 | 1,332 of 2,825 | at least 25% |
| Largest single weight share | 0.6% | 0.6% | at most 1% |
| Held-out feature (max daily sessions), SMD | -0.02 | not required | below 0.1 |

The held-out check is weak by construction: max daily sessions is largely predicted by the other features (R² 0.91).

### Phase 5: placebo and method choice

The placebo moves day 0 to day -14, rebuilds every feature from days -28 to -15, and estimates the effect on sessions in days -14 to -8, where the truth is zero. The pass rule is an absolute estimate within 0.1 SD of the placebo outcome (0.97 sessions), not the CI, because at n = 5,000 an interval can exclude zero for a trivial bias.

| Method | Placebo estimate | 95% CI | Result |
|---|---|---|---|
| AIPW (primary) | -0.08 | -0.46 to +0.28 | pass |
| IPW | -0.33 | -0.95 to +0.07 | pass |
| Regression adjustment | +0.22 | -0.12 to +0.56 | pass |
| Matching 1:1 on the propensity score, caliper | -0.05 | -0.60 to +0.50 | pass |
| DiD, spike-anchored | +0.35 | +0.03 to +0.67 | pass, CI excludes zero |
| DiD, baseline-anchored | +0.47 | +0.17 to +0.78 | pass, CI excludes zero |
| Naive difference | +5.99 | +5.49 to +6.49 | fail |

AIPW was confirmed as primary by the plan's rule (placebo and design gate passed) and was the most stable estimator in placebo diagnostics: capping control weights at their 99th percentile moved IPW by 0.34 and AIPW by 0.03, and regression adjustment diverged in the top propensity quintiles, where controls are scarce. DiD is context only: targeting on a short spike breaks parallel trends, and both placebo DiD intervals exclude zero, a sign of a pre-trend.

Without the engagement score, every placebo estimate shifts up (AIPW +0.69, still passing), so the score carries real adjustment weight. The placebo cannot test confounding by the real spike, because no targeting decision was made on its spike analog.

<div style="break-inside: avoid">

### Phase 6: estimation

With the design gates passed, the outcome was unlocked and the estimation script ran once. Intervals come from 1,000 bootstrap replicates that refit the whole pipeline, except matching (Abadie-Imbens SE) and the naive and DiD rows (Welch SE).

| Method | Adjusts for | Estimate | 95% CI | Placebo |
|---|---|---|---|---|
| Naive difference | nothing | +10.31 | 9.77 to 10.86 | fail |
| Regression adjustment | outcome model on pre-period features | +3.92 | 3.57 to 4.30 | pass |
| Matching 1:1 on the propensity score | propensity score | +3.96 | 3.39 to 4.53 | pass |
| IPW | propensity weights | +3.79 | 3.10 to 4.15 | pass |
| AIPW (primary) | both | +3.91 | 3.46 to 4.36 | pass |
| DiD, spike-anchored (context) | stable user differences | +2.74 | 2.35 to 3.12 | pre-trend |
| DiD, baseline-anchored (context) | stable user differences | +4.59 | 4.30 to 4.88 | pre-trend |

</div>

The naive comparison overstates the effect about 2.6 times. The pre-registered agreement tests found no disagreement; the largest gap, 0.12 sessions, is far below the 1.09-session materiality threshold. The DiD estimates fall below and above AIPW, as expected when one anchors on the spiked week and the other on the pre-spike baseline.

Exposed users averaged 25.59 sessions against a counterfactual of 21.68, which gives 11,022 incremental sessions (9,749 to 12,277). The secondary ATC is about +3.2 (3.0 to 3.5), the planning figure for users not reached today.

<img src="figures/reconciliation.png" style="width:95%">

<div style="break-inside: avoid">

### Phase 7: robustness

Each variant reruns the full pipeline and bootstrap; seven are gated.

| Variant | Estimate | 95% CI | Gated |
|---|---|---|---|
| Outcome on days +1 to +7 | 3.57 | 3.17 to 3.99 | yes |
| Outcome capped at 50 (pooled 99th percentile) | 3.86 | 3.42 to 4.31 | yes |
| Poisson outcome model | 3.95 | 3.47 to 4.45 | yes |
| Without the engagement score | 4.10 | 3.68 to 4.56 | yes |
| Trim propensity to 0.05 to 0.95 | 3.91 | 3.46 to 4.27 | yes |
| Trim propensity to 0.10 to 0.90 | 3.82 | 3.50 to 4.24 | yes |
| Overlap weights (overlap population, not the ATT) | 3.63 | 3.35 to 3.91 | yes |
| Without spike features | 3.96 | 3.58 to 4.35 | no |
| Leave one feature family out (7 runs) | 3.90 to 4.09 | | no |
| Excluding the 732 pre-signup users | 3.98 | 3.51 to 4.36 | no |
| Days +7 to +14 (persistence, descriptive) | 1.33 | 0.97 to 1.73 | no |

</div>

All seven gated variants keep a positive estimate with a CI above zero. The without-score estimate is an alternative, not an upper bound: a score computed after day 0 would bias it in an unknown direction. Dropping the spike features leaves them imbalanced (largest SMD 0.13) yet moves the estimate by 0.05, so the level and consistency features already carry that adjustment. The daily effect fades from 0.72 sessions on day 0 to -0.03 on day 14.

### Phase 7: sensitivity to hidden confounding

Unmeasured intent toward the promoted feature could drive both targeting and use. A Cinelli-Hazlett analysis on an OLS check model (outcome on exposure and the outcome-model features) gives an exposure coefficient of 3.64 (3.35 to 3.94). The implementation reproduces the published Darfur example. The robustness value is 28.9%: a hidden confounder would need to explain that share of the residual variance of both exposure and outcome to bring the coefficient to zero.

| Hidden confounder, relative to the engagement score | 1x | 2x | 3x |
|---|---|---|---|
| Bias-adjusted coefficient | 3.30 | 2.96 | 2.62 |
| 95% CI | 3.02 to 3.58 | 2.70 to 3.22 | 2.37 to 2.86 |

The plan's label, "robust to unobserved confounding", applies because the adjusted interval stays above zero at 1x the score. It describes the OLS check model, not the AIPW estimate. The second planned benchmark, 7-day sessions, is uninformative: given the level features its partial R² with exposure is 0.0001, so its bounds barely move because of collinearity (a post-hoc note).

<img src="figures/sensitivity_contour.png" style="width:70%">

### Phase 8: heterogeneity

Three contrasts were pre-specified, with Holm correction; segment estimates reuse the full-sample models.

| Segment | Exposed | Effective controls | ATT (95% CI) | Relative lift (descriptive) |
|---|---|---|---|---|
| Engagement, low third | 599 | 790 | 2.46 (2.09 to 2.83) | 23.2% |
| Engagement, middle third (descriptive) | 978 | 585 | 4.44 (3.98 to 4.91) | 25.5% |
| Engagement, high third | 1,240 | 289 | 4.20 (3.28 to 5.09) | 13.8% |
| Relative spike at or below median | 1,323 | 650 | 3.29 (2.80 to 3.79) | 15.9% |
| Relative spike above median | 1,494 | 485 | 4.46 (3.75 to 5.08) | 19.8% |
| Exposure week 1 (Feb 1 to 7) | 1,367 | 526 | 4.11 (3.42 to 4.86) | 19.0% |
| Exposure week 2 (Feb 8 to 14) | 1,450 | 559 | 3.72 (3.13 to 4.25) | 17.1% |

| Pre-specified contrast | Difference (95% CI) | Holm p |
|---|---|---|
| Engagement: high minus low third | +1.74 (0.72 to 2.69) | 0.0145 |
| Relative spike: above minus at or below median | +1.16 (0.32 to 1.93) | 0.0501 |
| Exposure week: 1 minus 2 | +0.39 (-0.45 to 1.38) | 0.5010 |

- Absolute and relative scales disagree. The high engagement third gains more sessions than the low third, which rejects H9 on the pre-specified absolute scale, but a smaller share of its counterfactual.
- The middle third is descriptive, not part of a test. It does at least as well as the top third, so the pattern is not monotone.
- The spike contrast is borderline: just above 0.05 under the pre-registered test, significant under post-hoc robust standard errors (Section 4), with a percentile CI that excludes zero. It is neither a finding nor a null.
- Exposure week, a weak proxy for dose, shows no difference.
- The ATT exceeds the ATC, which fits larger absolute gains among engaged users. Which group is the better buy depends on cost.

## 2. Hypotheses and tests

The tests were pre-specified; the verdict rules were written at Phase 8, after the results, and are not part of the pre-registered plan. "Restated" means not testable as stated.

| # | Hypothesis | How we tested it | Result | Verdict and lesson |
|---|---|---|---|---|
| H1 | Unexposed index dates follow the exposed calendar | Daily shares, index-day SMD | SMD 0.045, largest gap 1.45 pp | Supported: index dates are valid comparison moments |
| H2 | The spike's fade biases naive and DiD estimates | DiD variants vs AIPW; drop spike features | DiD 2.74 below and 4.59 above AIPW; dropping spike features moves AIPW 0.05 | Supported for DiD; immaterial for AIPW given level features |
| H3 | The engagement score may be computed after exposure | Score vs weekly activity; run without score | No rise toward day -1; without score 4.10 | Restated: timing after day 0 is untestable; conclusion does not hinge on it |
| H4 | A few heavy users drive the mean | Tail summary; capped and Poisson reruns | Top 1% hold 2.4% of sessions; reruns move the ATT by about 0.05 | Rejected |
| H5 | Some day-0 sessions precede the ad | Outcome on days +1 to +7 | 3.57 (3.17 to 3.99) | Restated: immaterial to the conclusion; within-day timing not observable |
| H6 | Dormant users are mostly unexposed | Dormant counts; low-end overlap | No dormant users; bottom decile 76.3% unexposed; 12 trimmed for the ATC | Restated as low-end overlap: thin but adequate |
| H7 | A February trend confounds the comparison | Calendar trend among unexposed users | Raw rise consistent with relative-day mix; dropping index week moves the ATT by under 0.01 | Restated: drift not separately identified, but immaterial |
| H8 | The signup date is unreliable or history truncated | Pre- vs post-signup activity | 92.5% ratio; excluding these users moves the ATT 0.06 | Supported: date unreliable, no truncation |
| H9 | Targeting picked users with the smallest lift | ATT by engagement third, Holm | High minus low +1.74 (Holm p 0.0145) | Rejected on the absolute scale; reverses on the relative scale |
| H10 | Unexposed index dates are tied to the user's own spike | Spike start day by group | Day -5 in both groups | Supported |
| H11 | The spike window is days -5 to -1 | Daily pre-period curves | Every spike day above every baseline day, both groups | Supported |
| H12 | The exposure date is the first impression | Spike in unexposed users; drop spike features | Same spike start; exposed spike larger; without spike features 3.96 | Inconclusive: targeting and earlier impressions both fit |
| H13 | Fewer controls than exposed users cause extreme weights | Effective sample size, largest weight share | 49.8% effective, 0.6% largest share | Rejected in the full sample (bootstrap replicates: Section 4) |
| H14 | The effect varies by exposure week (dose) | Week 1 vs week 2, Holm | +0.39 (Holm p 0.5010) | Inconclusive |

<div style="break-inside: avoid">

Validation tests:

- Pre-period placebo, true effect zero: all six gated estimators pass; the naive comparison fails.
- Known-effect recovery: a planted +2.0 sessions on exposed users' placebo outcome was recovered exactly by every estimator, in Phase 5 and in the estimation script's dry run. This checks wiring, not identification; unit tests on simulated confounded data show AIPW near the truth when either nuisance model is misspecified.
- Shuffled labels: 200 permutations through the full pipeline average about zero (SD 0.14); the observed ATT has a permutation p-value of 0.0050.
- Estimator agreement: 0 of 3 pre-registered tests disagree.
- Dry run: before the unlock, the estimation script reproduced every Phase 5 placebo number exactly.

</div>

## 3. Safeguards against fooling ourselves

- The plan, with every threshold and failure action, was signed before analysis. An earlier exploratory look at the naive difference (about 10.3), a simple OLS estimate (about 3.6) and daily means by group is disclosed in it.
- Until the design and placebo gates passed, the code could read only days -28 to -1; loading later days raised an error.
- The real outcome was analyzed in one run of a pre-tested script.
- Every change after sign-off is dated in the plan with its reason, and anything decided after the results is labeled post hoc.

The record has limits. Commit dates were recorded locally and pushed once, after the history was filtered to drop generated files, so they are self-reported. The Phase 7 and 8 specifications were fixed in text before the unlock, but their code was written after it. That the estimation ran once is documented, not provable from the history.

## 4. Post-hoc note

When the propensity model is refit in a bootstrap replicate, one control's propensity can approach 1 and take up to 41.5% of control weight; 4 of 1,000 AIPW replicates fall beyond 4 robust SD. These replicates inflate bootstrap SDs (AIPW 0.32 against a robust 0.22) and so the SD-based Phase 8 tests, but leave the percentile CI essentially unchanged (3.46 to 4.34 without them). With robust SEs the engagement contrast stays significant, week stays null, and the spike contrast reaches a Holm p of about 0.009, hence "borderline".

## 5. Limitations

- Unconfoundedness cannot be tested; the sensitivity analysis bounds unmeasured intent but cannot exclude it.
- The engagement score's timing is undocumented; if computed after day 0, the bias direction is unknown.
- The exposure date is assumed to be the first impression; unexposed users who saw ads would bias the estimate toward zero.
- No dose, cost, feature-adoption or impression-time data: no ROI, and exposure week is a weak dose proxy.
- Calendar drift is not separately identified from index-date cohort differences.
- Controls are scarce among the heaviest users, so that segment's interval is wide.
- The data end at day +14.

## 6. Recommendations

1. Build a randomized holdout into future campaigns. It measures lift directly and removes the reliance on unconfoundedness.
2. Once spend is known, compute cost per incremental session: spend divided by incremental sessions, or cost per reached user divided by the segment ATT.
3. Choose targeting on cost per incremental session, not engagement alone. Plan wider reach with the ATC, and test lighter users with a holdout before scaling.
4. Log impressions per user with timestamps, and measure adoption of the promoted feature.
5. Record when the engagement score is computed.

## Reproduce

Code, data and run commands: https://github.com/pruthvinathJV/kard-ds-takehome (see README).
