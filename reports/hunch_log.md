# Hunch Log: Final Verdicts

Plan reference: Section 13. Verdicts: supported, rejected, restated (not testable as stated; the testable version is
given), or inconclusive. Every number is read from the saved phase outputs by `src/run_phase8.py`. Primary result for
context: AIPW ATT +3.913 sessions (95% CI +3.461 to +4.358).

| hunch | statement | final verdict | key number | source |
|---|---|---|---|---|
| H1 | Unexposed index dates mimic the exposed calendar | supported | index-day SMD 0.045; max daily share gap 1.45 pp (2026-02-02) | outputs/phase2/gate_a.csv |
| H2 | Spike-driven regression to the mean biases the naive estimate and DiD | supported (DiD); immaterial for the AIPW estimate given level features | DiD: spike-anchored +2.738 below and baseline-anchored +4.587 above AIPW +3.913, consistent with the spike's fade; adjusted estimate: dropping the spike features moves the ATT by +0.052 (below the materiality scale 1.094), so given level and consistency the spike is not a material confounder; naive difference +10.315 | outputs/phase7/robustness_variants.csv; outputs/phase6/reconciliation.csv |
| H3 | prior_engagement_score timing is unknown | restated | score-activity r 0.857 to 0.825 (no rise toward day -1); timing after day 0 is untestable; without-score ATT +4.103 (+0.191), an alternative estimate, not a bound | outputs/phase3/score_timing.csv; outputs/phase7/robustness_variants.csv |
| H4 | Heavy tails let a few heavy users drive the mean | rejected | winsorized change -0.051, Poisson change +0.041 (both below the 0.1 SD materiality scale 1.094); top 1% hold 2.4% of pre-period sessions | outputs/phase7/robustness_variants.csv |
| H5 | Day-0 sessions partly precede the impression | restated: immaterial to the conclusion; timing within day 0 not observable | Y_sens (days +1 to +7) +3.567 (+3.173 to +3.986); daily ATT day 0 +0.718 vs day 1 +0.693 (a smooth decay, reassuring but not a test of within-day timing) | outputs/phase7/robustness_variants.csv; outputs/phase7/persistence_daily.csv |
| H6 | Dormant users are mostly unexposed | restated | 0 dormant users; pooled bottom decile of pre28 is 76.3% unexposed; ATC gate PASS with 12 unexposed trimmed | outputs/phase1/dormant_by_group.csv; outputs/phase4/weight_diagnostics.csv |
| H7 | A global February trend confounds the comparison | restated | calendar drift not separately identified (APC); index dates balanced (Gate A); leaving index_week out of the outcome model changes the ATT by -0.004 | outputs/phase2/calendar_trend_unexposed.csv; outputs/phase7/robustness_variants.csv |
| H8 | Pre-history is truncated, or signup_date is unreliable | supported | pre/post-signup session ratio 0.925 (signup_date unreliable; truncation not supported); excluding the 732 affected users changes the ATT by +0.063 | outputs/phase1/presignup_summary.json; outputs/phase7/robustness_variants.csv |
| H9 | Targeting picked users with the smallest lift | rejected on the pre-specified absolute scale | engagement high minus low +1.739 sessions (Holm p 0.0145); on the descriptive relative scale the order reverses (low 23.2%, high 13.8%), and the tiers are not monotone (middle +4.441 vs high +4.196; middle tier descriptive) | outputs/phase8/difference_tests.csv |
| H10 | Unexposed index dates are tied to their own spike | supported | spike start day -5 (exposed) and -5 (unexposed) | outputs/phase2/spike_start.csv |
| H11 | The spike window is days -5 to -1 | supported | start day -5 in both groups; every day -5 to -1 above every baseline day | outputs/phase2/spike_start.csv |
| H12 | exposure_date is the first impression | inconclusive | unexposed users show the same spike start (day -5), so the ads did not cause the spike; the exposed spike is larger (+24% vs +16%), which targeting on the spike or earlier impressions could both explain; without spike features the ATT is +3.964 | outputs/phase2/spike_start.csv; outputs/phase7/robustness_variants.csv |
| H13 | Fewer controls than exposed users cause extreme weights | rejected | control Kish ESS 1082.7 (49.8%); max control weight share 0.60% | outputs/phase4/weight_diagnostics.csv |
| H14 | The effect varies by exposure week (dose) | inconclusive | week 1 minus week 2 +0.393 sessions (95% CI -0.454 to +1.377; Holm p 0.5010) | outputs/phase8/difference_tests.csv |

Verdict rules. These rules were set at Phase 8, after the Phase 7 and 8 results; they are not part of the
pre-registered plan Section 15. H2 is supported if the DiD estimates sit on either side of AIPW (spike-anchored below,
baseline-anchored above, the fade pattern); it is marked immaterial for the AIPW estimate if dropping the spike features
moves the ATT by less than the 0.1 SD materiality scale. H4 is rejected if the winsorized and Poisson estimates each
move by less than the 0.1 SD materiality scale. H5 is restated (immaterial to the conclusion) if the Y_sens CI excludes
zero, because within-day timing is not observable. H9 and H14 follow the Phase 8 Holm-corrected tests on the
pre-specified absolute scale (significant: supported or rejected by sign as pre-specified for H9; not significant:
inconclusive).
