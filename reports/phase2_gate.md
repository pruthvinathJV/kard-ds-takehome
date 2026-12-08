# Phase 2 Gate: Assignment Mechanism

Plan reference: Section 8 and the Change Log entry of 2026-12-08 (spike start day rule and SMD formula). All inputs
are pre-period (days -28 to -1); the outcome lock was respected. SMD = (exposed mean - unexposed mean) /
sqrt((var_exposed + var_unexposed) / 2), unweighted (`src/diagnostics.py`).

| Gate | Result |
|---|---|
| Gate A, index date validity | **PASS** |
| Gate B, targeting rule | **PASS** |

## 1. Causal DAG

Figure: `outputs/phase2/dag.png`.

Nodes and arrows (domain knowledge, drawn before modeling):

- **Prior engagement level** (measured by pre28, baseline, active days, sd and max of daily sessions, and
  prior_engagement_score) raises both the chance of being targeted and future sessions. It is the main confounder.
  prior_engagement_score is a measured proxy whose timing is undocumented: it is assumed to be computed before
  exposure (Locked Decision 4), checked in Phase 3 (H3) and dropped in a Phase 7 sensitivity run.
- **Recent activity spike** (days -5 to -1) drew targeting and also raises near-term sessions. Engagement level
  feeds the spike (engaged users have larger absolute bursts; edge engagement -> spike). The spike fades on its
  own (regression to the mean), so comparing exposed users with their own spiked level, or with unadjusted controls,
  mixes the fade with the ad effect (H2).
- **Country** and **device** shape both campaign delivery (inventory, platform targeting) and baseline app use.
- **Calendar date** (index date) sets how many campaign days fall in the outcome window and carries any global time
  pattern (weekday cycle, February trend).
- **Unobserved intent / interest in the new feature** (dashed, unmeasured) can drive both exposure (targeting models
  pick up intent signals we do not see) and sessions. It cannot be adjusted for or tested; it is the main threat to
  unconfoundedness and is addressed by the Cinelli-Hazlett sensitivity analysis in Phase 7. Intent plausibly also
  produces part of the spike and of engagement (dashed edges intent -> engagement and intent -> spike), so conditioning
  on those proxies blocks the paths that run through them but not the direct intent -> exposure and intent -> sessions
  paths.
- **Exposure -> sessions (days 0 to +6)** is the effect of interest (ATT).

Implied adjustment set: engagement level, spike, country, device, and calendar date, all measured at or before day -1.
Engagement and the spike are both confounders and descendants of intent, so adjusting for them is required and opens
no new path. No variable on or after day 0 is conditioned on, so no mediator or post-treatment collider enters the
model.

## 2. Unadjusted SMDs (exposed vs unexposed)

| variable | family | mean_exposed | mean_unexposed | smd | variance_ratio | flag |
|---|---|---|---|---|---|---|
| prior_engagement_score | given | 59.470 | 45.603 | +0.748 | 0.957 | FLAG |
| pre28 | level | 82.593 | 57.831 | +0.738 | 1.491 | FLAG |
| baseline | level | 65.015 | 46.215 | +0.712 | 1.428 | FLAG |
| pre7 | level | 23.419 | 15.806 | +0.697 | 1.669 | FLAG |
| spike5 | spike | 17.578 | 11.616 | +0.680 | 1.793 | FLAG |
| max_daily_sessions | consistency | 7.025 | 5.418 | +0.673 | 1.416 | FLAG |
| sd_daily | consistency | 1.717 | 1.403 | +0.671 | 1.333 | FLAG |
| active_days_28 | consistency | 25.214 | 22.728 | +0.670 | 0.498 | FLAG |
| lag_m3 | spike | 3.600 | 2.299 | +0.548 | 1.750 | FLAG |
| active_days_7 | consistency | 6.403 | 5.796 | +0.530 | 0.487 | FLAG |
| lag_m1 | spike | 3.539 | 2.304 | +0.528 | 1.673 | FLAG |
| lag_m4 | spike | 3.541 | 2.352 | +0.504 | 1.730 | FLAG |
| lag_m2 | spike | 3.479 | 2.332 | +0.500 | 1.600 | FLAG |
| lag_m5 | spike | 3.420 | 2.329 | +0.473 | 1.632 | FLAG |
| lag_m7 | spike | 2.911 | 2.073 | +0.434 | 1.404 | FLAG |
| lag_m6 | spike | 2.930 | 2.118 | +0.409 | 1.379 | FLAG |
| spike_diff | spike | 0.689 | 0.314 | +0.325 | 1.964 | FLAG |
| device_type=iOS | categorical | 0.571 | 0.440 | +0.264 | 0.994 | FLAG |
| days_since_active | recency | 1.100 | 1.230 | -0.250 | 0.342 | FLAG |
| spike_ratio | spike | 1.177 | 1.106 | +0.229 | 1.212 | FLAG |
| device_type=Android | categorical | 0.359 | 0.447 | -0.180 | 0.931 | FLAG |
| country=US | categorical | 0.722 | 0.640 | +0.178 | 0.870 | FLAG |
| device_type=Web | categorical | 0.069 | 0.112 | -0.149 | 0.648 | FLAG |
| country=UK | categorical | 0.105 | 0.138 | -0.103 | 0.787 | FLAG |
| trend_slope | trend | 0.013 | 0.008 | +0.094 | 1.456 | no |
| country=AU | categorical | 0.058 | 0.081 | -0.093 | 0.727 | no |
| country=CA | categorical | 0.115 | 0.140 | -0.076 | 0.844 | no |

Variables come from the shared Phase 3 builder (`src/features.py`). baseline_mean is omitted because it is baseline / 23
(identical SMD and variance ratio); sessions on day -1 appears once, as lag_m1. The calendar (index_week) is covered by
Gate A. 24 of 27 covariates have |SMD| >= 0.1. Variance ratios outside
[0.5, 2.0] before adjustment: active_days_28 (0.498), active_days_7 (0.487), days_since_active (0.342). These matter for the Phase 4 balance gate,
which applies the same variance-ratio bounds after weighting.

Files: `outputs/phase2/smd_unadjusted.csv`, `outputs/phase2/love_plot_unadjusted.png`.

## 3. Daily pre-period curves

Mean sessions per user-day by group and relative day, with 95% CIs, in
`outputs/phase2/daily_curves.csv` (also holds the per-day SMD) and `outputs/phase2/daily_curves.png`. Before the spike
both curves drift up slowly over days -28 to -6 (+0.088 sessions/day per
week exposed, +0.056 unexposed), with the exposed curve
0.82 sessions/day higher on average. Both step up on day
-5 and stay elevated through day -1. The per-day SMD rises from
0.41 on day -28 to
0.53 on day -1.

## 4. Spike start day (Change Log rule: largest day-over-day increase in the group mean, days -14 to -1)

| group | spike start day | step (sessions/day) | next-largest step | mean days -28 to -6 | mean days -5 to -1 | relative spike size | baseline trend (per week, days -28 to -6) |
|---|---|---|---|---|---|---|---|
| Exposed | -5 | +0.490 | day -4: +0.121 | 2.827 | 3.516 | 1.244 (+24.4%) | +0.088 |
| Unexposed | -5 | +0.211 | day -7: +0.057 | 2.009 | 2.323 | 1.156 (+15.6%) | +0.056 |

Relative spike size = mean of days -5 to -1 / mean of days -28 to -6
(group mean daily sessions). The winning step is 4.1x the next-largest for exposed
and 3.7x for unexposed, so the start day is not a close call. All steps:
`outputs/phase2/spike_steps.csv`; summary: `outputs/phase2/spike_start.csv`.

## 5. Index date distribution

Index day = days since 2026-02-01 (0 to 13). Daily shares: `outputs/phase2/index_date_shares.csv`; figure:
`outputs/phase2/index_date_shares.png`.

| Metric | Exposed | Unexposed |
|---|---|---|
| Mean index day | 6.65 | 6.47 |
| Share in week 1 (Feb 1 to 7) | 48.6% | 50.3% |

Index-day SMD = 0.045. Max absolute daily share difference = 1.45 pp on
2026-02-02. Daily shares range 6.3% to 8.6% across both groups.

## 6. Calendar trend among unexposed users (H7)

Pre-period rows of the 2,175 unexposed users, 2026-01-04 to 2026-02-13
(41 dates; 148 to 2,175 users per date). Files:
`outputs/phase2/calendar_trend_unexposed.csv`, `outputs/phase2/calendar_trend_unexposed.png`.

- **Raw means by date** (plan view) rise from 1.94 (first 7 dates) to 2.26 (last 7
  dates); slope +0.075 sessions/day per week (95% CI +0.057 to +0.094,
  clustered by user).
- **The raw rise is consistent with relative-day composition.** Each date mixes users at different relative days:
  the first date holds only Feb 1 index users at day -28, the last date only Feb 14 index users at day -1 (inside the
  spike), so later dates over-represent the spike and the pre-spike drift.
- **Supplementary descriptive view (not a plan result).** A model with date and relative-day effects
  (sessions ~ date + relative day) gives a calendar slope of -0.023 per week (95% CI -0.102 to
  +0.055); adjusted means go from 2.11 to 1.97.
  **Identifying assumption:** in the pre-period, calendar day = index day + relative day + a constant, so the slope
  "holding relative day fixed" is the same quantity as a gradient across index-date cohorts. The model reads it as a
  calendar slope only if there is no index-date cohort effect among unexposed users (no systematic difference in
  activity level between users indexed early and late in the campaign). A calendar drift offset by an opposite cohort
  difference would look the same, so calendar drift is not separately identified. The interval is also wide because
  only the 14-day spread of index dates separates calendar from relative time.
- **Weekly cycle.** Adjusted means are 1.88 on weekends vs 2.13 on weekdays. Every 7-day
  window contains each weekday once, so this cancels in the outcome and in 7-day features (plan Section 9).
- **Why this does not affect the ATT design:** index dates are balanced across groups (Gate A), so a common calendar
  pattern affects both groups alike, and index week enters the outcome model (plan Section 9).

## Gate A: index date validity

| criterion | value | threshold | result |
|---|---|---|---|
| Index-day SMD (days since Feb 1), absolute value | 0.045 | < 0.10 | PASS |
| Max absolute daily share difference, Feb 1 to 14 | 1.45 pp (2026-02-02) | <= 3 pp | PASS |
| Spike start day, exposed vs unexposed (Change Log rule) | -5 vs -5 | same relative day | PASS |

**Finding.** All three criteria pass. The unexposed index dates are distributed over the campaign calendar like the exposed dates (mean index day 6.65 vs 6.47; daily shares 6.3% to 8.6%), and both groups show the same spike starting on day -5. Following the plan's interpretation, both groups' index dates are moments when a user was evaluated for targeting, and the spike is part of how the index date was defined. Consequences: index date is not added to the propensity model; index week enters the outcome model only (plan Section 9). The comparison remains conditional on the spike, which is why spike features are required in Phase 3.

## Gate B: targeting rule

**Result: PASS.** Variables with unadjusted |SMD| >= 0.1: prior_engagement_score, pre28, baseline, pre7, spike5, max_daily_sessions, sd_daily, active_days_28, lag_m3, active_days_7, lag_m1, lag_m4, lag_m2, lag_m5, lag_m7, lag_m6, spike_diff, device_type=iOS, days_since_active, spike_ratio, device_type=Android, country=US, device_type=Web, country=UK.

**Targeting rule.** Exposed users differ from unexposed users before day 0 on 24 of 27 covariates with unadjusted |SMD| >= 0.1. (1) Level: pre28 (+0.74), baseline (+0.71), pre7 (+0.70). (2) Consistency: max_daily_sessions (+0.67), sd_daily (+0.67), active_days_28 (+0.67), active_days_7 (+0.53). (3) Spike: spike5 (+0.68), lag_m3 (+0.55), lag_m1 (+0.53), lag_m4 (+0.50), lag_m2 (+0.50), lag_m5 (+0.47), lag_m7 (+0.43), lag_m6 (+0.41), spike_diff (+0.32), spike_ratio (+0.23). (4) Recency: days_since_active (-0.25). (5) Given score: prior_engagement_score (+0.75). (6) Platform and market: device_type=iOS (+0.26), device_type=Android (-0.18), country=US (+0.18), device_type=Web (-0.15), country=UK (-0.10). Below the flag: trend_slope (+0.09), country=AU (-0.09), country=CA (-0.08). The spike window is days -5 to -1: both groups' daily means step up on day -5 (+0.49 sessions/day exposed, +0.21 unexposed) and every day from -5 to -1 stays above every baseline day. Relative to each group's days -28 to -6 mean, the spike is +24% for exposed and +16% for unexposed. Most of the separation is level, consistency, and the score (|SMD| 0.53 to 0.74; score +0.75); the relative spike is a secondary signal (spike_ratio SMD +0.23). Our reading: targeting favored already-engaged users, more often iOS and US users, at a moment of elevated recent activity, and the unexposed index date marks a spike of the same timing but smaller size. Evidence: `outputs/phase2/smd_unadjusted.csv`, `outputs/phase2/love_plot_unadjusted.png`, `outputs/phase2/daily_curves.png`, `outputs/phase2/spike_start.csv`.

## Preliminary hunch verdicts

| hunch | statement | evidence | status |
|---|---|---|---|
| H1 | Unexposed index dates mimic the exposed calendar | Index-day SMD 0.045; max daily share gap 1.45 pp (2026-02-02); mean index day 6.65 vs 6.47; week-1 share 48.6% vs 50.3%. | Open, preliminary: supported |
| H4 | Heavy tails let a few heavy users drive the mean | pre28 skewness 0.73, max 204 vs p99 161; top 1% of users hold 2.4% of pre-period sessions; a p99 cap moves the pre28 mean by -0.14%. | Open, preliminary: skewed but not concentrated in the pre-period; outcome tails tested in Phase 7 |
| H6 | Dormant users are mostly unexposed | Dormant users: 0 of 5,000. Low-activity tail (pooled bottom decile of pre28, <= 31): 76.3% unexposed vs 43.5% of the sample. | Open, preliminary: not testable as stated (0 dormant users); restated as low-end overlap, checked in Phase 4 |
| H7 | A global February trend confounds the comparison | Unexposed, pre-period rows: raw slope +0.075 sessions/day per week (95% CI +0.057 to +0.094); holding relative day fixed -0.023 (95% CI -0.102 to +0.055; supplementary, assumes no index-date cohort effect). Weekend days 1.88 vs weekdays 2.13 (adjusted means). | Open, preliminary: raw rise consistent with relative-day composition (spike plus pre-spike drift); calendar drift not separately identified; immaterial to the ATT because index dates are balanced (Gate A) and index week enters the outcome model |
| H8 | Pre-history is truncated, or signup_date is unreliable | Pre/post-signup session ratio 0.925 (rule: >= 0.50); 732 users, 7,338 user-days, 84.7% non-zero; affected share 14.4% exposed vs 14.9% unexposed. | Open, preliminary: signup_date unreliable, truncation not supported; no tenure feature, sensitivity without affected users |
| H10 | Unexposed index dates are tied to their own spike | Spike start day -5 (exposed) and -5 (unexposed); largest step +0.490 vs next +0.121 (exposed), +0.211 vs next +0.057 (unexposed). | Open, preliminary: supported |
| H11 | The spike window is days -5 to -1 | Start day -5 in both groups; min daily mean on days -5 to -1 vs max on days -28 to -6: 3.42 vs 2.99 (exposed), 2.30 vs 2.12 (unexposed). | Open, preliminary: supported |

## Implications for Phase 3 and 4 (no action taken here)

- Spike features (spike5, spike_diff, spike_ratio, daily lags -7 to -1) are required: the spike is real in both groups
  and larger among exposed.
- Gate A passed, so index week enters the outcome model only, not the propensity model (plan Section 9).
- signup_date is unreliable (Phase 1), so no tenure feature.
- Unadjusted variance ratios for active-day counts are below 0.5; Phase 4 balance must check them after weighting.
- The low-activity tail is mostly unexposed (H6), which may limit ATC overlap.

## Open questions

- The plan's calendar-trend step specifies raw means by date, which remain the plan result. The relative-day-adjusted
  view is supplementary and descriptive; its identifying assumption (no index-date cohort effect) is stated in Section 6.
