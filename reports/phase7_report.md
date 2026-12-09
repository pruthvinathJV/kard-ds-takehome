# Phase 7 Report: Robustness and Sensitivity

Plan reference: Section 15.1 and the Change Log 15.1 clarifications. Every variant in the 15.1 table is run exactly as
specified; nothing is added or dropped. Each uses the Phase 6 AIPW ATT pipeline (propensity refit, trimming, outcome
model) unless its specification says otherwise, with a 95% percentile CI from 1000 group-stratified bootstrap
replicates, seed 20261208. The primary result is unchanged: AIPW ATT +3.913 (95% CI
+3.461 to +4.358).

**Reproduction check.** The Phase 7 primary is +3.9126 with CI +3.461 to +4.358, identical to Phase 6
(the shared bootstrap uses the same resamples and code path).

## 1. Phase 7 gate (plan Section 12, unchanged in 15.1)

The ATT must keep its sign with a CI excluding zero under each of the following. **Overall: PASS.**

| variant | estimate | ci_95 | gate |
|---|---|---|---|
| Y_sens: sessions on days +1 to +7 | +3.567 | +3.173 to +3.986 | PASS |
| Winsorized: Y capped at 50 (pooled 99th pct, all users) | +3.862 | +3.424 to +4.309 | PASS |
| Poisson GLM (log link) outcome model | +3.954 | +3.470 to +4.453 | PASS |
| Without prior_engagement_score | +4.103 | +3.678 to +4.558 | PASS |
| Symmetric trimming, e in [0.05, 0.95] (full-sample e) | +3.912 | +3.457 to +4.266 | PASS |
| Symmetric trimming, e in [0.10, 0.90] (full-sample e) | +3.817 | +3.503 to +4.238 | PASS |
| Overlap weights (ATO): exposed 1 - e, unexposed e, normalized | +3.628 | +3.349 to +3.910 | PASS |

## 2. All variants

| group | variant | estimand | estimate | ci_95 | n_included_exposed | pct_exposed_trimmed | change_vs_primary | gate | note |
|---|---|---|---|---|---|---|---|---|---|
| Primary | Primary: AIPW ATT (Phase 6) | ATT | +3.913 | +3.461 to +4.358 | 2,817 | 0.28% | +0.000 | not gated |  |
| Outcome definition | Y_sens: sessions on days +1 to +7 | ATT, days +1 to +7 | +3.567 | +3.173 to +3.986 | 2,817 | 0.28% | -0.346 | PASS |  |
| Outcome model and tails | Winsorized: Y capped at 50 (pooled 99th pct, all users) | ATT | +3.862 | +3.424 to +4.309 | 2,817 | 0.28% | -0.051 | PASS |  |
| Outcome model and tails | Poisson GLM (log link) outcome model | ATT | +3.954 | +3.470 to +4.453 | 2,817 | 0.28% | +0.041 | PASS |  |
| Covariate set | Without spike features (lags, spike_ratio) | ATT | +3.964 | +3.582 to +4.346 | 2,810 | 0.53% | +0.052 | not gated |  |
| Covariate set | Leave out family: spike | ATT | +3.964 | +3.582 to +4.346 | 2,810 | 0.53% | +0.052 | not gated | identical specification to 'Without spike features'; same estimate |
| Covariate set | Without prior_engagement_score | ATT | +4.103 | +3.678 to +4.558 | 2,808 | 0.60% | +0.191 | PASS |  |
| Covariate set | Leave out family: level | ATT | +3.935 | +3.501 to +4.445 | 2,819 | 0.21% | +0.023 | not gated |  |
| Covariate set | Leave out family: recency | ATT | +3.913 | +3.460 to +4.358 | 2,818 | 0.25% | +0.000 | not gated |  |
| Covariate set | Leave out family: consistency | ATT | +3.901 | +3.466 to +4.323 | 2,823 | 0.07% | -0.011 | not gated |  |
| Covariate set | Leave out family: trend | ATT | +3.930 | +3.471 to +4.370 | 2,821 | 0.14% | +0.017 | not gated |  |
| Covariate set | Leave out family: given (score, country, device) | ATT | +4.091 | +3.658 to +4.508 | 2,808 | 0.60% | +0.179 | not gated |  |
| Covariate set | Leave out family: calendar (index_week, outcome model only) | ATT | +3.909 | +3.466 to +4.353 | 2,817 | 0.28% | -0.004 | not gated |  |
| Sample | Exclude the 732 pre-signup users | ATT, excluding pre-signup users | +3.976 | +3.509 to +4.359 | 2,399 | 0.74% | +0.063 | not gated |  |
| Overlap | Symmetric trimming, e in [0.05, 0.95] (full-sample e) | ATT | +3.912 | +3.457 to +4.266 | 2,819 | 0.21% | -0.001 | PASS | 2 unexposed users also removed |
| Overlap | Symmetric trimming, e in [0.10, 0.90] (full-sample e) | ATT | +3.817 | +3.503 to +4.238 | 2,742 | 2.94% | -0.095 | PASS | 50 unexposed users also removed |
| Overlap | Overlap weights (ATO): exposed 1 - e, unexposed e, normalized | ATO (overlap population, not the ATT) | +3.628 | +3.349 to +3.910 | 2,825 | 0.00% | -0.285 | PASS |  |
| Outcome definition | Persistence: sessions on days +7 to +14 (descriptive) | ATT, days +7 to +14 | +1.326 | +0.970 to +1.725 | 2,817 | 0.28% | -2.587 | not gated |  |

Change vs primary = variant estimate minus +3.913. Y_sens and persistence use different outcome windows,
so their change is a difference in scale as well as in estimate. The winsorizing cap (50 sessions) is the
99th percentile of Y over all 5,000 users, computed before trimming (Change Log 15.1 (1)). The ATO targets the
overlap population, not the ATT. Relabel rule: more than 10% of exposed users trimmed; no variant reaches it.
Files: `outputs/phase7/robustness_variants.csv`, figure `outputs/phase7/robustness_forest.png`.

**Re-trimming across replicates** (Change Log 15.1 (5); exposed users removed per replicate, min / median / max):

| variant | retrim_min | retrim_median | retrim_max |
|---|---|---|---|
| Primary: AIPW ATT (Phase 6) | 0 | 18 | 124 |
| Without spike features (lags, spike_ratio) | 0 | 16 | 91 |
| Leave out family: spike | 0 | 16 | 91 |
| Without prior_engagement_score | 0 | 18 | 102 |
| Leave out family: level | 0 | 18 | 108 |
| Leave out family: recency | 0 | 19 | 123 |
| Leave out family: consistency | 0 | 15 | 120 |
| Leave out family: trend | 0 | 15 | 114 |
| Leave out family: given (score, country, device) | 0 | 16 | 114 |
| Exclude the 732 pre-signup users | 0 | 18 | 132 |
| Symmetric trimming, e in [0.05, 0.95] (full-sample e) | 0 | 20 | 101 |
| Symmetric trimming, e in [0.10, 0.90] (full-sample e) | 32 | 131 | 302 |

## 3. Without spike features: spike imbalance under its weights (Change Log 15.1 (4))

Without the spike family in the models, the estimate is +3.964 (+0.052 vs primary). The spike
features are left imbalanced by design; SMDs use the fixed pooled SD of the full sample:

| feature | smd_without_spike_weights | vr_without_spike_weights | smd_primary_weights |
|---|---|---|---|
| lag_m7 | +0.006 | 0.953 | +0.015 |
| lag_m6 | -0.064 | 0.962 | -0.038 |
| lag_m5 | +0.010 | 1.121 | -0.016 |
| lag_m4 | +0.041 | 1.067 | -0.007 |
| lag_m3 | +0.114 | 1.129 | -0.009 |
| lag_m2 | +0.040 | 0.990 | +0.001 |
| lag_m1 | +0.053 | 1.043 | -0.029 |
| spike_ratio | +0.104 | 1.097 | -0.009 |
| spike5 | +0.069 | 1.124 | -0.016 |
| spike_diff | +0.126 | 1.111 | -0.014 |

The spike features are left imbalanced (max abs(SMD) 0.126), yet the estimate moves by only +0.052, below the 0.1 SD materiality scale (1.094). Given the level, consistency, recency, trend and given features, the spike features add little adjustment to the ATT.

## 4. Cinelli-Hazlett sensitivity

**Validation (Change Log 15.1 (3)).** The installed sensemakr package reproduces the published Darfur example
(Cinelli and Hazlett 2020) within 0.0005:

| quantity | published | reproduced | abs_diff | match |
|---|---|---|---|---|
| directlyharmed coefficient | 0.0973 | 0.0973 | 1.6e-05 | yes |
| RV (q = 1) | 0.1388 | 0.1388 | 2.4e-05 | yes |
| RV (q = 1, alpha = 0.05) | 0.0763 | 0.0763 | 4.2e-05 | yes |
| 1x female: adjusted estimate | 0.0752 | 0.0752 | 2.0e-05 | yes |
| 1x female: adjusted lower CI | 0.0323 | 0.0323 | 1.7e-05 | yes |
| 1x female: adjusted upper CI | 0.1182 | 0.1182 | 4.2e-05 | yes |
| 2x female: adjusted estimate | 0.0529 | 0.0529 | 1.5e-05 | yes |
| 2x female: adjusted lower CI | 0.0130 | 0.0130 | 3.2e-05 | yes |
| 2x female: adjusted upper CI | 0.0929 | 0.0929 | 3.8e-05 | yes |
| 3x female: adjusted estimate | 0.0304 | 0.0304 | 4.0e-06 | yes |
| 3x female: adjusted lower CI | -0.0063 | -0.0063 | 4.7e-05 | yes |
| 3x female: adjusted upper CI | 0.0670 | 0.0670 | 4.5e-05 | yes |

Implementation note: the package's model-based benchmark helper fails under pandas 3 (positional Series indexing). The
benchmark partial R2 values are computed with the package's own `partial_r2(t_statistic, dof)` and passed to
`Sensemakr` in manual mode; the table above validates this exact code path.

**Our model.** OLS of Y on exposure plus the outcome-model features (linear terms; the seven lags replaced by pre7), on
the ATT-trimmed sample (n = 4,992), unweighted. Exposure coefficient **+3.643** (SE 0.151; 95% CI +3.347 to
+3.938); partial R2 of exposure with the outcome 0.1051; **RV (q = 1) = 28.9%**, **RV (q = 1, alpha = 0.05) =
26.9%**. An unobserved confounder would need to explain at least 28.9% of the residual variance of both
exposure and the outcome to bring the coefficient to zero.

| benchmark | multiple | r2dz_x | r2yz_dx | adjusted_estimate | adjusted_se | adjusted_ci |
|---|---|---|---|---|---|---|
| prior_engagement_score | 1 | 0.0088 | 0.1147 | +3.303 | 0.142 | +3.024 to +3.583 |
| prior_engagement_score | 2 | 0.0176 | 0.2295 | +2.961 | 0.134 | +2.699 to +3.222 |
| prior_engagement_score | 3 | 0.0264 | 0.3443 | +2.615 | 0.124 | +2.373 to +2.858 |
| pre7 | 1 | 0.0001 | 0.0052 | +3.636 | 0.150 | +3.342 to +3.931 |
| pre7 | 2 | 0.0001 | 0.0104 | +3.630 | 0.150 | +3.336 to +3.924 |
| pre7 | 3 | 0.0002 | 0.0156 | +3.624 | 0.150 | +3.331 to +3.917 |

**Robustness label (applied mechanically, refers to the OLS exposure coefficient, not to the AIPW estimate): Robust to unobserved confounding.**
For a confounder 1 times as strong as prior_engagement_score, the bias-adjusted coefficient is +3.303 with lower
95% bound +3.024. The pre7 benchmark is reported as a stress case. Contour plot:
`outputs/phase7/sensitivity_contour.png`.

## 5. Shuffled-label placebo (code check)

Exposure labels permuted 200 times; the full AIPW pipeline (propensity refit, trimming, outcome model) rerun each
time. Mean permutation estimate -0.002 (SD 0.138; range -0.559 to +0.360) against the threshold
1.094 (0.1 x SD of Y among included exposed users): **PASS**. Two-sided permutation p-value of the observed ATT
(Change Log 15.1 (2)): (1 + count of abs(permutation) >= 3.913) / (1 + 200) = 0.0050. This checks the code, not
identification.

## 6. Persistence (descriptive)

AIPW ATT on sessions summed over days +7 to +14: **+1.326** (95% CI +0.970 to +1.725).
Daily AIPW ATT, days 0 to +14 (bootstrap percentile CIs):

| day | estimate | ci_95 |
|---|---|---|
| 0 | +0.718 | +0.561 to +0.868 |
| 1 | +0.693 | +0.559 to +0.825 |
| 2 | +0.566 | +0.431 to +0.708 |
| 3 | +0.540 | +0.399 to +0.697 |
| 4 | +0.507 | +0.368 to +0.660 |
| 5 | +0.463 | +0.316 to +0.591 |
| 6 | +0.424 | +0.268 to +0.575 |
| 7 | +0.373 | +0.237 to +0.517 |
| 8 | +0.297 | +0.141 to +0.444 |
| 9 | +0.180 | +0.053 to +0.300 |
| 10 | +0.202 | +0.076 to +0.359 |
| 11 | +0.099 | -0.030 to +0.236 |
| 12 | +0.184 | +0.038 to +0.325 |
| 13 | +0.025 | -0.112 to +0.177 |
| 14 | -0.034 | -0.171 to +0.109 |

Figure: `outputs/phase7/persistence_daily.png`.

## 7. Wild cluster bootstrap

Not run, as specified in 15.1: AIPW is not a linear regression; Gate A passed on calendar balance; and index_week is in
the outcome model.

Files: `outputs/phase7/` (robustness_variants.csv, spike_imbalance_without_spike.csv, cinelli_hazlett_bounds.csv,
darfur_validation.csv, permutation_estimates.csv, persistence_daily.csv, bootstrap_shared.csv, phase7_summary.json,
runtime_log.json, and the three figures).
