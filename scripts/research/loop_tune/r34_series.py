"""R34 A1.4–6. IS-only observations, publication clocks and candidate vetoes."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import harvest_r29_native as N
from .r34_events import utc_to_tape


def _dates(column):
    dates = pd.DatetimeIndex(pd.to_datetime(column, utc=True)).as_unit("ns")
    if (
        not len(dates)
        or not dates.is_monotonic_increasing
        or not dates.is_unique
        or (dates.asi8 % N.DAY).any()
        or dates[0].value < N.LO
        or dates[-1].value >= N.HI
    ):
        raise ValueError("expected unique, ordered IS observation dates")
    return dates


def cot_release(as_of):
    """True UTC. The shutdown batch may arrive after some newer reports."""
    earliest = as_of + pd.Timedelta(days=13)
    monday = earliest + pd.to_timedelta((-earliest.weekday) % 7, unit="D")
    shutdown = (as_of >= "2018-12-18") & (as_of <= "2019-03-05")
    return monday.where(~shutdown, pd.Timestamp("2019-04-01", tz="UTC"))


def realised_vol(m, calendar):
    """First minute of each tape date and long gaps contribute no return."""
    times = m.index.as_unit("ns").asi8
    close = m.close.to_numpy(float)
    day = times // N.DAY
    valid = (day[1:] == day[:-1]) & (np.diff(times) <= 60 * N.MINUTE)
    squared = np.r_[0.0, np.where(valid, np.log(close[1:] / close[:-1]) ** 2, 0.0)]
    # Pool Sunday's intraday observations with Monday, retaining both midnight resets.
    groups = pd.Series(squared).groupby(day + ((day + 3) % 7 == 6))
    rv = np.sqrt(groups.sum()[groups.size() >= 600])
    return rv.reindex(calendar.asi8 // N.DAY).to_numpy()


def _returns(closes, start, end):
    valid = (start >= 0) & (end >= 0)
    result = np.full(len(start), np.nan)
    result[valid] = closes[end[valid]] / closes[start[valid]] - 1.0
    return result


def _weekly_returns(m, release):
    # Last M1 close known at each endpoint. M1 stamps denote opens.
    stamps = m.index.as_unit("ns").asi8
    start = utc_to_tape(release - pd.Timedelta(weeks=13)).asi8
    end = utc_to_tape(release).asi8
    return _returns(
        m.close.to_numpy(float), stamps.searchsorted(start) - 1, stamps.searchsorted(end) - 1
    )


def _daily_returns(m, available):
    days = m.index.as_unit("ns").asi8 // N.DAY
    daily = m.close.groupby(days).last()
    daily = daily[(daily.index + 3) % 7 < 5]
    end = daily.index.to_numpy().searchsorted(available // N.DAY) - 1
    return _returns(daily.to_numpy(), end - 5, end)


@dataclass(frozen=True)
class Series:
    """One observation per release, stable as-of order inside a release batch."""

    key: str
    available: np.ndarray
    values: np.ndarray

    def __post_init__(self):
        if (
            not len(self.values)
            or self.available.shape != self.values.shape
            or (np.diff(self.available) < 0).any()
            or not np.isfinite(self.values).all()
            or self.available[0] < N.LO
            or self.available[-1] >= N.HI
        ):
            raise ValueError(f"invalid {self.key} observations")

    @property
    def shifts(self):
        lo = 26 if self.key in ("P1", "P1c") else 130
        return range(lo, len(self.values) - lo + 1)

    def asof(self, decisions):
        rows = self.available.searchsorted(decisions, side="right") - 1
        known = rows >= 0
        if (self.available[rows[known]] > decisions[known]).any():
            raise ValueError(f"{self.key}: premature use of unpublished observation")
        return rows

    def veto(self, decisions, sides, shift=0):
        """Roll raw observations on fixed publication times, then reapply warmup."""
        if shift and shift not in self.shifts:
            raise ValueError("shift outside registered range")
        x = np.roll(self.values, shift)
        rows = self.asof(decisions)
        mask = np.zeros(len(rows), bool)
        if self.key in ("P2", "P2c"):
            # P2c observations are already five-trading-day price returns.
            known = rows >= (5 if self.key == "P2" else 0)
            idx = rows[known]
            change = x[idx] - x[idx - 5] if self.key == "P2" else x[idx]
            mask[known] = sides[known] * change > 0
            return mask
        if self.key in ("G5", "G6"):
            window, minimum, levels = 252, 126, [80]
        elif self.key in ("P1", "P1c"):
            window, minimum, levels = 156, 52, [90, 10]
        else:
            raise ValueError(f"unregistered series {self.key}")
        known = rows >= minimum
        idx = rows[known]
        if not len(idx):
            return mask
        # Only calculate percentiles for observed candidate rows. The current
        # observation is excluded even when the window is still expanding.
        bounds = np.empty((len(levels), len(idx)))
        full = idx >= window
        if full.any():
            history = np.lib.stride_tricks.sliding_window_view(x, window)[idx[full] - window]
            bounds[:, full] = np.percentile(history, levels, axis=1, method="linear")
        for i in np.flatnonzero(~full):
            bounds[:, i] = np.percentile(x[: idx[i]], levels, method="linear")
        high = x[idx] > bounds[0]
        mask[known] = (
            high if len(levels) == 1 else np.where(sides[known] == 1, high, x[idx] < bounds[1])
        )
        return mask


def build(m, gvz, cot, treasury):
    """Retain only observations released inside IS. No pre-IS warmup."""
    series = {}

    def add(key, times, values, *, skip_unavailable=False):
        valid = times < N.HI
        if skip_unavailable:
            valid &= ~np.isnan(values)
        series[key] = Series(key, times[valid], values[valid])

    dates = _dates(gvz.date)
    available = dates.asi8 + N.DAY
    add("G5", available, gvz.GVZ.to_numpy(float))
    add("G6", available, realised_vol(m, dates), skip_unavailable=True)

    release = cot_release(_dates(cot.as_of_tuesday))
    order = np.argsort(release.asi8, kind="stable")
    release = release[order]
    available = utc_to_tape(release).asi8
    net = cot.M_Money_Positions_Long_All.to_numpy(float) - cot.M_Money_Positions_Short_All.to_numpy(
        float
    )
    add("P1", available, net[order])
    add("P1c", available, _weekly_returns(m, release), skip_unavailable=True)

    available = _dates(treasury.date).asi8 + 2 * N.DAY
    add("P2", available, treasury.real10.to_numpy(float))
    add("P2c", available, _daily_returns(m, available), skip_unavailable=True)
    return series
