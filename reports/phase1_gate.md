# Phase 1 Gate: Data Integrity

Plan reference: Section 7. Inputs: users, exposure, the derived pre-period activity file (days -28 to -1), and the
structural counts of the full activity file. The counts are recomputed on every run by `data.full_file_structure()`
(the counts-only path allowed by plan Principle 2) and saved to `outputs/phase1/full_file_structure.json`. No session
value from day 0 onward was read.

**Gate result: PASS.** 29 of 29 pass/fail checks pass; 0 fail. A written decision for
each anomaly is given below.

## 1. Check table

| section | check | value | criterion | result |
|---|---|---|---|---|
| 1. Keys and joins | Duplicate user_id in users | 0 | = 0 | PASS |
| 1. Keys and joins | Duplicate user_id in exposure | 0 | = 0 | PASS |
| 1. Keys and joins | Unique user_id in users | 5,000 | = 5,000 (plan Section 5) | PASS |
| 1. Keys and joins | user_id set mismatches (users vs exposure vs pre-period) | 0 | = 0 | PASS |
| 1. Keys and joins | Rows after users x exposure join | 5,000 | = 5,000 (unchanged) | PASS |
| 1. Keys and joins | Rows after pre-period x (users, exposure) join | 140,000 | = 140,000 (unchanged) | PASS |
| 1. Keys and joins | Missing values in users and exposure | 0 | = 0 | PASS |
| 1. Keys and joins | exposed values outside {0, 1} | 0 | = 0 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Rows in full activity file | 215,000 | = 5,000 x 43 = 215,000 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Users in full file / users without an exposure row | 5,000 / 0 | 5,000 / 0 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Duplicate user-days | 0 | = 0 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Rows per user (min / max) | 43 / 43 | 43 / 43 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Users with exactly one row per relative day -28 to +14 | 5,000 | = 5,000 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Users with consecutive dates | 5,000 | = 5,000 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Relative day range | [-28, 14] | [-28, 14] | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Missing sessions | 0 | = 0 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Negative sessions | 0 | = 0 | PASS |
| 2. Full file structure (days -28 to +14, counts only) | Non-integer sessions | 0 | = 0 | PASS |
| 2b. Pre-period file (days -28 to -1) | Rows per user (min / max) | 28 / 28 | 28 / 28 | PASS |
| 2b. Pre-period file (days -28 to -1) | Users with relative days exactly -28 to -1 | 5,000 | = 5,000 | PASS |
| 2b. Pre-period file (days -28 to -1) | Duplicate user-days | 0 | = 0 | PASS |
| 2b. Pre-period file (days -28 to -1) | Rows where date - exposure_date != rel_day | 0 | = 0 | PASS |
| 2b. Pre-period file (days -28 to -1) | Maximum relative day in file (leakage firewall) | -1 | <= -1 | PASS |
| 2b. Pre-period file (days -28 to -1) | Missing, negative, or non-integer sessions | 0 | = 0 | PASS |
| 3. Session values | Skewness, daily sessions (vs NB reference / Poisson reference) | 1.15 (NB 1.14 / Poisson 0.62) | descriptive | INFO |
| 3. Session values | Skewness, pre28 (vs NB reference / Poisson reference) | 0.73 (NB 0.98 / Poisson 0.12) | descriptive | INFO |
| 3. Session values | Concentration, pre28: top 1% share of sessions / mean change at pooled p99 cap | 2.4% / -0.14% | descriptive | INFO |
| 4. Dormant users | Zero sessions in days -28 to -1 (exposed / unexposed) | 0 / 0 | descriptive | INFO |
| 5. Category levels | Levels with fewer than 50 users | 0 | flag if > 0 (min level n = 340) | PASS |
| 6. Exposure dates | Exposed: exposure_date outside 2026-02-01 to 2026-02-14 | 0 | = 0 | PASS |
| 6. Exposure dates | Unexposed: exposure_date outside 2026-02-01 to 2026-02-14 | 0 | = 0 | PASS |
| 6. Exposure dates | Users with signup_date after exposure_date | 0 | = 0 | PASS |
| 7. Pre-signup sessions (H8) | All pre-signup days in days -28 to -1 (max signup_date < min exposure_date) | 2026-01-28 < 2026-02-01 | true | PASS |
| 7. Pre-signup sessions (H8) | signup_date rule: pre-signup / post-signup mean sessions | 0.925 | >= 0.50 means unreliable | DECISION: unreliable |

Result codes: PASS/FAIL are mechanical checks. FLAG marks a finding that needs a written decision. DECISION is the
outcome of the pre-registered signup rule. INFO is descriptive.

## 2. Session value distributions (pre-period only)

| measure | group | n | mean | sd | skewness | poisson_ref_skew | nb_ref_skew | p99 | max | dispersion_index | share_top1pct | winsor_cap | winsor_mean_change_pct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| daily sessions (user-day) | All | 140,000 | 2.57 | 2.08 | 1.15 | 0.62 | 1.14 | 9 | 18 | 1.68 | 4.0% | 9.00 | -0.54% |
| daily sessions (user-day) | Exposed | 79,100 | 2.95 | 2.19 | 1.02 | 0.58 | 1.03 | 10 | 18 | 1.63 | 3.7% | 9.00 | -0.68% |
| daily sessions (user-day) | Unexposed | 60,900 | 2.07 | 1.80 | 1.26 | 0.70 | 1.18 | 8 | 17 | 1.56 | 4.4% | 9.00 | -0.26% |
| pre28 (user) | All | 5,000 | 71.82 | 36.14 | 0.73 | 0.12 | 0.98 | 161 | 204 | 18.18 | 2.4% | 161.01 | -0.14% |
| pre28 (user) | Exposed | 2,825 | 82.59 | 36.73 | 0.50 | 0.11 | 0.86 | 167 | 204 | 16.33 | 2.2% | 161.01 | -0.19% |
| pre28 (user) | Unexposed | 2,175 | 57.83 | 30.07 | 1.08 | 0.13 | 1.01 | 149 | 181 | 15.64 | 2.8% | 161.01 | -0.05% |

- Reference skewness values: `poisson_ref_skew` = 1 / sqrt(mean) (Poisson count with the same mean);
  `nb_ref_skew` = 2 SD / mean - 1 / SD (negative binomial with the same mean and variance). `dispersion_index` =
  variance / mean (1 for Poisson). The Poisson reference is exceeded by any heterogeneous population, so the NB
  reference is the informative one.
- `winsor_cap` is the pooled 99th percentile of each measure, applied to every row (the Phase 7 rule);
  `winsor_mean_change_pct` is the change in that row's mean under the pooled cap. Pre-period data only.
- Daily sessions: skewness 1.15 vs NB reference 1.14 (Poisson 0.62);
  dispersion index 1.68; p99 = 9, max = 18 (2.00 x p99).
- pre28: skewness 0.73 vs NB reference 0.98 (Poisson 0.12);
  p99 = 161, max = 204 (1.27 x p99). Relative to an NB with the same mean and
  variance, pre28 is less skewed than expected.
- Concentration (the H4 evidence): the top 1% of users hold 2.4% of pre-period sessions, and capping pre28 at
  the pooled p99 moves the mean by -0.14%. Whether this carries over to the outcome is tested in
  Phase 7 (H4).

Figure: `outputs/phase1/fig_session_distribution.png`.

## 3. Dormant users (zero sessions, days -28 to -1)

| group | n_users | n_dormant | share_dormant | min_pre28 | pooled_p10_pre28 | n_bottom_decile | share_of_group_in_bottom_decile | share_of_bottom_decile |
|---|---|---|---|---|---|---|---|---|
| Unexposed | 2175 | 0 | 0.00% | 8 | 31 | 411 | 18.9% | 76.3% |
| Exposed | 2825 | 0 | 0.00% | 9 | 31 | 128 | 4.5% | 23.7% |

Dormant users: 0 (0 unexposed, 0 exposed). Every user has at least
8 sessions in days -28 to -1 (minimum pre28: 9 exposed, 8 unexposed).

Because no user is fully dormant, the low end is described by the pooled bottom decile of pre28 (pre28 <=
31): 539 users, of whom 76.3% are unexposed
(unexposed users are 43.5% of the sample). 18.9% of unexposed vs
4.5% of exposed users fall in it. This is the region where exposed look-alikes may be
scarce for the ATC (Phase 4).

## 4. Category levels

| variable | level | n_exposed | n_unexposed | n_total | share_of_exposed | share_of_unexposed | min_group_n | flag_small_level |
|---|---|---|---|---|---|---|---|---|
| country | AU | 163 | 177 | 340 | 5.8% | 8.1% | 163 | no |
| country | CA | 325 | 305 | 630 | 11.5% | 14.0% | 305 | no |
| country | UK | 296 | 301 | 597 | 10.5% | 13.8% | 296 | no |
| country | US | 2041 | 1392 | 3433 | 72.2% | 64.0% | 1392 | no |
| device_type | Android | 1015 | 973 | 1988 | 35.9% | 44.7% | 973 | no |
| device_type | Web | 196 | 244 | 440 | 6.9% | 11.2% | 196 | no |
| device_type | iOS | 1614 | 958 | 2572 | 57.1% | 44.0% | 958 | no |

Levels below 50 users: 0. Smallest level: country = AU
(n = 340; 163 exposed, 177 unexposed).

## 5. Exposure dates

| group | n | min_exposure_date | max_exposure_date | n_outside_campaign | min_signup_date | max_signup_date |
|---|---|---|---|---|---|---|
| Exposed | 2825 | 2026-02-01 | 2026-02-14 | 0 | 2025-10-01 | 2026-01-28 |
| Unexposed | 2175 | 2026-02-01 | 2026-02-14 | 0 | 2025-10-01 | 2026-01-28 |

## 6. Pre-signup sessions and the signup_date rule (H8)

**Proof that every pre-signup user-day lies in days -28 to -1.** The latest signup_date is 2026-01-28 and the
earliest exposure_date is 2026-02-01. A pre-signup day has date < signup_date <= 2026-01-28 <
2026-02-01 <= exposure_date, so its relative day is negative; every user's window starts at day -28
(Section 2 checks), so the day lies in -28 to -1. The pre-period file therefore holds every pre-signup user-day, and this
check never touches day 0 onward. Observed pre-signup relative days: -28 to -5.

| Metric | Value |
|---|---|
| Affected users (at least one pre-signup day in days -28 to -1) | 732 |
| Pre-signup user-days | 7,338 |
| Pre-signup user-days with non-zero sessions | 6,218 (84.7%) |
| Post-signup user-days, same users, days -28 to -1 | 13,158 (non-zero: 86.5%) |
| Mean sessions per pre-signup user-day | 2.407 |
| Mean sessions per post-signup user-day | 2.602 |
| **Primary ratio (pre / post, pooled user-days)** | **0.925** |
| Supplementary: median per-user ratio (n = 732; 0 with zero post-signup mean excluded) | 0.900 |
| Supplementary: pooled ratio on baseline days -28 to -6 only (removes the spike from the denominator) | 0.966 |
| Affected share, exposed | 408 / 2,825 = 14.4% |
| Affected share, unexposed | 324 / 2,175 = 14.9% |
| SMD of the affected indicator (exposed vs unexposed) | -0.013 |

**Decision (rule applied mechanically).** Primary ratio = 0.925 >= 0.50, so signup_date is
declared **UNRELIABLE**. Consequences fixed by the plan:

- No truncation adjustment: days before signup_date keep their recorded sessions (they are not set to missing).
- No tenure or new-user feature in the primary propensity or outcome model.
- Phase 7 sensitivity run excludes the 732 affected users.

The supplementary per-user median (0.900) and baseline-only ratio (0.966) point
the same way, so the decision does not hinge on how the ratio is pooled or on the spike days.

Figure: `outputs/phase1/fig_presignup_sessions.png`.

## 7. Anomaly decisions

| Anomaly | Numbers | Decision | Reason |
|---|---|---|---|
| Sessions recorded before signup_date | 732 users, 7,338 user-days, ratio 0.925 | **Keep** all users and all recorded sessions; **do not use** signup_date (no tenure, no truncation) | Activity before signup is near the post-signup level, so the date field, not the activity, is the likely error. Excluding users would drop 14.6% of the sample for a field we do not need. Sensitivity without them in Phase 7. |
| Right-skewed sessions | pre28 skewness 0.73 (NB reference 0.98), max 204 vs p99 161; top 1% hold 2.4% | **Keep** | Plan Section 7: no exclusion for high activity. Values are valid integers and concentration is low. Winsorized and Poisson reruns in Phase 7 (H4). |
| Dormant users | 0 users | **None to decide** | No user has zero pre-period sessions. The low-activity tail is 76.3% unexposed; overlap there is checked in Phase 4 (H6). |
| Small category levels | 0 levels below 50 | No action needed | Smallest level has 340 users. |

No key, window, or value check failed, so no fix or exclusion is required for data integrity.

## 8. Open questions

- The plan sets no numeric threshold for "heavy tails". The skew checks are reported as INFO with Poisson and NB
  references and concentration measures. No decision depends on them (no exclusion; Phase 7 sensitivity runs regardless).
- The plan's dormant-user step (H6) assumes some fully dormant users exist; there are none. The bottom-decile
  description above is a descriptive substitute, not a new rule.
