# Pre-Analysis Plan: Effect of Ad Exposure on 7-Day App Sessions

- **Date drafted:** 2026-12-04
- **Status:** Signed off 2026-12-08. Any change after this date is recorded in the Change Log (Section 14) with date and reason.
- **Data:** `ads_ci_users.csv`, `ads_ci_ad_exposure.csv`, `ads_ci_activity.csv`, `ads_ci_readme.md`

---

## 1. Disclosure

During an initial exploratory look, the following outcome-based results were seen once:

- the naive exposed vs unexposed difference in day 0 to +6 sessions (about 10.3 sessions)
- a simple OLS estimate (about 3.6 sessions)
- daily mean sessions by group for days 0 to 14

These do not drive any decision below. All method choices are made by outcome-blind diagnostics and pre-period placebos. Every other check to date has used pre-period data only (days -28 to -1).

---

## 2. Guiding Principles

1. **The question stays central.** Did ad exposure cause more sessions in the 7 days after exposure? Any step that does not serve this question is cut.
2. **Design before outcome.** Comparison groups are built and validated without post-period sessions (Rubin's design principle). Post-period data is first opened in Phase 6. This is enforced mechanically (outcome lock):
   - Phases 1 to 5 read only a derived file holding days -28 to -1.
   - The data loader for day 0 onward raises an error while the config flag `OUTCOME_UNLOCKED` is False.
   - Phase 1 checks the full file's structure only (row counts, dates, invalid values), never session totals for day 0 onward.
   - The flag is switched only after the Phase 5 gate is approved, and the switch is recorded in the Change Log.
3. **Leakage firewall at day 0.** Features come only from days -28 to -1. This is enforced in code by an assertion on the maximum relative day used by every feature.
4. **Every method choice has a diagnostic behind it.** No method is chosen by habit or popularity.
5. **Gates are mechanical and fixed now.** Pass criteria and failure actions are set in this document, before any outcome is seen.
6. **Hunches are logged, tested, and closed** with a written verdict (Section 13).

---

## 3. Definitions

| Term | Definition |
|---|---|
| Day 0 | `exposure_date` (the index date for unexposed users) |
| Y (primary outcome) | Total sessions, days 0 to +6 |
| Y_sens | Total sessions, days +1 to +7 |
| pre28 | Total sessions, days -28 to -1 |
| pre7 | Total sessions, days -7 to -1 |
| baseline | Total sessions, days -28 to -6 (23 days); baseline_mean = baseline / 23 |
| spike5 | Total sessions, days -5 to -1 |
| spike_diff | spike5 / 5 minus baseline_mean |
| spike_ratio | (spike5 / 5 + 1) / (baseline_mean + 1); the +1 avoids division by zero |
| e(x) | Propensity score, P(exposed = 1 given pre-period features) |
| ATT weights | Exposed: 1. Unexposed: e(x) / (1 - e(x)) |
| SMD | Standardized mean difference: (exposed mean minus weighted control mean) / pooled unweighted SD |

---

## 4. Locked Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | **Primary estimand: ATT.** Secondary: ATC. | ATT answers what the campaign did for the people it reached. ATC answers "should we widen targeting?" ATE is not estimated because it needs overlap in the top-engagement tier, where controls are expected to be scarce. |
| 2 | **Primary outcome: Y (days 0 to +6)**, as the readme suggests. Sensitivity: Y_sens (days +1 to +7). | Keeps results comparable with the readme's suggestion. The sensitivity window removes day-0 sessions that may have happened before the ad was seen. |
| 3 | **Primary design: ATT weighting + AIPW (doubly robust).** Supporting: 1:1 nearest-neighbor matching on logit e(x), with replacement, caliper 0.2 SD of logit e(x), Abadie-Imbens standard errors. For IPW and AIPW, the full pipeline is bootstrapped (1,000 replicates, propensity refit in each, fixed seed). Any ML nuisance model is cross-fit (5 folds). | AIPW is consistent if either the propensity model or the outcome model is correct. Matching needs replacement because there are more exposed users than controls (2,825 vs 2,175). The bootstrap is invalid for matching (Abadie and Imbens, 2008). |
| 4 | **prior_engagement_score is in the main model**, assumed to be computed before exposure. Sensitivity run without it. | The name says "prior", but its timestamp is undocumented, so this assumption is tested by the sensitivity run rather than by looking at outcomes. |

---

## 5. Verified Facts (pre-period only, already checked)

- 5,000 users: 2,825 exposed and 2,175 unexposed. Each user has 43 days of activity (day -28 to +14). There are no missing values.
- The pre-period spike starts at **day -5 in both groups** (unexposed daily mean 2.12 to 2.33, exposed 2.93 to 3.42) and is roughly flat before that. Unexposed index dates therefore appear tied to each user's own activity.
- The index-date calendar distribution is similar across groups (both average Feb 7, with daily shares of 6 to 9 percent).
- **Data issue:** 7,338 user-days (from 732 users) fall before `signup_date`, and 6,218 of them (85 percent) have non-zero sessions. `signup_date` may be unreliable. All signups are on or before Jan 28 and all index dates are on or after Feb 1, so every pre-signup day lies in the pre-period. Investigating this issue is therefore outcome-blind.

---

## 6. Phase 0: Problem Statement and Assumptions

**Goal:** Fix exactly what is being estimated and what must be true for the estimate to be causal.

**Problem statement (for the write-up):**
> A two-week paid ad campaign (Feb 1 to Feb 14, 2026) promoted a new feature to a non-randomly selected group of existing users. Targeting favored users with higher prior engagement and recent activity spikes. We estimate the average treatment effect on the treated (ATT): among users who entered the campaign, how many additional app sessions did they have in the 7 days starting on their entry date (day 0 to day +6), compared with what they would have had without the campaign? Because exposure was not randomized, we estimate the counterfactual from unexposed users who look the same on all pre-period behavior, and we state and stress-test every assumption this requires.

**Treatment definition:** "Entered the campaign on date d." Dose varies. A Feb 1 entrant had the campaign running on all 7 days of their outcome window, while a Feb 14 entrant had about 0 more campaign days. The estimate is therefore an average over a mix of exposure intensities, and dose is examined in Phase 8 (H14).

**Assumptions:**

| Assumption | Statement | How it is addressed |
|---|---|---|
| Unconfoundedness | Given pre-period behavior and the given covariates, exposure is as good as random | Cannot be tested directly. Supported by balance (Phase 4) and placebos (Phase 5). Stress-tested by Cinelli-Hazlett sensitivity analysis (Phase 7). |
| Overlap | Every exposed user has comparable unexposed users | Propensity overlap plots and a trimming rule (Phase 4) |
| SUTVA | One user's exposure does not change another user's sessions, and there are no hidden versions of treatment beyond dose | Stated as an assumption. Dose is handled by H14. Network spillover is assumed small for an individual-use app. |
| First impression, no anticipation | `exposure_date` is the first impression, and users do not change behavior before it because of the campaign | Evidence: unexposed users show the same day -5 spike, so the ad cannot have caused it. Tested further by the with vs without spike features run (Phase 7). |
| Index date validity | Unexposed index dates are fair comparison moments | Phase 2 gate (H1, H10) |
| Treatment misclassification | Some "unexposed" users may have seen ads | Stated as a limitation. It biases the estimate toward zero, so it makes the estimate conservative. |

**Why:** The estimand determines the weights, the trimming rule, and what the memo can claim. Writing down assumptions now means each one has a planned test.

**Gate:**
- **Pass:** The problem statement, treatment definition, and assumption table are signed off.
- **If it fails:** Revise this section before Phase 1 starts.

---

## 7. Phase 1: Data Integrity (no outcome analysis)

**Goal:** Trust the data before modeling it.

**Steps:**
1. **Keys and joins:** 5,000 unique `user_id` values, identical across all 3 files. No duplicate user-days. Row counts are unchanged after each join.
2. **Complete windows:** Every user has exactly one row for each relative day from -28 to +14, with consecutive dates.
3. **Session values:** No negatives or non-integers. Describe the distribution and tails of daily pre-period sessions and of pre28 (skewness, 99th percentile, maximum).
4. **Dormant users:** Count users with zero sessions in days -28 to -1, by group.
5. **Category levels:** Counts of country and device by group. Flag any level with fewer than 50 users.
6. **Pre-signup sessions:** For the 732 affected users, compare mean daily sessions on pre-signup days with mean daily sessions on post-signup days. Both sets of days are restricted to days -28 to -1. Also compare the share of affected users by group.

**Why:** Silent join errors, missing days, or a bad date field would corrupt every feature built later. If `signup_date` is wrong, any tenure or truncation logic would add error rather than remove it.

**Gate:**
- **Pass criteria:** Keys, windows, and values pass as stated. A written decision is made for each anomaly (keep, fix, or exclude) with a reason.
- **Signup rule (fixed now):** If the mean daily sessions before signup is at least 50 percent of the post-signup pre-period mean for the same users, `signup_date` is declared unreliable. In that case:
  - no truncation adjustment is applied
  - tenure is excluded from the primary model
  - a sensitivity run excludes the 732 affected users

  Otherwise, `signup_date` is trusted. Tenure and a new-user flag enter the feature set, and days before signup are treated as missing rather than zero.
- **Heavy tails:** No user is excluded for high activity in the primary analysis. Winsorization is a Phase 7 sensitivity check.
- **If it fails:** A key or window failure stops the analysis until it is fixed and documented.

---

## 8. Phase 2: Assignment Mechanism

**Goal:** Reverse-engineer how targeting worked, because the eligible methods depend on it.

**Steps:**
1. **Causal DAG from domain knowledge:**
   - prior engagement, the recent activity spike, country, device, and calendar date each affect both exposure and future sessions
   - the spike also fades on its own (regression to the mean)
   - unobserved intent or interest in the new feature affects both exposure and sessions; this is the main threat that cannot be tested
2. **SMDs** for every pre-period variable, exposed vs unexposed, before any adjustment.
3. **Daily pre-period curves** (days -28 to -1) by group, to confirm the size and start day of the spike.
4. **Index date distribution** by group: daily shares and an SMD on the index day number.
5. **Calendar trend** among unexposed users only: mean daily sessions by calendar date, restricted to dates in each user's pre-period.

**Why:** Unconfoundedness only holds if we condition on the signals targeting used. The DAG says which variables those should be, and the data confirms or corrects that.

**Gate A, index date validity (separate written finding):**
- **Pass:** All of the following hold:
  - the index-day SMD is below 0.1
  - no calendar day differs in share by more than 3 percentage points between groups
  - both groups show a spike starting on the same relative day
- **Interpretation if it passes:** Both groups' index dates are moments when a user was evaluated for targeting, and the spike is part of how the index date was defined.
- **If it fails:** Add index date to the propensity model, and record index date validity as a key limitation in the memo.

**Gate B, targeting rule:**
- **Pass:** A written description of the targeting rule exists, naming every variable with unadjusted |SMD| of at least 0.1 and the spike window, and it is backed by the curves and SMD table.
- **If it fails:** If no pre-period differences appear, that contradicts the readme. Recheck the joins from Phase 1 before continuing.

---

## 9. Phase 3: Feature Engineering (days -28 to -1 only)

**Goal:** Capture every signal targeting could have used, each with a documented reason.

**Steps:**

| Family | Features | Reason |
|---|---|---|
| Level | pre28, pre7, baseline (days -28 to -6) | Normal engagement level. The main confounder. |
| Spike | spike5 (days -5 to -1), spike_diff, spike_ratio, and each of days -7 to -1 as separate features | Targeting favored spikes, and the spike starts at day -5. Using separate daily features lets the model learn the spike's shape without depending on one window choice. |
| Recency | Sessions on day -1, days since last active (capped at 28) | Very recent activity drives both targeting and near-term use. |
| Consistency | Active days in days -7 to -1 and in days -28 to -1, std of daily sessions, max daily sessions | A steady user and a bursty user with the same total behave differently. |
| Trend | OLS slope of daily sessions over days -28 to -6 | Separates rising or fading users from the spike. The spike days are excluded so trend and spike measure different things. |
| Given | prior_engagement_score, country, device | Provided covariates |
| Tenure | Days from signup to index date, new-user flag | **Only if Phase 1 trusts `signup_date`** |
| Calendar | Index week (Feb 1 to 7 vs Feb 8 to 14) | Absorbs global time trends. Goes in the outcome model, and in the propensity model only if Gate A finds the date distributions differ. |

- **Functional form:** Continuous features enter the logistic propensity model as natural cubic splines (4 degrees of freedom).
- **Exact linear dependencies are removed from the model:** pre28 equals baseline plus spike5, and spike5 equals the sum of days -5 to -1. All of these are still balance-checked in Phase 4.
- **Engagement score timing check (pre-period only):** Correlate prior_engagement_score with mean daily sessions in each pre-period week (days -28 to -22, -21 to -15, -14 to -8, -7 to -1).
  - If the correlation rises toward day -1, the score was likely computed near the index date.
  - The outcome is never used for this check.
  - Under Locked Decision 4, the score stays in the main model whatever this check shows. The result is reported, and the without-score run in Phase 7 covers the risk.
- **Day of week:** Every 7-day window contains each weekday exactly once, so day-of-week effects cancel in both the outcome and the 7-day features.

**Why:** Every feature has a domain reason tied to the targeting rule or to future sessions, which avoids including variables just because they are available.

**Gate:**
- **Pass:** Every column in the feature table has a documented reason, and the code asserts that the maximum relative day used by any feature is -1.
- **If it fails:** If the assertion fails, the feature is rebuilt or dropped. No exceptions.

---

## 10. Phase 4: Design Stage (outcome stays hidden)

**Goal:** Build a weighted comparison group that matches the exposed group on all pre-period features, without looking at post-period sessions.

**Steps:**
1. **Propensity model:** Logistic regression with the Phase 3 features and splines. Coefficients are checked against the Phase 2 targeting rule as a consistency check. Gradient boosting (cross-fit) is used only if logistic regression fails the balance gate. The model is judged on balance, not AUC. An AUC above 0.9 is treated as an overlap warning.
2. **Overlap:**
   - Plot e(x) by group.
   - **Primary trimming rule:** drop exposed users whose e(x) is above the maximum e(x) among unexposed users (common support).
   - For ATT, only dropping exposed users changes the estimand, so report the number and percent of exposed users trimmed. If more than 10 percent are trimmed, the estimand is relabeled "ATT on the common-support population" in all outputs.
3. **Balance:**
   - Compute SMDs and variance ratios under ATT weights, for every covariate.
   - Include squared terms of baseline, spike5, pre28, and prior_engagement_score.
4. **Weight diagnostics:** Report the Kish effective sample size of the weighted control group and the largest single control's share of total control weight.
5. **Held-out balance check:** Refit the propensity model without "max daily sessions (days -28 to -1)" and confirm it still balances. Then return it to the model.
6. **Weighted pre-period curves:** Plot exposed vs weighted control daily curves for days -28 to -1. Because the daily lags are model inputs, these curves are reported as descriptive only, not as independent proof.
7. **ATC overlap (secondary estimand):** The ATC needs exposed look-alikes for unexposed users, which may be scarce at the low end (dormant users, H6).
   - ATC weights: unexposed users get 1, and exposed users get (1 - e(x)) / e(x).
   - ATC trimming rule: drop unexposed users whose e(x) is below the minimum e(x) among exposed users. Report the number and percent dropped. If more than 10 percent are dropped, the estimand is relabeled "ATC on the common-support population".

**Why:** Balance is what makes the comparison credible. The held-out check tests whether balance extends beyond the variables the model was given.

**Gate:**
- **Pass criteria:** All of the following hold:
  - every covariate and squared term has |SMD| below 0.1
  - every variance ratio is between 0.5 and 2
  - the held-out variable has |SMD| below 0.1
  - the control effective sample size is at least 25 percent of the unexposed count
  - no single control carries more than 1 percent of total control weight
- **If it fails:**
  - On the first failure, return to Phase 3 for missing features or add interactions.
  - On the second failure, switch to cross-fit gradient boosting.
  - If weight diagnostics alone fail, apply the trimming rule and report the change.
- **No effect is estimated until this gate passes.**
- **ATC gate (secondary, does not block the ATT):** Under ATC weights, the same balance and weight criteria must hold: |SMD| below 0.1, variance ratios between 0.5 and 2, an exposed effective sample size of at least 25 percent of the exposed count, and no single exposed user carrying more than 1 percent of total exposed weight. If this gate fails after the same fallback steps, the ATC is reported as "not estimable under this design" rather than estimated.

---

## 11. Phase 5: Method Choice by Evidence

**Goal:** Confirm the primary estimator with outcome-blind evidence before it is run on the real outcome.

**Steps:**
1. **Pre-period placebo:**
   - Rebuild the level, recency, consistency, trend, and given features using days -28 to -15 only.
   - Refit the propensity model on these features.
   - Estimate the "effect" on placebo outcome = total sessions, days -14 to -8.
   - The ads cannot affect the past, so a valid method should return about zero.
   - Run the placebo for AIPW, IPW, regression adjustment, matching, and DiD (pre window days -21 to -15).
2. **Stated limitation:** Actual exposure depended on the day -5 to -1 spike, which the placebo cannot reproduce. The placebo therefore tests the handling of level and trend confounding, not spike confounding. A placebo window inside the spike (days -5 to -1) would fail by design, because the spike itself drove targeting. That is evidence for conditioning on the spike, not a flaw in the method.
3. **DiD as a bound, not a rejected method:**
   - Lagged-outcome adjustment (AIPW) and DiD rely on different identifying assumptions and bracket the true effect (Angrist and Pischke, *Mostly Harmless Econometrics*, ch. 5).
   - Two DiD versions are pre-specified:
     - (a) spike-anchored, with pre window days -7 to -1
     - (b) baseline-anchored, using 7 times baseline_mean as the pre value
   - Selection on a transient positive spike means spike-anchored DiD assumes exposed users would have stayed at their spiked level, so it likely **understates** the effect.

**Why:** A placebo with a known answer of zero is the most direct outcome-blind test of whether a method removes selection bias.

**Gate:**
- **Placebo pass:** |placebo estimate| is at most 0.1 SD of the placebo outcome among exposed users. The 95 percent CI is reported but is not the pass rule, because with n = 5,000 a CI can exclude zero for a trivially small bias.
- **Primary estimator:** AIPW is confirmed as primary, in writing, if it passes both the placebo and the Phase 4 gate.
- **If AIPW fails:** Return to Phase 3 once and rerun Phases 4 and 5. If it fails again, the result is reported as a bracket (DiD to AIPW), with the memo's language downgraded to "suggestive".
- Methods that fail the placebo are shown in the reconciliation table but are labeled as failing.

---

## 12. Phases 6 to 9

### Phase 6: Estimation

**Goal:** Estimate the effect with the pre-committed method. This is the first time post-period sessions are used.

**Steps:**
1. **Primary:** AIPW ATT on Y with a 95 percent percentile bootstrap CI (1,000 replicates, full pipeline refit, fixed seed). The outcome model is linear regression on the Phase 3 features plus index week.
2. **Secondary:** AIPW ATC with the same procedure, only if the Phase 4 ATC gate passed.
3. **Supporting estimates, side by side:** ATT-weighted IPW, regression adjustment, matching (Abadie-Imbens SE), and both DiD bounds.
4. **Reconciliation table:** naive, then regression, then matching, then IPW, then AIPW. No layer is assumed to shrink the estimate.
5. **Estimator agreement:** Bootstrap the difference between AIPW and each supporting estimator, rather than comparing overlapping CIs. Estimates from the same data are correlated, so overlapping CIs are a weak test.
6. **Absolute and relative lift:**
   - Absolute: extra sessions per exposed user.
   - Relative: ATT divided by the estimated counterfactual mean Y(0) among exposed users, with a bootstrap CI on the ratio.

**Why:** Estimates side by side show how much each layer of adjustment matters. Pre-commitment prevents choosing the most favorable number.

**Gate:**
- **Pass:** AIPW remains the headline estimate in all cases.
- **If it fails:** If the bootstrap CI of the difference between AIPW and IPW or matching excludes zero, investigate (functional form, overlap, influential weights) and report the discrepancy in the memo. The primary estimator is not switched.

### Phase 7: Robustness and Sensitivity

**Goal:** Show what it would take to change the conclusion.

**Steps:**

| Test | Purpose |
|---|---|
| Y_sens (days +1 to +7) | Day-0 sessions may precede the impression (H5) |
| Outcome winsorized at the pooled 99th percentile; Poisson outcome model in AIPW | Heavy users or count structure driving the effect (H4) |
| With vs without spike features | How much the spike confounds the result. It also bounds the risk that exposure timing is wrong (H12). |
| With vs without prior_engagement_score | Locked Decision 4, score timing (H3) |
| Leave-one-feature-family-out | Which feature families the estimate depends on |
| Excluding the 732 pre-signup users | Data quality (H8), only if Phase 1 declares `signup_date` unreliable |
| Trimming at 0.05/0.95 and 0.10/0.90; overlap weights | Stability at the overlap edges |
| Shuffled-label placebo (200 permutations) | **Code check only:** confirms the pipeline returns about zero when there is no signal. It does not test identification. |
| Cinelli-Hazlett sensitivity on the linear outcome model | How strong an unobserved confounder would have to be to explain the effect away, benchmarked against prior_engagement_score and pre7 |
| Days +7 to +14 (descriptive) | Whether the effect persists or fades |
| Optional: wild cluster bootstrap by index date | Shared calendar shocks. With only 14 clusters, standard cluster-robust SEs are unreliable. |

**Why:** Unconfoundedness cannot be tested, so the honest approach is to show how fragile or robust the estimate is.

**Gate:**
- **Conclusion holds if:** The ATT keeps its sign and its 95 percent CI excludes zero under Y_sens, winsorization, Poisson, without the score, both trimming thresholds, and overlap weights.
- **Robustness label:** The result is labeled "robust to unobserved confounding" only if it stays positive under a confounder as strong as prior_engagement_score. The pre7 benchmark is reported as a stress case.
- **If it fails:** The memo names each condition under which the conclusion weakens.

### Phase 8: Heterogeneity and Business Meaning (secondary)

**Goal:** Turn the estimate into a targeting decision without fishing.

**Steps:**
1. **Pre-specified segments only:**
   - Engagement tier: pooled terciles of prior_engagement_score (H9).
   - Spike: spike_ratio above vs at or below the pooled median.
   - Exposure week: Feb 1 to 7 vs Feb 8 to 14, as a proxy for dose (H14).
2. **Segment ATTs come from AIPW within each segment.** The difference across segments is tested with Holm correction across the 3 segment tests.
3. **Key business question:** Did targeting pick users the ad moved, or users who would have engaged anyway? Answered by comparing lift across engagement tiers.
4. **Incremental sessions** = ATT times the number of exposed users in the estimation population.
5. **State these gaps:**
   - CIs are wide in the top tier because controls are scarce.
   - There is no cost data, so no ROI.
   - Sessions measure engagement, not adoption of the new feature.
6. **Recommendation:** Run randomized holdouts in future campaigns.

**Why:** Segment results guide future targeting. Pre-specifying them and correcting for multiple tests prevents false discoveries.

**Gate:**
- **Pass:** The three segments above are labeled confirmatory (secondary). Any other cut is labeled exploratory and kept out of the memo's recommendation.
- **If it fails:** A segment with fewer than 100 effective controls is reported as "insufficient overlap", with no estimate.

### Phase 9: Deliverables

**Goal:** A reproducible, decision-ready package.

**Steps:**
1. **Notebook:** Organized by phase, runs top to bottom with a fixed seed, and states each gate result. Dependencies are listed in `requirements.txt`.
2. **Memo for marketing (1 to 2 pages):** The answer first, then confidence, assumptions, limitations, and the recommendation.
3. **Four key visuals:**
   - raw vs weighted pre-period daily curves
   - balance (love) plot
   - estimate reconciliation chart
   - sensitivity result (Cinelli-Hazlett contour or a robustness forest plot)
4. **The final hunch log**, with every hunch closed.

**Why:** Reviewers judge reasoning and communication as much as the number.

**Gate:**
- **Pass:** The notebook reruns cleanly from a fresh kernel and reproduces every number in the memo.
- **If it fails:** Fix it before submission.

---

## 13. Hunch Log

| # | Hunch | Test | Phase | Status |
|---|---|---|---|---|
| H1 | Unexposed index dates mimic the exposed calendar | Daily shares and index-day SMD by group | 2 | Open (preliminary: distributions similar) |
| H2 | Spike-driven regression to the mean biases the naive estimate and DiD | Pre-period curves; spike-anchored vs baseline-anchored DiD vs AIPW | 2, 5 | Open |
| H3 | prior_engagement_score timing is unknown | Correlation with each pre-period week (pre-period only); with vs without score run | 3, 7 | Open |
| H4 | Heavy tails let a few heavy users drive the mean | Tail summary; winsorized and Poisson reruns | 1, 7 | Open |
| H5 | Day-0 sessions partly precede the impression | Y_sens (days +1 to +7) rerun | 7 | Open |
| H6 | Dormant users are mostly unexposed | Dormant counts by group; overlap plot | 1, 4 | Open |
| H7 | A global February trend confounds the comparison | Calendar trend among unexposed users | 2 | Open |
| H8 | Pre-history is truncated, or `signup_date` is unreliable | Pre-signup vs post-signup session levels | 1 | Open |
| H9 | Targeting picked users with the smallest lift | AIPW ATT by engagement tier | 8 | Open |
| H10 | Unexposed index dates are tied to their own spike | Spike start day by group | 2 | Open (preliminary: both spike at day -5) |
| H11 | The spike window is days -5 to -1 | Daily pre-period curves | 2, 3 | Open (preliminary: supported) |
| H12 | `exposure_date` is the first impression | Spike present in unexposed users; with vs without spike features | 0, 7 | Open |
| H13 | Fewer controls than exposed users cause extreme weights | Effective sample size, maximum weight share | 4 | Open |
| H14 | The effect varies by exposure week (dose) | AIPW ATT by exposure week | 8 | Open |

---

## 14. Change Log

| Date | Section | Change | Reason |
|---|---|---|---|
| 2026-12-04 | All | Initial draft | |
| 2026-12-08 | Header | Plan signed off, including all thresholds as drafted | Sign-off before any analysis |
| 2026-12-08 | 2 (Principle 2) | Added the mechanical outcome lock (derived pre-period file, loader error, config flag) | Turns "design before outcome" into an enforced rule rather than a promise |
| 2026-12-08 | 10 (Phase 4), 12 (Phase 6) | Added the ATC overlap step, ATC trimming rule, and ATC gate. The ATC is estimated only if its gate passes. | The ATC needs exposed look-alikes at the low end, where dormant users may be almost all unexposed (H6) |
| 2026-12-08 | 8 (Phase 2, Gate A) | Clarification, set before Phase 2 runs. A group's "spike start day" is the relative day in -14 to -1 with the largest day-over-day increase in that group's mean daily sessions. SMD uses pooled SD = sqrt((var_exposed + var_unexposed) / 2), computed before weighting. | Makes "spike starting on the same relative day" and the SMD definition mechanical |
| 2026-12-08 | 9 (Phase 3) | Clarification. A continuous feature gets a natural cubic spline only when its quantile knots are distinct. active_days_7 and days_since_active have tied knots, so they enter the propensity model linearly. | Splines cannot be built on tied knots. Balance passed, and the rule never changed across 500 bootstrap resamples (internal review) |
| 2026-12-08 | 11 (Phase 5) | Placebo specification, fixed before Phase 5 runs:<br>(1) The placebo index is day -14. Placebo features are built by the same feature builder, shifted 14 days: spike analog days -19 to -15, lags days -21 to -15, baseline analog days -28 to -20, trend over days -28 to -20, active days in days -21 to -15 and -28 to -15, days_since_active counted from day -14 with cap 14, plus the given features.<br>(2) Placebo leakage cutoff: every placebo feature window must end at day -15 or earlier, enforced in code.<br>(3) Placebo outcome: total sessions, days -14 to -8. Placebo DiD pre window: days -21 to -15. Baseline-anchored placebo DiD uses 7 times the baseline analog mean.<br>(4) The gate is decided on the version that includes prior_engagement_score, which mirrors the real pipeline. A version without the score is also reported. If only the version without the score fails, this is recorded as a caveat: the score carries substantial adjustment weight. It links to the Phase 7 run without the score.<br>(5) Code check, not a gate: a known effect is added to the placebo outcome of exposed users, and each estimator must recover it. | Includes the spike-analog family so the placebo tests the identical pipeline. The score correlates 0.863 with the placebo outcome week, and its timing is unknown, so both versions are reported |
| 2026-12-08 | 11, 12 (Phases 5 and 6) | Implementation clarifications, recorded before any real outcome is accessed:<br>(a) Matching and regression adjustment estimate the ATT on the ATT-trimmed exposed population, the same population as AIPW and IPW.<br>(b) The bootstrap resamples users with replacement within each exposure group separately, so group sizes stay fixed.<br>(c) The ATC placebo threshold is 0.1 times the SD of the placebo outcome among unexposed users (the ATC target population). The exposed-SD threshold is also reported. Non-gating.<br>(d) DiD bounds are unweighted, on the full untrimmed sample, with Welch standard errors.<br>(e) Matching SEs use the Abadie-Imbens (2006) form, which treats e(x) as known. A simulation check found it calibrated (SE/SD 0.96 to 1.06). | Internal review of Phase 5 |
| 2026-12-08 | 12 (Phase 6) | Estimator agreement and relative lift, fixed before unlock:<br>IPW and regression adjustment vs AIPW: a paired bootstrap of the difference (same replicates). They disagree if the 95 percent CI excludes zero.<br>Matching vs AIPW: a z-test on the difference using sqrt(SE_AIPW^2 + SE_match^2). They disagree if abs(z) > 1.96. This ignores the positive correlation between estimators, so it is lenient, and it is reported as such.<br>DiD bounds are not tested for agreement, because they are bounds.<br>Relative lift = ATT / (mean Y among included exposed users minus ATT), with the CI from the same bootstrap replicates.<br>DiD bounds are reported with the caveat that the placebo DiD estimates were +0.35 (spike-anchored) and +0.48 (baseline-anchored), with CIs excluding zero, which indicates a pre-trend. | The plan required a bootstrap of the difference, but the bootstrap is invalid for matching (plan Locked Decision 3) |
| 2026-12-08 | 11, 12 (Phases 5 and 6) | Supersedes item (d) of the previous clarification. DiD bounds use the ATT-trimmed population, unweighted, with Welch SEs. This excludes the exposed users trimmed for lack of overlap, the same population as every other ATT estimator. Placebo DiD values are recomputed and reported on this population. | Consistency with (a), as recommended in internal review. Decided before any real outcome is accessed |
| 2026-12-08 | 12, 7 (Phases 6 and 7) | Interpretation rules, fixed before unlock:<br>(1) The with-score AIPW ATT is the primary result.<br>(2) The without-score ATT (Phase 7) is an upper reference: if the score were computed after day 0, adjusting for it would bias the primary estimate toward zero, never away from it.<br>(3) The spike-anchored DiD is not treated as a clean lower bound, because the placebo DiD showed a positive pre-trend. The DiD estimates are reported as supporting context with that caveat, not as a formal bracket.<br>(4) The memo cites the CI of the primary estimate, not only gate PASS/FAIL. | Internal review of Phase 5 (score sensitivity, placebo DiD pre-trend) |
| 2026-12-08 | 12 (Phase 6) | Agreement-test materiality and investigation protocol, fixed before unlock:<br>(1) A statistically significant disagreement, under the agreement rules above, is material only if abs(difference) > 0.1 times the SD of Y among included exposed users, the same scale as the placebo threshold. Non-material disagreements are reported as such.<br>(2) A material disagreement triggers three pre-set diagnostics, all reported:<br>&nbsp;&nbsp;(a) IPW and AIPW with control weights capped at their 99th percentile<br>&nbsp;&nbsp;(b) estimates within propensity-score quintiles, to locate where the estimators diverge<br>&nbsp;&nbsp;(c) the outcome model refit with squared terms of config.SQUARED_TERMS<br>The primary estimator is not switched.<br>(3) The incremental sessions CI is the ATT CI times the fixed number of included exposed users. | The dry run on the placebo showed that the paired bootstrap flags gaps of 0.25 to 0.30 sessions, because estimators on the same data are highly correlated. A materiality scale keeps statistically detectable but trivial gaps from being read as conflicts |
| 2026-12-08 | 15 (new) | Added Section 15, which fixes every remaining Phase 7 and Phase 8 analytic choice before the outcome unlock. | Internal pre-unlock review listed the remaining degrees of freedom |
| 2026-12-08 | 12, 7 (Phases 6 and 7) | Correction to interpretation rule (2) of the previous entry. If the score were computed after day 0, the direction of the resulting bias is not guaranteed. If the score rises with post-exposure activity, adjusting for it biases the estimate toward zero, but a collider path could bias it either way. The without-score run is therefore reported as an alternative estimate, not as a guaranteed upper bound. | Internal pre-unlock review: the earlier wording was too strong |
| 2026-12-08 | 12 (Phase 6) | Correction: on the ATT-trimmed population, the placebo DiD values cited in the agreement entry are +0.353 (spike-anchored) and +0.471 (baseline-anchored). The +0.35 and +0.48 cited earlier were full-sample values. | Consistency with the DiD population entry |
| 2026-12-08 | 2 (Principle 2) | load_activity_full() now also checks that the raw file's days -28 to -1 match the derived pre-period file exactly, and raises an error otherwise. | Guarantees that the analyzed outcome comes from the same data the design was built on |
| 2026-12-08 | 2 (Principle 2) | OUTCOME UNLOCKED at 15:23 PST. config.OUTCOME_UNLOCKED set to True after the Phase 5 gate, the Phase 6 dry run and the pre-unlock review were approved, and the project owner approved the unlock. Phase 6 real mode runs once, using the script as reviewed. No analysis choice changes after this point without a dated entry here. | Planned unlock (plan Section 2, Principle 2) |
| 2026-12-08 | 15.1 (Phase 7) | Clarifications, recorded after the Phase 6 run but before any Phase 7 result exists:<br>(1) The winsorizing cap is the 99th percentile of Y over all 5,000 users, computed before trimming.<br>(2) The permutation p-value is two-sided: (1 + count of abs(permutation estimate) >= abs(observed ATT)) / (1 + config.N_PERMUTATIONS).<br>(3) The Cinelli-Hazlett implementation is validated against the published Darfur example before use. The robustness label refers to the OLS exposure coefficient, not to the AIPW estimate.<br>(4) The without-spike-features variant also reports the spike features' imbalance under its weights.<br>(5) Disclosure: bootstrap replicates re-trim between 0 and 124 exposed users under the common-support rule. This mainly widens the observed-mean interval, and is stated in the reports. | Internal review of Phase 6 |
| 2026-12-08 | 12 (Phase 6) | Wording-only correction to the generated Phase 5 and 6 reports. The without-score ATT is described as "an alternative estimate, not a guaranteed upper bound", matching the corrected interpretation rule (2). The reports were regenerated, and all 71 CSV and JSON outputs are byte-identical before and after (reports/d1_checksum_proof.md). | Internal review of Phase 6 (finding D1) |
| 2026-12-08 | 12, 15 (Phases 6 to 8) | POST-HOC disclosure, not pre-registered (reports/posthoc_disclosures.md, src/posthoc_disclosures.py).<br>In 4 of 1,000 bootstrap replicates, one control (user 102109) receives a near-1 propensity after the refit and up to 41.5% of control weight. This inflates bootstrap SDs (AIPW SD 0.318 vs robust SD 0.217) while leaving percentile intervals essentially unchanged (+3.461 to +4.358 vs +3.460 to +4.342 without them).<br>The Phase 8 z-tests are shown next to two robust alternatives, a MAD-based SE and excluding replicates beyond 4 robust SD. Under both, the engagement test stays significant, the week test stays null, and the spike test (pre-registered Holm p 0.0501) becomes significant. The spike result is therefore reported as borderline.<br>No pre-registered number or verdict changes. | Internal review of Phases 7 and 8 (finding E1) |
| 2026-12-08 | 13 (Hunch log) | The hunch verdict rules were set at Phase 8, after the results, and are labeled as such. H2 now reads "supported (DiD); immaterial for the AIPW estimate given level features". H5 now reads "restated: immaterial to the conclusion; timing within day 0 not observable". H9 is stated on the pre-specified absolute scale, with the reversed descriptive relative pattern and the non-monotone tiers noted. The pre7 sensitivity benchmark is documented as uninformative because of collinearity (partial R2 0.0001 with exposure). | Internal review of Phases 7 and 8 (findings E2 to E5) |

---

## 15. Addendum: Phase 7 and 8 Specifications (fixed 2026-12-08, before the outcome unlock)

These specifications remove every remaining analytic choice in Phases 7 and 8, so nothing is decided after the outcome is seen.

### 15.1 Phase 7 (robustness)

**Defaults**
- Every variant uses the AIPW ATT pipeline from Phase 6, refitting the propensity model, trimming and outcome model, unless stated otherwise.
- Every variant reports a 95 percent percentile CI from config.N_BOOT group-stratified bootstrap replicates, with config.SEED.

| Variant | Exact specification |
|---|---|
| Y_sens | Outcome = sessions on days +1 to +7. Features unchanged. |
| Winsorized | Y capped at the 99th percentile of Y pooled over all users in the analysis (config.WINSOR_PCT). |
| Poisson | AIPW with a Poisson GLM (log link) outcome model on the same outcome-model features. |
| Without spike features | The entire registry spike family is removed from both models: lag_m7 to lag_m1 and spike_ratio. spike5 and spike_diff are already excluded from the models. |
| Without score | prior_engagement_score removed from both models. |
| Leave-one-family-out | For each registry family used in the models (level, spike, recency, consistency, trend, given, calendar), remove that family from both models. The given family is removed as a block: score, country and device together. Calendar (index_week) is in the outcome model only. |
| Exclude pre-signup users | The 732 users with sessions before signup_date are removed. |
| Symmetric trimming | e(x) is fitted on the full sample. Users of either group with e outside [0.05, 0.95], or outside [0.10, 0.90], are removed. AIPW is then computed on the rest. The bootstrap refits and re-trims in every replicate. Report the percent of exposed users removed, and relabel the estimand if it is above config.TRIM_RELABEL_SHARE. |
| Overlap weights | Overlap-weighted (ATO) difference in means with normalized weights: exposed 1 - e, unexposed e (Li, Morgan and Zaslavsky, 2018). Labeled as the overlap population, not the ATT. |
| Shuffled-label placebo (code check) | Exposure labels are permuted config.N_PERMUTATIONS times, and the full AIPW pipeline is rerun each time (point estimates only). The check passes if abs(mean permutation estimate) <= 0.1 SD of Y among included exposed users. The permutation p-value of the observed ATT is reported. |
| Cinelli-Hazlett | An OLS regression of Y on exposure plus the outcome-model features (linear terms), on the ATT-trimmed sample, unweighted. The seven daily lags are replaced by pre7 (their sum), so pre7 can serve as a single benchmark covariate. Report the exposure coefficient, the robustness values RV (q = 1) and RV (q = 1, alpha = 0.05), and bias-adjusted estimates and CIs for confounders 1, 2 and 3 times as strong as prior_engagement_score and as pre7. |
| Persistence (descriptive) | AIPW ATT on sessions summed over days +7 to +14. A descriptive daily AIPW ATT curve for days 0 to +14. |
| Wild cluster bootstrap | Not run. AIPW is not a linear regression; Gate A passed on calendar balance; and index_week is in the outcome model. |

**Robustness labels**
- "Robust to unobserved confounding": the bias-adjusted lower 95 percent CI bound stays above zero for a confounder 1 times as strong as prior_engagement_score.
- "Directionally robust": only the bias-adjusted point estimate stays above zero.
- The pre7 benchmark is reported as a stress case.

**Phase 7 gate** (unchanged from Section 12): the ATT keeps its sign, with a CI excluding zero, under Y_sens, winsorization, Poisson, without the score, both trimming thresholds, and overlap weights.

### 15.2 Phase 8 (heterogeneity)

**Segments**, with cutoffs computed on all 5,000 users before trimming:
- Engagement tier: terciles of prior_engagement_score.
- Spike: spike_ratio above vs at or below its median.
- Exposure week: index_week (Feb 1 to 7 vs Feb 8 to 14).

**Segment estimate**
- The AIPW ATT is computed on the segment's users (exposed and unexposed), using propensity and outcome predictions from the full-sample fit. Models are not refit within segments.
- Weighted balance is reported within each segment.
- The CI comes from the full-sample bootstrap: each replicate refits on the whole sample, then computes the segment estimates.

**Segment difference tests**
- High minus low engagement tier.
- High minus low spike.
- Early minus late exposure week.
- Each test uses z = difference / bootstrap SE of the difference, two-sided, with Holm correction across the three tests at alpha = 0.05.

**Rules**
- **Insufficient overlap:** a segment whose weighted controls have a Kish ESS below config.MIN_SEGMENT_EFFECTIVE_CONTROLS is reported as "insufficient overlap" with no estimate.
- **Labels:** these three tests are confirmatory (secondary). Any other cut is exploratory.
