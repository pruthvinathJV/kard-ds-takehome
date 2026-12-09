"""Data access layer with the outcome lock.

This is the only module allowed to read the raw activity file. Everything else uses:
  - load_activity_pre()   days -28 to -1 (always allowed)
  - load_activity_full()  days -28 to +14 (raises while config.OUTCOME_UNLOCKED is False)
  - full_file_structure() structural checks on the raw file, no session totals after day -1
"""

from __future__ import annotations

import pandas as pd

from src import config


class OutcomeLockedError(PermissionError):
    """Raised when post-period data is requested before the Phase 5 gate is approved."""


def load_users() -> pd.DataFrame:
    return pd.read_csv(config.RAW_USERS, parse_dates=["signup_date"])


def load_exposure() -> pd.DataFrame:
    return pd.read_csv(config.RAW_EXPOSURE, parse_dates=["exposure_date"])


def _read_raw_activity_with_rel_day() -> pd.DataFrame:
    act = pd.read_csv(config.RAW_ACTIVITY, parse_dates=["date"])
    exp = load_exposure()[["user_id", "exposure_date"]]
    act = act.merge(exp, on="user_id", how="left", validate="many_to_one")
    act["rel_day"] = (act["date"] - act["exposure_date"]).dt.days
    return act.drop(columns="exposure_date")


def build_activity_pre() -> pd.DataFrame:
    """Write the derived pre-period file (days -28 to -1). Run once by the project owner."""
    act = _read_raw_activity_with_rel_day()
    pre = act[act["rel_day"].between(*config.PRE)].copy()
    if pre["rel_day"].max() > -1:
        raise ValueError("Pre-period file would contain day 0 or later")
    config.DERIVED.mkdir(parents=True, exist_ok=True)
    pre.to_csv(config.ACTIVITY_PRE, index=False)
    return pre


def load_activity_pre() -> pd.DataFrame:
    """Pre-period activity, days -28 to -1. Columns: user_id, date, sessions, rel_day.

    Built from the raw file on first use if the derived file does not exist yet (fresh checkout).
    """
    if not config.ACTIVITY_PRE.exists():
        build_activity_pre()
    pre = pd.read_csv(config.ACTIVITY_PRE, parse_dates=["date"])
    if pre["rel_day"].max() > -1:
        raise ValueError("Pre-period file contains day 0 or later")
    return pre


def load_activity_full() -> pd.DataFrame:
    """Full activity, days -28 to +14. Locked until the Phase 5 gate is approved."""
    if not config.OUTCOME_UNLOCKED:
        raise OutcomeLockedError(
            "Outcome data is locked until the Phase 5 gate is approved "
            "(config.OUTCOME_UNLOCKED is False). Use load_activity_pre()."
        )
    full = _read_raw_activity_with_rel_day()
    _check_pre_period_matches(full)
    return full


def _check_pre_period_matches(full: pd.DataFrame) -> None:
    """Raise if the raw file's days -28 to -1 differ from the derived pre-period file."""
    cols = ["user_id", "rel_day", "sessions"]
    raw_pre = (
        full.loc[full["rel_day"].between(*config.PRE), cols]
        .sort_values(["user_id", "rel_day"])
        .reset_index(drop=True)
    )
    derived = load_activity_pre()[cols].sort_values(["user_id", "rel_day"]).reset_index(drop=True)
    if not raw_pre.equals(derived):
        raise ValueError(
            "Raw activity days -28 to -1 do not match data/derived/activity_pre.csv; "
            "the design and the outcome would come from different data."
        )


def full_file_structure() -> dict:
    """Structural checks on the raw activity file. Returns counts only.

    No session totals or group comparisons are computed for day 0 onward.
    """
    act = _read_raw_activity_with_rel_day()
    per_user = act.groupby("user_id")
    rel_sets_ok = per_user["rel_day"].apply(
        lambda s: sorted(s.tolist()) == list(range(config.WINDOW_MIN, config.WINDOW_MAX + 1))
    )
    dates_consecutive = per_user["date"].apply(
        lambda s: (s.sort_values().diff().dropna().dt.days == 1).all()
    )
    sessions = act["sessions"]
    return {
        "n_rows": int(len(act)),
        "n_users": int(act["user_id"].nunique()),
        "n_users_missing_exposure_row": int(act["rel_day"].isna().groupby(act["user_id"]).any().sum()),
        "n_duplicate_user_days": int(act.duplicated(["user_id", "date"]).sum()),
        "rows_per_user_min": int(per_user.size().min()),
        "rows_per_user_max": int(per_user.size().max()),
        "n_users_with_exact_window": int(rel_sets_ok.sum()),
        "n_users_with_consecutive_dates": int(dates_consecutive.sum()),
        "rel_day_min": int(act["rel_day"].min()),
        "rel_day_max": int(act["rel_day"].max()),
        "n_missing_sessions": int(sessions.isna().sum()),
        "n_negative_sessions": int((sessions < 0).sum()),
        "n_non_integer_sessions": int((sessions.dropna() % 1 != 0).sum()),
    }
