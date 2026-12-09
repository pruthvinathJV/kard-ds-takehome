# Effect of Ad Exposure on 7-Day App Sessions

Repository: https://github.com/pruthvinathJV/kard-ds-takehome

A two-week paid campaign (Feb 1 to 14, 2026) showed ads to a non-randomly selected group of existing users. Targeting
favored users with higher prior engagement and recent activity spikes, so a simple exposed vs unexposed comparison is
biased. Following a pre-registered plan, we estimate the average effect on the treated (ATT) by comparing exposed users
with unexposed users weighted to match them on 28 days of pre-exposure behavior (doubly robust AIPW). **Ad exposure
added +3.913 app sessions per exposed user over days 0 to +6 (95% CI +3.461 to +4.358)**, an 18.0% lift on a
counterfactual of 21.7 sessions and about 11,000 incremental sessions across 2,817 included exposed users. The simple
comparison (+10.3 sessions) overstated the effect about 2.6 times. The result passed a pre-period placebo and every gated robustness variant. In an OLS check model, a hidden
confounder as strong as the engagement score would not remove it. In absolute sessions, the top engagement tercile
gained more than the bottom tercile (+1.7 sessions, Holm p 0.015); in percentage terms the order reverses.

## Start here

| Document | What it is |
|---|---|
| `memo/memo_marketing.pdf` | 1 to 2 page memo for marketing: answer, confidence, recommendation |
| `memo/technical_report.pdf` | Full technical report |
| `notebooks/analysis.ipynb` | Executed notebook, organized by phase, with key tables and figures (renders on GitHub) |
| `00_pre_analysis_plan_2026-12-04.md` | The signed pre-analysis plan, gates, and dated Change Log |
| `reports/hunch_log.md` | Final verdicts for hunches H1 to H14, each with its key number and source file |
| `reports/posthoc_disclosures.md` | Items added after the results (labeled post hoc): bootstrap stability and its effect on the Phase 8 tests |

Gate reports for every phase are in `reports/` (`phase1_gate.md` to `phase5_gate.md`, `phase6_report.md`,
`phase7_report.md`, `phase8_report.md`).

## Project structure

```
00_pre_analysis_plan_2026-12-04.md   signed plan (Sections 1 to 15) and Change Log
ads_ci_users.csv, ads_ci_ad_exposure.csv, ads_ci_activity.csv, ads_ci_readme.md   input data and scenario
requirements.txt                      pinned Python dependencies
src/
  config.py                           paths, windows, thresholds, seed, outcome lock flag
  data.py                             data access; the only module that reads the raw activity file
  guards.py                           explicit checks (ValueError) for the leakage firewall
  features.py                         feature registry and builder (days -28 to -1; placebo shift)
  diagnostics.py                      SMD, variance ratio, balance tables, weight diagnostics
  propensity.py                       spline logistic propensity model, trimming, weights, refit_design()
  estimators.py                       IPW, regression adjustment, AIPW (ATT, ATC), matching, DiD, bootstrap
  robustness.py                       Phase 7 and 8 estimation helpers
  plots.py, plots_memo.py             analysis figures and memo charts
  run_phase1.py ... run_phase8.py     one script per phase; each writes outputs/phaseN/ and reports/
  posthoc_disclosures.py              post-hoc disclosure tables (not pre-registered)
  test_*.py                           tests (plain python)
data/derived/                         built by the pipeline (not stored): activity_pre.csv, features.csv, design_phase4.csv
outputs/phase1 ... phase8/            built by the pipeline (not stored): tables (CSV, JSON) and figures (PNG) per phase
outputs/phase6_dryrun*/               built by the optional dry runs (not stored): Phase 6 on the placebo outcome
outputs/memo/                         memo charts
outputs/posthoc/                      post-hoc disclosure tables
reports/                              gate reports, hunch log, checksum proof
notebooks/analysis.ipynb              executed notebook
memo/                                 marketing memo and technical report
```

## How to reproduce

Python 3.14.7. Clone the repository, then run everything from the project root:

```
git clone https://github.com/pruthvinathJV/kard-ds-takehome.git
cd kard-ds-takehome
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python -m src.run_phase1
.venv/bin/python -m src.run_phase2
.venv/bin/python -m src.run_phase3
.venv/bin/python -m src.run_phase4
.venv/bin/python -m src.run_phase5
.venv/bin/python -m src.run_phase6 --mode real
.venv/bin/python -m src.run_phase7
.venv/bin/python -m src.run_phase8
.venv/bin/python -m src.plots_memo
.venv/bin/python -m src.posthoc_disclosures
```

`data/derived/activity_pre.csv` (days -28 to -1) is built from the raw activity file on first use. PySensemakr 0.0.8's
benchmark helper fails under pandas 3, so Phase 7 uses the package's `partial_r2` in manual mode, validated against the
published Darfur example.

Optional Phase 6 dry runs on the placebo outcome: `--mode dryrun`, `--mode dryrun --force-diagnostics`, and
`--mode dryrun --known-effect 2.0`. Approximate runtimes on 10 cores: Phases 1 to 4 under 10 s, Phase 5 about 40 s,
Phase 6 about 25 s per mode, Phase 7 about 3.5 minutes, Phase 8 about 30 s. Every random step uses `config.SEED`
(1,000 bootstrap replicates), and two fresh end-to-end runs produce byte-identical outputs (wall-clock runtime logs
excepted).

Tests:

```
.venv/bin/python src/test_diagnostics.py
.venv/bin/python src/test_features.py        # also passes under python -O
.venv/bin/python src/test_estimators.py
.venv/bin/python src/test_phase6.py
.venv/bin/python src/test_phase7_8.py
```

Notebook (kernel registered inside the virtual environment):

```
.venv/bin/python -m ipykernel install --prefix .venv --name kard-takehome --display-name "Python (kard-takehome)"
.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=kard-takehome notebooks/analysis.ipynb
.venv/bin/jupyter nbconvert --to html notebooks/analysis.ipynb
```

The repository stores code, data, reports and the executed notebook, but not `outputs/` (except the two memo charts)
or `data/derived/`: the phase scripts regenerate both. On a fresh clone, run the phase scripts above before executing
the notebook, or set `FULL_RERUN = True`. `FULL_RERUN = False` (default) loads saved outputs and recomputes key estimates in memory without writing files;
`FULL_RERUN = True` (or the environment variable `FULL_RERUN=1`) reruns every phase script and overwrites `outputs/`
and `reports/`.

## Outcome lock

Design before outcome was enforced in code: `data.load_activity_full()` raised an error while `config.OUTCOME_UNLOCKED`
was False, and Phases 1 to 5 read only days -28 to -1. The flag in `src/config.py` is now **True**: it was switched
after the Phase 5 gate, the Phase 6 dry run, and the pre-unlock review were approved (dated entry in the plan's Change
Log). The git log shows the plan and all specifications committed before the outcome was unlocked: run
`git log --format='%h %ad %s' --date=iso`, or see the unlock commit [33e0404](https://github.com/pruthvinathJV/kard-ds-takehome/commit/33e0404) and the single Phase 6 run [261168a](https://github.com/pruthvinathJV/kard-ds-takehome/commit/261168a).

## Hunch log

`reports/hunch_log.md` closes every hunch from plan Section 13 with a verdict (supported, rejected, restated, or
inconclusive), its key number, and the file that supports it.
