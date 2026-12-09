# D1 Checksum Proof (Phase 6 wording fix)

MD5 of every CSV and JSON under outputs/ and data/derived/ (runtime_log.json and activity_pre.csv excluded), recorded
before the D1 to D3 edits and after regenerating Phases 1 to 6 from fresh processes. Only report text and figures
changed. Identical: 71 of 71.

| file | MD5 before | MD5 after | identical |
|---|---|---|---|
| data/derived/design_phase4.csv | 05b33329844e4fa3a37c103a0c92f20d | 05b33329844e4fa3a37c103a0c92f20d | yes |
| data/derived/features.csv | a590f825313bb80908633134fa94a8e1 | a590f825313bb80908633134fa94a8e1 | yes |
| outputs/phase1/category_levels.csv | a9ef1ad12ca7ea89dea3a19b03da34ce | a9ef1ad12ca7ea89dea3a19b03da34ce | yes |
| outputs/phase1/checks.csv | f2bd8eb8e084d7d8b4cdc1f48f2681c8 | f2bd8eb8e084d7d8b4cdc1f48f2681c8 | yes |
| outputs/phase1/dormant_by_group.csv | de2ae7337c4760b679be0d89c01deb81 | de2ae7337c4760b679be0d89c01deb81 | yes |
| outputs/phase1/exposure_dates_by_group.csv | 15c060d1343a0fcc3e2eb77f68944657 | 15c060d1343a0fcc3e2eb77f68944657 | yes |
| outputs/phase1/full_file_structure.json | c56a416a84547e5dd41fa1eced9a2035 | c56a416a84547e5dd41fa1eced9a2035 | yes |
| outputs/phase1/presignup_by_group.csv | d244c60099995de011e3dc1a1ceb14da | d244c60099995de011e3dc1a1ceb14da | yes |
| outputs/phase1/presignup_per_user.csv | 33e50ad48b4531d8384e515ee9e1f780 | 33e50ad48b4531d8384e515ee9e1f780 | yes |
| outputs/phase1/presignup_summary.json | a1efba9fbe754bd7d0cebddb0a5862ba | a1efba9fbe754bd7d0cebddb0a5862ba | yes |
| outputs/phase1/session_distribution.csv | 2d661c828d8ce2afba114eaeb1abbf52 | 2d661c828d8ce2afba114eaeb1abbf52 | yes |
| outputs/phase2/calendar_trend_unexposed.csv | f35dc72411f18c1a2d79b24d8eb05983 | f35dc72411f18c1a2d79b24d8eb05983 | yes |
| outputs/phase2/daily_curves.csv | f5107979c164fe126d9db541c43daf04 | f5107979c164fe126d9db541c43daf04 | yes |
| outputs/phase2/gate_a.csv | 463e2d3384ba4112dd5c7d38f84fb900 | 463e2d3384ba4112dd5c7d38f84fb900 | yes |
| outputs/phase2/hunch_verdicts.csv | 7099286e05db53234f008d58e9d291a0 | 7099286e05db53234f008d58e9d291a0 | yes |
| outputs/phase2/index_date_shares.csv | 1fed2c7fe9f45078047e57072b14d7a3 | 1fed2c7fe9f45078047e57072b14d7a3 | yes |
| outputs/phase2/smd_unadjusted.csv | ac9fb0bc3f511b62ae1959f6a5ac2a22 | ac9fb0bc3f511b62ae1959f6a5ac2a22 | yes |
| outputs/phase2/spike_start.csv | c982202ccc89dc72511fad88fc044a26 | c982202ccc89dc72511fad88fc044a26 | yes |
| outputs/phase2/spike_steps.csv | e2b0ca8d1b8caa664275d0ac2c85f83d | e2b0ca8d1b8caa664275d0ac2c85f83d | yes |
| outputs/phase3/feature_dictionary.csv | 4904758a24d87b6f1708c889ba3fa6ab | 4904758a24d87b6f1708c889ba3fa6ab | yes |
| outputs/phase3/gate.csv | 4fef17bbfdb26c5eb2d8d3ff283ea818 | 4fef17bbfdb26c5eb2d8d3ff283ea818 | yes |
| outputs/phase3/linear_dependencies.csv | fc80732282d13f92635cb286beb43e44 | fc80732282d13f92635cb286beb43e44 | yes |
| outputs/phase3/score_timing.csv | 3155cd8259ef1600d3c9b0bb716bfa7f | 3155cd8259ef1600d3c9b0bb716bfa7f | yes |
| outputs/phase4/attempt_history.csv | aa09ec9aeab47b1fc73d01a118cd9814 | aa09ec9aeab47b1fc73d01a118cd9814 | yes |
| outputs/phase4/balance_atc.csv | da3f6bdc6515304127bc61745d928385 | da3f6bdc6515304127bc61745d928385 | yes |
| outputs/phase4/balance_att.csv | 64d759424ac1c059e56a9721a41a4ba1 | 64d759424ac1c059e56a9721a41a4ba1 | yes |
| outputs/phase4/balance_unadjusted.csv | 691749350b107c7b00df60d012e29c8c | 691749350b107c7b00df60d012e29c8c | yes |
| outputs/phase4/ceiling_shares.csv | 174e897bd396b5734183681afef9e514 | 174e897bd396b5734183681afef9e514 | yes |
| outputs/phase4/coefficient_directions.csv | 8f7c6626d7c9d4ff1db1ee0d651dd80d | 8f7c6626d7c9d4ff1db1ee0d651dd80d | yes |
| outputs/phase4/coefficients.csv | c27a502117b5367ced90d741c919722f | c27a502117b5367ced90d741c919722f | yes |
| outputs/phase4/family_directions.csv | 6475ce05279b1c9b37b8645151c0d70d | 6475ce05279b1c9b37b8645151c0d70d | yes |
| outputs/phase4/held_out_checks.csv | 9cb04eab9cfff187f49e92f983dcdad2 | 9cb04eab9cfff187f49e92f983dcdad2 | yes |
| outputs/phase4/model_spec.json | 458e2962829e4318cdaa3e58fd125e54 | 458e2962829e4318cdaa3e58fd125e54 | yes |
| outputs/phase4/weight_diagnostics.csv | 0a75236c7f85433e2b889bb06ef9e9c9 | 0a75236c7f85433e2b889bb06ef9e9c9 | yes |
| outputs/phase4/weighted_curves.csv | 2035cff93742afb3fa98f1f4d94f896e | 2035cff93742afb3fa98f1f4d94f896e | yes |
| outputs/phase5/bootstrap_with_score.csv | 3f513b4a37e0af2f4c19b3c7df24a170 | 3f513b4a37e0af2f4c19b3c7df24a170 | yes |
| outputs/phase5/bootstrap_without_score.csv | 5591b414c03d93fbf9540596d85dab16 | 5591b414c03d93fbf9540596d85dab16 | yes |
| outputs/phase5/did_population_comparison.csv | 7cc64ac27b85fcda492e3e4f7bcdb665 | 7cc64ac27b85fcda492e3e4f7bcdb665 | yes |
| outputs/phase5/known_effect_check.csv | 2f4c27f5db92082c4199a7ffe6a87252 | 2f4c27f5db92082c4199a7ffe6a87252 | yes |
| outputs/phase5/matching_details.csv | 6f57b05e53eb19bf0a6e92b305794495 | 6f57b05e53eb19bf0a6e92b305794495 | yes |
| outputs/phase5/phase5_summary.json | a3d4908a17b1cae24f251b360d7d77ce | a3d4908a17b1cae24f251b360d7d77ce | yes |
| outputs/phase5/placebo_design_balance.csv | 1cd710ec497b55f12662fc1862a90bce | 1cd710ec497b55f12662fc1862a90bce | yes |
| outputs/phase5/placebo_firewall.csv | 63ed8686b9dfa7881c3790a513e51b8e | 63ed8686b9dfa7881c3790a513e51b8e | yes |
| outputs/phase5/placebo_results.csv | 36fd6b34219948a42f233ba8807a8c46 | 36fd6b34219948a42f233ba8807a8c46 | yes |
| outputs/phase5/placebo_windows.csv | 92bd50a7f6c71f59ce8b83e089e6fed3 | 92bd50a7f6c71f59ce8b83e089e6fed3 | yes |
| outputs/phase6/agreement.csv | 412c45272a532bc7f23c5ef042c7367d | 412c45272a532bc7f23c5ef042c7367d | yes |
| outputs/phase6/bootstrap.csv | 5433722dce4cfcb50c76a9c18492169b | 5433722dce4cfcb50c76a9c18492169b | yes |
| outputs/phase6/lifts.json | 0a8deb96952e55acaa1ff61a0b7087a4 | 0a8deb96952e55acaa1ff61a0b7087a4 | yes |
| outputs/phase6/matching.json | d0f6f745cbf09fd2188adfeb8a5c4745 | d0f6f745cbf09fd2188adfeb8a5c4745 | yes |
| outputs/phase6/reconciliation.csv | bb011fe2742ae07167b958d563243519 | bb011fe2742ae07167b958d563243519 | yes |
| outputs/phase6_dryrun/agreement.csv | 2de90e2a3911e685ac5063916d43cb17 | 2de90e2a3911e685ac5063916d43cb17 | yes |
| outputs/phase6_dryrun/bootstrap.csv | 3f513b4a37e0af2f4c19b3c7df24a170 | 3f513b4a37e0af2f4c19b3c7df24a170 | yes |
| outputs/phase6_dryrun/lifts.json | 689217a2c3790fcf73daf75a8aa7e3a3 | 689217a2c3790fcf73daf75a8aa7e3a3 | yes |
| outputs/phase6_dryrun/matching.json | 2c73447d83ea8ada348e14c7c7431094 | 2c73447d83ea8ada348e14c7c7431094 | yes |
| outputs/phase6_dryrun/phase5_reproduction.csv | 3d1b14f32cd2f22455ee4c9fa25c1ad4 | 3d1b14f32cd2f22455ee4c9fa25c1ad4 | yes |
| outputs/phase6_dryrun/reconciliation.csv | 0e19c4f69608defd856fa1fb48fbee74 | 0e19c4f69608defd856fa1fb48fbee74 | yes |
| outputs/phase6_dryrun_forced_diagnostics/agreement.csv | 2de90e2a3911e685ac5063916d43cb17 | 2de90e2a3911e685ac5063916d43cb17 | yes |
| outputs/phase6_dryrun_forced_diagnostics/bootstrap.csv | 3f513b4a37e0af2f4c19b3c7df24a170 | 3f513b4a37e0af2f4c19b3c7df24a170 | yes |
| outputs/phase6_dryrun_forced_diagnostics/diagnostic_bins.csv | d90c6084ad3df5b8ccfddd9b4b61393f | d90c6084ad3df5b8ccfddd9b4b61393f | yes |
| outputs/phase6_dryrun_forced_diagnostics/diagnostic_capped.csv | 7efb78d71ae9d496a1af98a26effbd53 | 7efb78d71ae9d496a1af98a26effbd53 | yes |
| outputs/phase6_dryrun_forced_diagnostics/diagnostic_squared.csv | 797e46562097ae580870622f110d14ab | 797e46562097ae580870622f110d14ab | yes |
| outputs/phase6_dryrun_forced_diagnostics/lifts.json | 689217a2c3790fcf73daf75a8aa7e3a3 | 689217a2c3790fcf73daf75a8aa7e3a3 | yes |
| outputs/phase6_dryrun_forced_diagnostics/matching.json | 2c73447d83ea8ada348e14c7c7431094 | 2c73447d83ea8ada348e14c7c7431094 | yes |
| outputs/phase6_dryrun_forced_diagnostics/phase5_reproduction.csv | 3d1b14f32cd2f22455ee4c9fa25c1ad4 | 3d1b14f32cd2f22455ee4c9fa25c1ad4 | yes |
| outputs/phase6_dryrun_forced_diagnostics/reconciliation.csv | 0e19c4f69608defd856fa1fb48fbee74 | 0e19c4f69608defd856fa1fb48fbee74 | yes |
| outputs/phase6_dryrun_known_effect/agreement.csv | 20d4b3cde47558cd56b6fa414d2666c2 | 20d4b3cde47558cd56b6fa414d2666c2 | yes |
| outputs/phase6_dryrun_known_effect/bootstrap.csv | 39c3379c039c2eff3cb5d3213920c818 | 39c3379c039c2eff3cb5d3213920c818 | yes |
| outputs/phase6_dryrun_known_effect/known_effect_recovery.csv | 2118ac4ca1042d9de17a812654003d8e | 2118ac4ca1042d9de17a812654003d8e | yes |
| outputs/phase6_dryrun_known_effect/lifts.json | 6cab279ecdb8758f78911541e47e8ab4 | 6cab279ecdb8758f78911541e47e8ab4 | yes |
| outputs/phase6_dryrun_known_effect/matching.json | 98119c9a4f983ae96a1fcee0bae76601 | 98119c9a4f983ae96a1fcee0bae76601 | yes |
| outputs/phase6_dryrun_known_effect/reconciliation.csv | 7902d0c11f34a8a86d5076176d7f933d | 7902d0c11f34a8a86d5076176d7f933d | yes |
