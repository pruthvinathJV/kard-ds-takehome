# Phase 4 Gate: Design Stage

Plan reference: Section 10, including the ATC additions (Change Log 2026-12-08). Inputs: the Phase 3 feature table
(days -28 to -1 only). No outcome data was read. **No effect has been estimated.**

| Gate | Result |
|---|---|
| ATT design gate (blocks Phase 5) | **PASS** |
| ATC design gate (secondary, does not block the ATT) | **PASS** |

Final design: **1: logit, natural cubic splines (primary)**, after 1 attempt(s). Estimand labels: **ATT** (primary), **ATC**
(secondary).

## 1. Gate criteria

| criterion | ATT value | ATC value | ATT result | ATC result |
|---|---|---|---|---|
| Every covariate and squared term: abs(SMD) < 0.10 | max 0.040 (index_week); 0 fail | max 0.038 (index_week); 0 fail | PASS | PASS |
| Every variance ratio in [0.5, 2.0] | worst 0.934 (lag_m4); 0 fail | worst 0.782 (days_since_active); 0 fail | PASS | PASS |
| Held-out max_daily_sessions: abs(SMD) < 0.10 (refit without it) | -0.017 | n/a (ATT gate item) | PASS | n/a |
| Kish ESS of weighted group >= 25% of its count | 1082.7 vs 543.8 (controls, n = 2,175) | 1332.4 vs 706.2 (exposed, n = 2,825) | PASS | PASS |
| Max single weight share <= 1% | 0.60% | 0.59% | PASS | PASS |

SMDs use a fixed denominator: the unweighted pooled SD, sqrt((var_exposed + var_unexposed) / 2), from the full
untrimmed sample of 5,000 users, so trimming and weighting do not move the yardstick (`diagnostics.smd(..., pooled_sd=)`).
Variance ratios are weighted exposed over weighted control variances on the trimmed sample.

## 2. Attempt history

| attempt | estimand | auc | max_abs_smd | max_abs_smd_variable | worst_variance_ratio | worst_vr_variable | ess | max_weight_share | held_out_smd | result |
|---|---|---|---|---|---|---|---|---|---|---|
| 1: logit, natural cubic splines (primary) | ATT | 0.721 | 0.040 | index_week | 0.934 | lag_m4 | 1082.7 | 0.60% | -0.017 | PASS |
| 1: logit, natural cubic splines (primary) | ATC | 0.721 | 0.038 | index_week | 0.782 | days_since_active | 1332.4 | 0.59% | n/a | PASS |

The plan's fallback ladder is coded in `src/run_phase4.py` (`fallback_specs`), with attempt 2 fixed before any balance
was seen (interactions among baseline, spike_ratio, prior_engagement_score, and lag_m1; extra linear terms for baseline
and the score) and attempt 3 cross-fit gradient boosting (5 folds, seed 20261208).
Attempt 1 passed the ATT gate, so attempts 2 and 3 were not run.
No threshold was changed.

## 3. Propensity model

- Model: logistic regression (unpenalized, statsmodels GLM binomial) with an intercept.
- Features (18): lag_m7, lag_m6, lag_m5, lag_m4, lag_m3, lag_m2, lag_m1, baseline, active_days_7, active_days_28, days_since_active, sd_daily, max_daily_sessions, trend_slope, spike_ratio, prior_engagement_score, country, device_type.
- Natural cubic splines (4 df, patsy `cr`, centered, 3 interior knots at equally spaced quantiles) for:
  lag_m7, lag_m6, lag_m5, lag_m4, lag_m3, lag_m2, lag_m1, baseline, active_days_28, sd_daily, max_daily_sessions, trend_slope, spike_ratio, prior_engagement_score.
- Linear terms (quantile knots tied, so a spline is not estimable): active_days_7, days_since_active.
- Categoricals one-hot with the first level as reference.
- Excluded for exact linear dependence (Phase 3, kept in balance checks): pre28, pre7, spike5, spike_diff.
- index_week: Phase 2 Gate A PASS, so index_week is left out of the
  propensity model; it is balance-checked here and enters the outcome model in Phase 6.
- AUC = 0.721 (below the 0.90 overlap warning). The model is judged on balance, not AUC.
- Spec, knots, and coefficients: `outputs/phase4/model_spec.json`, `outputs/phase4/coefficients.csv`. Phases 5 and 6
  refit the identical pipeline with `propensity.refit_design(features, spec)`.

**Consistency with the Phase 2 targeting rule.**

- Family level (the comparison that matches the rule): slope of each family's summed fitted contribution to logit e(x)
  on its summary measure. 4 of 4 are positive, as the targeting rule predicts.

| family | features | summary_measure | slope_logit_per_unit | correlation | direction_matches_targeting_rule |
|---|---|---|---|---|---|
| level, consistency, trend | baseline, active_days_28, sd_daily, max_daily_sessions, trend_slope | pre28 | +0.0013 | 0.265 | yes |
| spike and recency | lag_m7, lag_m6, lag_m5, lag_m4, lag_m3, lag_m2, lag_m1, days_since_active, spike_ratio, active_days_7 | spike5 | +0.0227 | 0.683 | yes |
| spike and recency | lag_m7, lag_m6, lag_m5, lag_m4, lag_m3, lag_m2, lag_m1, days_since_active, spike_ratio, active_days_7 | spike_ratio | +0.6746 | 0.678 | yes |
| given score | prior_engagement_score | prior_engagement_score | +0.0334 | 0.975 | yes |

- Term level: direction of each feature's partial effect (slope of its fitted spline contribution) vs the unadjusted
  direction: 14 of 21 agree. Disagreements: lag_m7 (model -0.034, unadjusted SMD +0.434); lag_m6 (model -0.058, unadjusted SMD +0.409); lag_m5 (model -0.028, unadjusted SMD +0.473); lag_m4 (model -0.010, unadjusted SMD +0.504); lag_m2 (model -0.007, unadjusted SMD +0.500); days_since_active (model +0.080, unadjusted SMD -0.250); sd_daily (model -0.381, unadjusted SMD +0.671). Each is a conditional effect given highly correlated activity features (for example, one daily lag given baseline, the other lags, and spike_ratio), so a sign that differs from the marginal SMD does not contradict the rule; the family sums above carry the rule's direction.
- Categoricals: 5 of 5 level coefficients have the sign of the unadjusted log odds ratio
  (country=CA (vs AU) +0.086 vs +0.146; country=UK (vs AU) +0.106 vs +0.066; country=US (vs AU) +0.398 vs +0.465; device_type=Web (vs Android) -0.108 vs -0.261; device_type=iOS (vs Android) +0.422 vs +0.479).
  Files: `outputs/phase4/family_directions.csv`, `outputs/phase4/coefficient_directions.csv`.

## 4. Overlap and trimming

| | Exposed | Unexposed |
|---|---|---|
| e(x) range | 0.073 to 0.964 | 0.046 to 0.944 |
| ATT rule: drop exposed with e > max unexposed e (0.9444) | 8 dropped (0.28% of 2,825) | 0 |
| ATC rule: drop unexposed with e < min exposed e (0.0727) | 0 | 12 dropped (0.55% of 2,175) |

Relabel threshold: 10%. ATT trimmed share 0.28%, so the estimand is labeled "ATT". ATC trimmed
share 0.55%, so it is labeled "ATC".

Low end (H6): in the pooled bottom decile of pre28 (pre28 <= 31; 128 exposed, 411 unexposed), median e(x) is
0.286 for exposed and 0.222 for unexposed; 12 of the 12 ATC-trimmed unexposed users are in this decile.
Figure: `outputs/phase4/overlap.png` (right panel: bottom decile).

## 5. Balance under ATT weights (every balance covariate)

| variable | fixed pooled SD | SMD unadjusted | SMD ATT-weighted | VR unadjusted | VR ATT-weighted |
|---|---|---|---|---|---|
| lag_m7 | 1.933 | +0.434 | +0.015 | 1.404 | 1.002 |
| lag_m6 | 1.986 | +0.409 | -0.038 | 1.379 | 0.942 |
| lag_m5 | 2.305 | +0.473 | -0.016 | 1.632 | 0.989 |
| lag_m4 | 2.359 | +0.504 | -0.007 | 1.730 | 0.934 |
| lag_m3 | 2.373 | +0.548 | -0.009 | 1.750 | 0.989 |
| lag_m2 | 2.293 | +0.500 | +0.001 | 1.600 | 0.988 |
| lag_m1 | 2.337 | +0.528 | -0.029 | 1.673 | 0.973 |
| baseline | 26.41 | +0.712 | -0.010 | 1.428 | 0.989 |
| active_days_7 | 1.144 | +0.530 | -0.007 | 0.487 | 0.979 |
| active_days_28 | 3.711 | +0.670 | -0.006 | 0.498 | 1.007 |
| days_since_active | 0.5198 | -0.250 | +0.007 | 0.342 | 0.967 |
| sd_daily | 0.4677 | +0.671 | -0.003 | 1.333 | 1.007 |
| max_daily_sessions | 2.39 | +0.673 | -0.011 | 1.416 | 0.961 |
| trend_slope | 0.04854 | +0.094 | +0.001 | 1.456 | 1.016 |
| spike_ratio | 0.3109 | +0.229 | -0.009 | 1.212 | 1.002 |
| prior_engagement_score | 18.53 | +0.748 | -0.012 | 0.957 | 0.984 |
| spike5 | 8.767 | +0.680 | -0.016 | 1.793 | 0.975 |
| pre7 | 10.92 | +0.697 | -0.017 | 1.669 | 0.959 |
| pre28 | 33.57 | +0.738 | -0.012 | 1.491 | 0.983 |
| spike_diff | 1.154 | +0.325 | -0.014 | 1.964 | 0.990 |
| index_week | 0.5 | +0.032 | +0.040 | 0.999 | 0.999 |
| country=AU | 0.2541 | -0.093 | +0.001 | 0.727 | 1.004 |
| country=CA | 0.3335 | -0.076 | +0.014 | 0.844 | 1.035 |
| country=UK | 0.3264 | -0.103 | +0.011 | 0.787 | 1.032 |
| country=US | 0.4643 | +0.178 | -0.018 | 0.870 | 1.019 |
| device_type=Android | 0.4887 | -0.180 | -0.000 | 0.931 | 0.999 |
| device_type=Web | 0.2866 | -0.149 | +0.011 | 0.648 | 1.044 |
| device_type=iOS | 0.4958 | +0.264 | -0.006 | 0.994 | 1.001 |
| baseline^2 | 3618 | +0.646 | -0.012 | 2.062 | 0.983 |
| spike5^2 | 380.2 | +0.573 | -0.019 | 3.039 | 0.980 |
| pre28^2 | 5863 | +0.669 | -0.015 | 2.215 | 0.972 |
| prior_engagement_score^2 | 2030 | +0.711 | -0.015 | 1.522 | 0.970 |

Weight diagnostics (controls): Kish ESS 1082.7 of 2,175 (49.8%); largest single control weight share
0.60%. Love plot: `outputs/phase4/love_plot_att.png`.

**Held-out check.** Refitting without max_daily_sessions (AUC 0.720, 2 exposed trimmed) gives
SMD -0.017 and variance ratio 0.915 for max_daily_sessions under the refit weights. The primary model
keeps the feature.

**Active-day ceiling (descriptive).** The unadjusted variance ratios of the active-day counts were below 0.5
(Phase 2) because more exposed users sit at the ceiling. The gate is applied to the raw variables as the plan says.

| variable | exposed | unexposed_unweighted | unexposed_att_weighted |
|---|---|---|---|
| active_days_28 = 28 | 26.4% | 10.5% | 27.1% |
| active_days_7 = 7 | 61.7% | 39.4% | 62.5% |

## 6. Weighted pre-period curves (descriptive only)

`outputs/phase4/weighted_curves.png`, `outputs/phase4/weighted_curves.csv`. The daily lags -7 to -1 and baseline are model
inputs, so agreement of the exposed and ATT-weighted unexposed curves is expected by construction and is not independent
evidence. Largest absolute daily gap, exposed minus weighted unexposed: 0.130 sessions/day (day -27).

## 7. ATC design (secondary)

Weights: exposed (1 - e) / e, unexposed 1, after dropping 12 unexposed users below the minimum exposed e. Exposed
ESS 1332.4 of 2,825 (47.2%); largest single exposed weight share 0.59%.
ATC gate: **PASS**. Love plot:
`outputs/phase4/love_plot_atc.png`.

| variable | SMD ATC-weighted | VR ATC-weighted |
|---|---|---|
| lag_m7 | +0.004 | 0.978 |
| lag_m6 | +0.007 | 1.002 |
| lag_m5 | +0.011 | 0.997 |
| lag_m4 | -0.004 | 1.002 |
| lag_m3 | +0.011 | 0.990 |
| lag_m2 | +0.005 | 0.999 |
| lag_m1 | +0.002 | 1.011 |
| baseline | +0.002 | 1.008 |
| active_days_7 | +0.014 | 0.923 |
| active_days_28 | -0.003 | 1.038 |
| days_since_active | -0.001 | 0.782 |
| sd_daily | -0.002 | 1.009 |
| max_daily_sessions | -0.005 | 1.014 |
| trend_slope | +0.013 | 1.022 |
| spike_ratio | +0.014 | 0.983 |
| prior_engagement_score | +0.003 | 1.014 |
| spike5 | +0.007 | 0.998 |
| pre7 | +0.007 | 0.990 |
| pre28 | +0.004 | 1.005 |
| spike_diff | +0.008 | 1.000 |
| index_week | +0.038 | 0.999 |
| country=AU | +0.011 | 1.033 |
| country=CA | -0.019 | 0.961 |
| country=UK | -0.013 | 0.974 |
| country=US | +0.017 | 0.990 |
| device_type=Android | -0.023 | 0.995 |
| device_type=Web | -0.003 | 0.993 |
| device_type=iOS | +0.025 | 1.005 |
| baseline^2 | +0.003 | 1.004 |
| spike5^2 | +0.003 | 1.015 |
| pre28^2 | +0.003 | 1.004 |
| prior_engagement_score^2 | +0.005 | 1.002 |

## 8. Preliminary hunch verdicts

| Hunch | Evidence | Status |
|---|---|---|
| H6 Dormant users are mostly unexposed | 0 dormant users. Bottom decile of pre28: 411 unexposed vs 128 exposed; median e 0.222 vs 0.286; ATC trimming drops 12 unexposed (12 in the decile); ATC gate PASS. | Open, preliminary: restated as low-end overlap; support is thin but adequate for the ATC under this design |
| H13 Fewer controls than exposed users cause extreme weights | 2,175 controls for 2,825 exposed; control ESS 1082.7 (49.8%); max control weight share 0.60% (limit 1%). | Open, preliminary: not supported; weights stay within the gate limits |

## 9. Files

- Design for Phases 5 and 6: `data/derived/design_phase4.csv` (user_id, exposed, e, w_att, w_atc, trimmed_att, trimmed_atc).
- `outputs/phase4/`: model_spec.json, coefficients.csv, coefficient_directions.csv, family_directions.csv, attempt_history.csv, balance_att.csv,
  balance_atc.csv, balance_unadjusted.csv, weight_diagnostics.csv, weighted_curves.csv, ceiling_shares.csv,
  overlap.png, love_plot_att.png, love_plot_atc.png, weighted_curves.png.

**No effect has been estimated.**
