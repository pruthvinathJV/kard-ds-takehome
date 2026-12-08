# Phase 3 Gate: Feature Engineering

Plan reference: Section 9. Inputs: `load_activity_pre()` (days -28 to -1), users, and exposure. Feature table:
`data/derived/features.csv` (5,000 rows, one per user). Dictionary: `outputs/phase3/feature_dictionary.csv`.
Code: `src/features.py` (registry and builder), `src/run_phase3.py`.

**Gate result: PASS.**

| Criterion | Value | Result |
|---|---|---|
| Every feature has a documented reason | 24 of 24 | PASS |
| Largest registered window end (checked <= -1, ValueError) | -1 | PASS |
| Input maximum relative day (checked <= -1, ValueError) | -1 | PASS |
| Exact linear dependencies detected and documented | spike5, pre7, pre28, spike_diff | PASS |
| Propensity columns full rank after removal | 21 columns + intercept | PASS |
| Tenure excluded (signup_date unreliable) | no tenure feature in registry | PASS |

## 1. Features by family

| family | n_features | in_propensity_model | in_balance_check |
|---|---|---|---|
| calendar | 1 | 0 | 1 |
| consistency | 4 | 4 | 4 |
| given | 3 | 3 | 3 |
| level | 3 | 1 | 3 |
| recency | 1 | 1 | 1 |
| spike | 10 | 8 | 10 |
| trend | 1 | 1 | 1 |

23 features in 7 families; 18 enter the propensity model (categoricals count once each).
Not features: `affected_presignup` (the 732 users with pre-signup days; used only to define the Phase 7 sensitivity
sample) and tenure, which is excluded because Phase 1 declared signup_date unreliable (ratio 0.925 >=
0.50).

Leakage enforcement: each activity feature is computed from the slice of the users x relative-day matrix restricted
to its registered window (`features.window_cols` raises ValueError if the window ends after day -1), and the builder raises if the input's
maximum relative day exceeds -1. Largest registered window end: -1. Sessions on day -1 is identical to
`lag_m1` and is kept once under that name. `prior_engagement_score`, `country`, and `device_type` are provided
covariates (no activity window); `index_week` comes from exposure_date, the index date itself, not from activity.

## 2. Feature dictionary

| name | family | window_start | window_end | in_propensity_model | in_balance_check | reason | note |
|---|---|---|---|---|---|---|---|
| lag_m7 | spike | -7 | -7 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m6 | spike | -6 | -6 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m5 | spike | -5 | -5 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m4 | spike | -4 | -4 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m3 | spike | -3 | -3 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m2 | spike | -2 | -2 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. |  |
| lag_m1 | spike | -1 | -1 | yes | yes | Daily sessions on this day; separate lags let the model learn the spike's shape without depending on one window choice. | Identical to sessions on day -1; kept once under this name. |
| baseline | level | -28 | -6 | yes | yes | Normal engagement level before the spike; the main confounder. |  |
| active_days_7 | consistency | -7 | -1 | yes | yes | Days with any session in the last week; separates steady from bursty recent use. |  |
| active_days_28 | consistency | -28 | -1 | yes | yes | Days with any session in four weeks; steady vs bursty users with the same total. |  |
| days_since_active | recency | -28 | -1 | yes | yes | Very recent activity drives targeting and near-term use; capped at 28. | Convention: last active on the day before the index day = 1; never active = cap. |
| sd_daily | consistency | -28 | -1 | yes | yes | Volatility of daily sessions; bursty users regress differently. |  |
| max_daily_sessions | consistency | -28 | -1 | yes | yes | Peak day; captures extreme bursts not visible in totals. Held-out balance check in Phase 4. |  |
| trend_slope | trend | -28 | -6 | yes | yes | Rising or fading users, measured before the spike so trend and spike do not overlap. |  |
| spike_ratio | spike | -28 | -1 | yes | yes | Relative spike, (spike5/5 + 1) / (baseline_mean + 1); targeting favored spikes. |  |
| prior_engagement_score | given |  |  | yes | yes | Provided covariate; assumed computed before exposure (Locked Decision 4; timing checked in Phase 3, H3). |  |
| country | given |  |  | yes | yes | Provided covariate; affects delivery and baseline use. |  |
| device_type | given |  |  | yes | yes | Provided covariate; affects delivery and baseline use. |  |
| spike5 | spike | -5 | -1 | no | yes | Total sessions in the spike window, days -5 to -1. | Excluded from propensity model: exact linear dependency, spike5 = lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1. Kept in balance checks. |
| pre7 | level | -7 | -1 | no | yes | Total sessions in the last week (readme feature). | Excluded from propensity model: exact linear dependency, pre7 = lag_m7 + lag_m6 + lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1. Kept in balance checks. |
| pre28 | level | -28 | -1 | no | yes | Total sessions in four weeks (readme feature). | Excluded from propensity model: exact linear dependency, pre28 = lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1 + baseline. Kept in balance checks. |
| spike_diff | spike | -28 | -1 | no | yes | Absolute spike, spike5/5 minus baseline_mean. | Excluded from propensity model: exact linear dependency, spike_diff = 0.2 * lag_m5 + 0.2 * lag_m4 + 0.2 * lag_m3 + 0.2 * lag_m2 + 0.2 * lag_m1 + -0.0434783 * baseline. Kept in balance checks. |
| index_week | calendar |  |  | no | yes | Index week (0 = Feb 1 to 7, 1 = Feb 8 to 14); absorbs global time trends. Outcome model always; propensity model only if Phase 2 Gate A found the date distributions differ. | Phase 2 Gate A PASS: index dates are balanced, so index_week stays out of the propensity model; it enters the outcome model (Phase 6) and balance checks. |
| affected_presignup | sensitivity flag | -28 | -1 | no | no | User has at least one pre-signup day in days -28 to -1. Used only to define the Phase 7 sensitivity sample; not a model feature (signup_date unreliable). |  |

## 3. Exact linear dependencies (rank check)

Candidates are added to an intercept in registry order (daily lags and baseline first, aggregates last); a column
that does not raise the matrix rank is an exact linear combination of the columns already kept. The combination is
recovered by least squares.

| feature | combination_of_kept_columns | max_abs_residual |
|---|---|---|
| spike5 | lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1 | 4.4e-13 |
| pre7 | lag_m7 + lag_m6 + lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1 | 4.8e-13 |
| pre28 | lag_m5 + lag_m4 + lag_m3 + lag_m2 + lag_m1 + baseline | 5.4e-13 |
| spike_diff | 0.2 * lag_m5 + 0.2 * lag_m4 + 0.2 * lag_m3 + 0.2 * lag_m2 + 0.2 * lag_m1 + -0.0434783 * baseline | 8.0e-14 |

Found: spike5, pre7, pre28, spike_diff. These match the plan's identities (pre28 = baseline + spike5; spike5 = lag_m5 + ...
+ lag_m1; pre7 = sum of the seven lags; spike_diff = spike5 / 5 - baseline / 23). They stay out of the propensity model and
stay in every balance check. The remaining propensity columns are full rank.

## 4. Engagement score timing check (H3, pre-period only)

Pearson correlation of prior_engagement_score with each user's mean daily sessions in each pre-period week; Fisher
95% CIs. Change from the first to the last week: user-level bootstrap, 1000 replicates, seed
20261208. File: `outputs/phase3/score_timing.csv`; figure: `outputs/phase3/score_timing.png`.

| group | week | n | pearson_r | ci | spearman_rho |
|---|---|---|---|---|---|
| All | days -28 to -22 | 5000 | 0.857 | 0.849 to 0.864 | 0.873 |
| All | days -21 to -15 | 5000 | 0.857 | 0.849 to 0.864 | 0.871 |
| All | days -14 to -8 | 5000 | 0.863 | 0.856 to 0.870 | 0.880 |
| All | days -7 to -1 | 5000 | 0.825 | 0.816 to 0.834 | 0.862 |
| Exposed | days -28 to -22 | 2825 | 0.850 | 0.840 to 0.860 | 0.867 |
| Exposed | days -21 to -15 | 2825 | 0.852 | 0.841 to 0.861 | 0.869 |
| Exposed | days -14 to -8 | 2825 | 0.853 | 0.842 to 0.863 | 0.871 |
| Exposed | days -7 to -1 | 2825 | 0.808 | 0.795 to 0.821 | 0.850 |
| Unexposed | days -28 to -22 | 2175 | 0.837 | 0.824 to 0.849 | 0.844 |
| Unexposed | days -21 to -15 | 2175 | 0.835 | 0.822 to 0.848 | 0.836 |
| Unexposed | days -14 to -8 | 2175 | 0.848 | 0.836 to 0.860 | 0.850 |
| Unexposed | days -7 to -1 | 2175 | 0.814 | 0.799 to 0.827 | 0.835 |

Pooled r goes from 0.857 (days -28 to -22) to 0.825
(days -7 to -1); change -0.032 (95% CI
-0.040 to -0.024); week-to-week increase at every step: no.
**Result: the correlation does not rise toward day -1** (rule: positive change with a CI above zero).
This gives no sign that the score was computed near the index date.
**Where the drop sits.** The fall is concentrated in the spike days. The correlation of the score with the mean of days
-5 to -1 is 0.775, against 0.831 for the 5-day window of days
-12 to -8. Given the remaining baseline days, the partial correlation is
+0.21 for the spike window (given the baseline mean) against +0.33 for days
-12 to -8 (given the other 18 baseline days). The score tracks long-run engagement more than the
recent burst, which suggests a long-run score rather than one built at the index date from recent activity.

**What this check cannot detect.** Pre-period data cannot reveal a score computed after day 0 from post-exposure
activity. That residual risk is covered by the Phase 7 run without the score. Under Locked Decision 4 the score stays
in the main model either way.

## 5. Notes for Phase 4

- index_week: Phase 2 Gate A PASS, so it is out of the propensity model (balance-checked; outcome model in Phase 6).
- Continuous propensity features use natural cubic splines with 4 df where the quantile knots are distinct;
  a feature whose quantile knots tie enters linearly (plan Change Log, 2026-12-08, Section 9 clarification; here
  active_days_7 and days_since_active). The resulting spec is recorded in Phase 4.
