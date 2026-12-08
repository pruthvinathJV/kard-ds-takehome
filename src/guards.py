"""Explicit checks that survive `python -O` (unlike assert). Used for the leakage firewall and data integrity."""

from __future__ import annotations

import pandas as pd


def require(condition: bool, message: str) -> None:
    """Raise ValueError with the message if the condition does not hold."""
    if not bool(condition):
        raise ValueError(message)


def require_max_rel_day(df: pd.DataFrame, max_day: int, what: str = "input") -> None:
    """Leakage firewall: every row of df must have rel_day <= max_day."""
    require(int(df["rel_day"].max()) <= max_day,
            f"outcome lock: {what} contains relative day {int(df['rel_day'].max())} > {max_day}")
