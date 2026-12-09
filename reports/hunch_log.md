# Hunch Log: Final Verdicts

Plan reference: Section 13. Verdicts: supported, rejected, restated (not testable as stated; the testable version is
given), or inconclusive. Every number is read from the saved phase outputs by `src/run_phase8.py`. Primary result for
context: AIPW ATT +3.913 sessions (95% CI +3.461 to +4.358).

| hunch | statement | final verdict | key number | source |
|---|---|---|---|---|
| H1 | Unexposed index dates mimic the exposed calendar | supported | index-day SMD 0.045; max daily share gap 1.45 pp (2026-02-02) | outputs/phase2/gate_a.csv |
| H2 | Spike-driven regression to the mean biases the naive estimate and DiD | restated | DiD: spike-anchored +2.738 below and baseline-anchored +4.587 above AIPW +3.913, consistent with the spike's fade; adjusted estimate: dropping the spike features moves the ATT by +0.052 (below the materiality scale 1.094), so given level and consistency the spike is not a material confounder; naive difference +10.315 | outputs/phase7/robustness_variants.csv; outputs/phase6/reconciliation.csv |
| H3 | prior_engagement_score timing is unknown | restated | score-activity r 0.857 to 0.825 (no rise toward day -1); timing after day 0 is untestable; without-score ATT +4.103 (+0.191), an alternative estimate, not a bound | outputs/phase3/score_timing.csv; outputs/phase7/robustness_variants.csv |
| H4 | Heavy tails let a few heavy users drive the mean | rejected | winsorized change -0.051, Poisson change +0.041 (both below the 0.1 SD materiality scale 1.094); top 1% hold 2.4% of pre-period sessions | outputs/phase7/robustness_variants.csv |
| H5 | Day-0 sessions partly precede the impression | rejected | Y_sens (days +1 to +7) +3.567 (+3.173 to +3.986); daily ATT day 0 +0.718 vs day 1 +0.693 | outputs/phase7/robustness_variants.csv; outputs/phase7/persistence_daily.csv |
| H6 | Dormant users are mostly unexposed | restated | 0 dormant users; pooled bottom decile of pre28 is 76.3% unexposed; ATC gate PASS with 12 unexposed trimmed | outputs/phase1/dormant_by_group.csv; outputs/phase4/weight_diagnostics.csv |
| H7 | A global February trend confounds the comparison | restated | calendar drift not separately identified (APC); index dates balanced (Gate A); leaving index_week out of the outcome model changes the ATT by -0.004 | outputs/phase2/calendar_trend_unexposed.csv; outputs/phase7/robustness_variants.csv |
| H8 | Pre-history is truncated, or signup_date is unreliable | supported | pre/post-signup session ratio 0.925 (signup_date unreliable; truncation not supported); excluding the 732 affected users changes the ATT by +0.063 | outputs/phase1/presignup_summary.json; outputs/phase7/robustness_variants.csv |
| H9 | Targeting picked users with the smallest lift | rejected | engagement high minus low +1.739 sessions (Holm p 0.0145) | outputs/phase8/difference_tests.csv |
| H10 | Unexposed index dates are tied to their own spike | supported | spike start day -5 (exposed) and -5 (unexposed) | outputs/phase2/spike_start.csv |
| H11 | The spike window is days -5 to -1 | supported | start day -5 in both groups; every day -5 to -1 above every baseline day | outputs/phase2/spike_start.csv |
| H12 | exposure_date is the first impression | inconclusive | unexposed users show the same spike start (day -5), so the ads did not cause the spike; the exposed spike is larger (+24% vs +16%), which targeting on the spike or earlier impressions could both explain; without spike features the ATT is +3.964 | outputs/phase2/spike_start.csv; outputs/phase7/robustness_variants.csv |
| H13 | Fewer controls than exposed users cause extreme weights | rejected | control Kish ESS 1082.7 (49.8%); max control weight share 0.60% | outputs/phase4/weight_diagnostics.csv |
| H14 | The effect varies by exposure week (dose) | inconclusive | week 1 minus week 2 +0.393 sessions (95% CI -0.454 to +1.377; Holm p 0.5010) | outputs/phase8/difference_tests.csv |

Mechanical rules used: H2 supported if the DiD estimates sit on either side of AIPW (spike-anchored below,
baseline-anchored above, the fade pattern) and dropping the spike features moves the ATT by more than the 0.1 SD
materiality scale; restated if only the DiD pattern holds; H4 rejected if the winsorized and Poisson estimates each move by less than the 0.1 SD materiality scale;
H5 rejected if the Y_sens CI excludes zero; H9 and H14 follow the Phase 8 Holm-corrected tests (significant: supported
or rejected by sign as pre-specified for H9; not significant: inconclusive).
