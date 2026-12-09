# Ad Exposure and 7-Day App Sessions

Did a non-randomized ad campaign cause more app sessions? A pre-registered observational analysis (doubly robust AIPW).

## Results

| | |
|---|---|
| Effect per exposed user, days 0 to +6 | **+3.9 sessions** (95% CI 3.5 to 4.4), an 18% lift |
| Total incremental sessions | about 11,000 |
| Naive comparison | +10.3 (overstated about 2.6x) |
| Placebo before any ad (true effect 0) | -0.1 |
| Robustness | 7 of 7 pre-specified checks positive (+3.6 to +4.1) |
| Targeting | Top engagement third +4.2 vs bottom third +2.5 sessions (reversed in % terms) |

## Start here

- `memo/memo_marketing.pdf`: memo for marketing
- `memo/technical_report.pdf`: full analysis
- `notebooks/analysis.ipynb`: executed notebook
- `00_pre_analysis_plan_2026-12-04.md`: signed plan and dated Change Log

## Reproduce (Python 3.14, about 6 minutes)

```
git clone https://github.com/pruthvinathJV/kard-ds-takehome.git && cd kard-ds-takehome
python3.14 -m venv .venv && .venv/bin/pip install -r requirements.txt
for p in 1 2 3 4 5; do .venv/bin/python -m src.run_phase$p; done
.venv/bin/python -m src.run_phase6 --mode real
.venv/bin/python -m src.run_phase7 && .venv/bin/python -m src.run_phase8
.venv/bin/python -m src.plots_memo && .venv/bin/python -m src.posthoc_disclosures && .venv/bin/python -m src.plots_report
for t in src/test_*.py; do .venv/bin/python $t; done
```

Scripts write `outputs/` (not stored in the repo) and `reports/`. Run them before the notebook, or set `FULL_RERUN = True` in it.

## Pre-registration

The plan was signed and committed before any outcome analysis. The outcome data stayed locked in code until commit
[33e0404](https://github.com/pruthvinathJV/kard-ds-takehome/commit/33e0404), and Phase 6 ran once
([261168a](https://github.com/pruthvinathJV/kard-ds-takehome/commit/261168a)). Check with `git log`. Caveats: commit
dates were recorded locally and pushed once, after the history was filtered to drop generated files, so they are
self-reported. The Phase 7 and 8 specifications were fixed in text before the unlock; their code was written after.

## Layout

`src/` code and tests · `reports/` gate reports, hunch log, post-hoc disclosures · `memo/` memo and report · `notebooks/` · data CSVs at the root
