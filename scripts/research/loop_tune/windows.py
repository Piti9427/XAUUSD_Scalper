"""Frozen sample roles. Selection code may read the train window only."""

from __future__ import annotations

import pandas as pd

WARMUP_YEARS = (2010,)
HOLDOUT_YEARS = (2011, 2012, 2013, 2014)
TRAIN_YEARS = (2015, 2016, 2017, 2018, 2019)
WF_TEST_YEARS = (2018, 2019, 2020)
OOS_YEARS = (2021, 2022, 2023, 2024, 2025, 2026)
SELECTION_YEARS = TRAIN_YEARS

WINDOWS = {
    "warmup": WARMUP_YEARS,
    "holdout": HOLDOUT_YEARS,
    "train": TRAIN_YEARS,
    "walk_forward_test": WF_TEST_YEARS,
    "oos": OOS_YEARS,
}


def _start(year: int) -> pd.Timestamp:
    return pd.Timestamp(year=year, month=1, day=1, tz="UTC")


def _end_exclusive(year: int) -> pd.Timestamp:
    return pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")


def window_bounds(role: str, year: int | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    if role == "train":
        return _start(TRAIN_YEARS[0]), _end_exclusive(TRAIN_YEARS[-1])
    if role == "holdout":
        return _start(HOLDOUT_YEARS[0]), _end_exclusive(HOLDOUT_YEARS[-1])
    if role == "oos":
        return _start(OOS_YEARS[0]), _end_exclusive(OOS_YEARS[-1])
    if role == "walk_forward_year":
        if year not in WF_TEST_YEARS:
            raise ValueError(f"walk-forward year {year} is outside {WF_TEST_YEARS}")
        return _start(year), _end_exclusive(year)
    raise ValueError(f"unknown window role {role}")


def assert_selection_years(years) -> None:
    """Fail closed if a selector is handed holdout, OOS, or the 2020 stability year."""
    got = tuple(years)
    if got != TRAIN_YEARS:
        raise ValueError(f"selector years must be {TRAIN_YEARS}, got {got}")


def clip_end(nominal_end: pd.Timestamp, last_bar: pd.Timestamp) -> pd.Timestamp:
    if last_bar.tzinfo is None or nominal_end.tzinfo is None:
        raise ValueError("window bounds must be timezone-aware")
    return min(nominal_end, last_bar + pd.Timedelta(minutes=1))
