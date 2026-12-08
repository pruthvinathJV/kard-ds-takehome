"""Project configuration: paths, analysis windows, gate thresholds, seed, and the outcome lock.

All values are copied from 00_pre_analysis_plan_2026-12-04.md (signed off 2026-12-08).
Do not change any value without a matching entry in the plan's Change Log.
Relative day 0 is each user's exposure_date (the index date for unexposed users).
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
RAW_USERS = ROOT / "ads_ci_users.csv"
RAW_EXPOSURE = ROOT / "ads_ci_ad_exposure.csv"
RAW_ACTIVITY = ROOT / "ads_ci_activity.csv"  # read only inside src/data.py
DERIVED = ROOT / "data" / "derived"
ACTIVITY_PRE = DERIVED / "activity_pre.csv"  # days -28 to -1 only
OUTPUTS = ROOT / "outputs"
REPORTS = ROOT / "reports"

# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------
SEED = 20261208

# ---------------------------------------------------------------------------
# Outcome lock (plan Section 2, Principle 2)
# Stays False through Phase 5. Switched to True only after the Phase 5 gate is
# approved, with a dated Change Log entry in the plan.
# ---------------------------------------------------------------------------
OUTCOME_UNLOCKED = True  # unlocked 2026-12-08 15:23 PST after Phase 5 gate and pre-unlock review approval (plan Change Log)

# ---------------------------------------------------------------------------
# Campaign calendar (plan Section 6)
# ---------------------------------------------------------------------------
CAMPAIGN_START = "2026-02-01"
CAMPAIGN_END = "2026-02-14"

# ---------------------------------------------------------------------------
# Windows (inclusive relative-day ranges)
# ---------------------------------------------------------------------------
SPIKE_SEARCH = (-14, -1)        # spike start day search range (plan Change Log, 2026-12-08)
WINDOW_MIN, WINDOW_MAX = -28, 14
N_DAYS_PER_USER = 43
PRE = (-28, -1)
BASELINE = (-28, -6)            # 23 days
SPIKE = (-5, -1)                # 5 days
PRE7 = (-7, -1)
DAILY_LAGS = tuple(range(-7, 0))  # days -7 .. -1 as separate features
TREND = (-28, -6)
OUTCOME = (0, 6)                # primary outcome Y
OUTCOME_SENS = (1, 7)           # sensitivity outcome Y_sens
PERSISTENCE = (7, 14)           # descriptive only
PLACEBO_FEATURES = (-28, -15)
PLACEBO_OUTCOME = (-14, -8)
PLACEBO_DID_PRE = (-21, -15)
DID_PRE_SPIKE = (-7, -1)

# ---------------------------------------------------------------------------
# Phase 1 thresholds
# ---------------------------------------------------------------------------
MIN_CATEGORY_LEVEL_N = 50
SIGNUP_UNRELIABLE_RATIO = 0.50  # pre-signup mean / post-signup mean >= this -> unreliable

# ---------------------------------------------------------------------------
# Phase 2 thresholds
# ---------------------------------------------------------------------------
INDEX_DAY_SMD_MAX = 0.10
INDEX_DAILY_SHARE_DIFF_MAX = 0.03   # 3 percentage points
TARGETING_SMD_FLAG = 0.10

# ---------------------------------------------------------------------------
# Phase 3 settings
# ---------------------------------------------------------------------------
SPLINE_DF = 4                   # natural cubic splines for continuous features
DAYS_SINCE_ACTIVE_CAP = 28
SPIKE_RATIO_OFFSET = 1.0        # spike_ratio = (spike5/5 + 1) / (baseline_mean + 1)

# ---------------------------------------------------------------------------
# Phase 4 thresholds
# ---------------------------------------------------------------------------
SMD_MAX = 0.10
VR_MIN, VR_MAX = 0.5, 2.0
ESS_MIN_SHARE = 0.25
MAX_WEIGHT_SHARE = 0.01
TRIM_RELABEL_SHARE = 0.10
AUC_WARNING = 0.90
HELD_OUT_FEATURE = "max_daily_sessions"
SQUARED_TERMS = ("baseline", "spike5", "pre28", "prior_engagement_score")

# ---------------------------------------------------------------------------
# Phase 5 thresholds
# ---------------------------------------------------------------------------
PLACEBO_MAX_ABS_SD = 0.10       # |placebo estimate| <= 0.1 SD of placebo outcome (exposed)

# ---------------------------------------------------------------------------
# Phase 6 settings
# ---------------------------------------------------------------------------
N_BOOT = 1000
CI_LEVEL = 0.95
CROSSFIT_FOLDS = 5
MATCH_CALIPER_SD_LOGIT = 0.2

# ---------------------------------------------------------------------------
# Phase 7 settings
# ---------------------------------------------------------------------------
WINSOR_PCT = 0.99
N_PERMUTATIONS = 200
TRIM_ALTERNATIVES = ((0.05, 0.95), (0.10, 0.90))

# ---------------------------------------------------------------------------
# Phase 8 settings
# ---------------------------------------------------------------------------
MIN_SEGMENT_EFFECTIVE_CONTROLS = 100
