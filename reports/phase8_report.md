# Phase 8 Report: Heterogeneity

Plan reference: Section 15.2. Segment cutoffs are computed on all 5,000 users before trimming: score terciles at
44.60 and 61.80 (low: score <= 44.60; high: score > 61.80); spike_ratio median
1.1000 (high: above the median); exposure week from index_week. Segment AIPW ATTs use the full-sample
propensity and outcome predictions, with no within-segment refit. CIs: 1000 bootstrap replicates, each refitting on the
whole sample and then computing the segment estimates (seed 20261208). Scale: sessions per included exposed user over
days 0 to +6 (absolute, the pre-specified scale). Overall ATT +3.913, identical to Phase 6.

## 1. Segment estimates

| label | n_exposed_included | n_controls | control_ess | max_abs_smd | att | ci_95 | status |
|---|---|---|---|---|---|---|---|
| All included users | 2817 | 2175 | 1082.7 | 0.040 (index_week) | +3.913 | +3.461 to +4.358 | estimated |
| Engagement tier: low tercile | 599 | 1070 | 789.8 | 0.076 (lag_m3) | +2.456 | +2.088 to +2.831 | estimated |
| Engagement tier: middle tercile (descriptive) | 978 | 691 | 585.3 | 0.084 (device_type=Android) | +4.441 | +3.984 to +4.912 | estimated |
| Engagement tier: high tercile | 1240 | 414 | 289.3 | 0.099 (lag_m1) | +4.196 | +3.284 to +5.090 | estimated |
| Spike ratio at or below median | 1323 | 1185 | 650.2 | 0.048 (index_week) | +3.294 | +2.796 to +3.795 | estimated |
| Spike ratio above median | 1494 | 990 | 484.8 | 0.069 (lag_m6) | +4.459 | +3.748 to +5.082 | estimated |
| Exposure week 1 (Feb 1 to 7) | 1367 | 1093 | 525.6 | 0.082 (device_type=iOS) | +4.114 | +3.420 to +4.855 | estimated |
| Exposure week 2 (Feb 8 to 14) | 1450 | 1082 | 559.1 | 0.095 (device_type=iOS) | +3.721 | +3.129 to +4.252 | estimated |

Within-segment balance: maximum abs(SMD) over all balance covariates under the full-sample ATT weights, with the fixed
pooled SD of the full sample. Insufficient-overlap rule: control Kish ESS below 100; no segment reaches it.
The middle engagement tercile is descriptive, not pre-specified (it is not part of a confirmatory test).

## 2. Confirmatory difference tests (secondary)

z = difference / bootstrap SE of the difference, two-sided p, Holm correction across the three tests at alpha =
0.05.

| test | difference | se | z | p | p_holm | significant_holm | ci_95 | label |
|---|---|---|---|---|---|---|---|---|
| Engagement tier: high minus low | +1.739 | 0.617 | +2.82 | 0.0048 | 0.0145 | yes | +0.717 to +2.694 | confirmatory (secondary) |
| Spike: high minus low | +1.165 | 0.520 | +2.24 | 0.0250 | 0.0501 | no | +0.315 to +1.929 | confirmatory (secondary) |
| Exposure week: early minus late | +0.393 | 0.584 | +0.67 | 0.5010 | 0.5010 | no | -0.454 to +1.377 | confirmatory (secondary) |

## 3. H9 verdict (applied mechanically from the engagement-tier test)

Rule: significant after Holm and negative (high tier gains less) means H9 supported; significant and positive means
H9 rejected; otherwise inconclusive. Engagement high minus low = +1.739 sessions (Holm p = 0.0145).
**H9: rejected.** The high tier gains +4.196 vs +2.456 sessions in the low tier.

## 4. Descriptive, not pre-specified: segment relative lift

Relative lift = segment ATT / segment counterfactual mean (observed mean of included exposed users in the segment minus
the segment ATT), with percentile CIs from the same replicates.

| label | cf_mean | rel_lift | rel_ci |
|---|---|---|---|
| All included users | 21.679 | +18.0% | +15.8% to +20.5% |
| Engagement tier: low tercile | 10.600 | +23.2% | +19.3% to +27.2% |
| Engagement tier: middle tercile (descriptive) | 17.412 | +25.5% | +22.5% to +28.5% |
| Engagement tier: high tercile | 30.400 | +13.8% | +10.5% to +17.1% |
| Spike ratio at or below median | 20.680 | +15.9% | +13.4% to +18.7% |
| Spike ratio above median | 22.564 | +19.8% | +16.2% to +23.2% |
| Exposure week 1 (Feb 1 to 7) | 21.649 | +19.0% | +15.4% to +22.9% |
| Exposure week 2 (Feb 8 to 14) | 21.708 | +17.1% | +14.3% to +20.1% |

Figure: `outputs/phase8/segment_forest.png`. Files: `outputs/phase8/segment_estimates.csv`, `difference_tests.csv`,
`bootstrap_segments.csv`, `phase8_summary.json`.
