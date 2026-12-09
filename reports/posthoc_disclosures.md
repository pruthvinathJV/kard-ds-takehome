# Post-hoc Disclosures (not pre-registered)

Everything in this file was added after the Phase 7 and 8 results, following internal review. **No pre-registered
number changes.** The pre-registered results in `reports/phase6_report.md`, `phase7_report.md` and `phase8_report.md`
stand as reported. Produced by `src/posthoc_disclosures.py`; outputs in `outputs/posthoc/`.

## 1. Degenerate bootstrap replicates

**What happened.** In a few of the 1,000 bootstrap replicates (the same seeds are shared by Phases 6, 7 and 8), the
propensity refit pushes one control user's e(x) close to 1. That control then gets a very large ATT weight e/(1-e).
The common-support rule cannot remove it: a control above every exposed user trims nobody. This is a property of
unbounded ATT weights, not a code error. In the same replicates, the bounded overlap-weight (ATO) estimator behaves
normally (internal review).

**Most extreme replicates** (largest single-control weight share):

| Replicate | Top control (user_id) | Its e(x) | Its share of control weight | Control ESS | AIPW ATT |
|---|---|---|---|---|---|
| 21 | 102109 | 0.99949 | 41.5% | 6 | +10.282 |
| 946 | 102109 | 0.99837 | 18.0% | 30 | +6.401 |
| 228 | 102109 | 0.99781 | 14.0% | 49 | +6.032 |
| 336 | 102109 | 0.99211 | 4.3% | 369 | +4.454 |
| 438 | 102109 | 0.99214 | 4.3% | 349 | +4.357 |

- Replicates with any single control above 1% of control weight: 217; above 10%: 3.
- AIPW replicates beyond 4 robust SD of the median: 4 (replicates 21, 228, 229, 946).
- AIPW bootstrap SD 0.318 vs robust SD (1.4826 x MAD) 0.217.

**Effect on the primary interval: negligible.** The pre-registered percentile interval is
+3.461 to +4.358; excluding the outlying replicates it is
+3.460 to +4.342. Percentile intervals
are insensitive to a handful of extreme draws. SD-based quantities are not.

**Effect on SD-based tests.**
- Phase 6 matching agreement z-test: z = -0.111 as pre-registered, -0.132 with the robust SD. The conclusion (agree) is unchanged.
- Phase 8 confirmatory tests use z = difference / bootstrap SD. The table shows the pre-registered result next to two post-hoc robust alternatives (SE / Holm-adjusted p):

| Test | Difference | Outlying replicates | Pre-registered (SD) | Robust SD (MAD) | Excluding outlying | Percentile 95% CI (pre-registered) |
|---|---|---|---|---|---|---|
| Engagement tier: high minus low | +1.739 | 5 | 0.617 / 0.0145 | 0.479 / 0.0008 | 0.490 / 0.0012 | +0.717 to +2.694 |
| Spike: high minus low | +1.165 | 4 | 0.520 / 0.0501 | 0.410 / 0.0090 | 0.411 / 0.0092 | +0.315 to +1.929 |
| Exposure week: early minus late | +0.393 | 3 | 0.584 / 0.5010 | 0.483 / 0.4162 | 0.475 / 0.4083 | -0.454 to +1.377 |

**Reading.**
- The engagement-tier result (high minus low) is significant under every version.
- The exposure-week result is null under every version.
- The spike result is **borderline**. It is not significant under the pre-registered test (Holm p just above 0.05), but it is significant under both robust alternatives, and its pre-registered percentile interval already excludes zero. It is reported as neither a finding nor a null: it is sensitive to a few unstable bootstrap replicates.

## 2. The pre7 sensitivity benchmark is uninformative

In the Cinelli-Hazlett regression, pre7 sits alongside baseline, level and consistency features that almost fully
determine it.
- pre7's partial R2: 0.0001 with exposure and 0.0052 with the outcome.
- For comparison, the engagement score's: 0.0087 and 0.1013.

So the "1x to 3x pre7" bounds barely move the estimate because of collinearity, not because the estimate is robust
to a strong confounder. The informative sensitivity numbers are:
- the robustness value RV = 28.9%;
- the engagement-score benchmark bounds (`reports/phase7_report.md`).

## 3. Hunch log verdict rules

The verdict rules in `reports/hunch_log.md` were set at Phase 8, after the Phase 7 and 8 results; they are not part
of the pre-registered plan Section 15. Following internal review:
- H2 reads "supported (DiD); immaterial for the AIPW estimate given level features".
- H5 reads "restated: immaterial to the conclusion; timing within day 0 not observable".
- H9 is stated on the pre-specified absolute scale, with the reversed relative pattern noted.
