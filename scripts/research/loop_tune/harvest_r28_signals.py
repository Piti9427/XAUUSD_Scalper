"""Three local FX clocks. All inputs and order timestamps remain UTC."""

from itertools import product

import numpy as np
import pandas as pd

from .harvest_r21_signals import SCALES, _OHLC, _CUTS
from .weekly_challengers import true_range, wilder

SESSIONS = {
    "tokyo": ("Asia/Tokyo", 9, 4),
    "london": ("Europe/London", 8, 4),
    "new_york": ("America/New_York", 8, 2),
}
RULES = ("breakout", "retest", "rejection", "drive", "continuation", "fade")
PROFILES = {"tight": (1.0, 1.5), "standard": (1.5, 2.25), "wide": (2.0, 3.0)}
HOUR = pd.Timedelta(hours=1)


def features(h1, scale):
    if scale not in SCALES or not isinstance(h1.index, pd.DatetimeIndex) or h1.index.tz is None:
        raise ValueError("registered scale and timezone-aware H1 required")
    f = h1[_OHLC].tz_convert("UTC").copy()
    index = f.index
    if (
        not index.is_unique
        or not index.is_monotonic_increasing
        or not index.equals(index.floor("h"))
    ):
        raise ValueError("expected increasing unique H1 opens")
    entry = index + HOUR
    f["atr"] = wilder(true_range(f), 14).shift()
    f["buffer"] = 0.10 * scale * f.atr
    f["session"] = ""
    # A k-bar lag must span k real hours. Never backfill a missed opening candle.
    opening = ["opening_" + x for x in _OHLC]
    f[opening] = np.nan
    for name, (zone, start, n) in SESSIONS.items():
        local = index.tz_convert(zone)
        allowed = (local.weekday < 5) & (entry.hour < 16)
        for k in range(1, n + 1):
            match = allowed & (local.hour == start + k) & index.to_series().diff(k).eq(k * HOUR)
            if f.loc[match, "session"].ne("").any():
                raise ValueError("overlapping sessions")
            f.loc[match, "session"] = name
            f.loc[match, opening] = f[_OHLC].shift(k).loc[match].to_numpy()
    high, low = f.opening_high, f.opening_low
    mid = (high + low) / 2
    ready = f.atr.gt(0) & (high - low).between(0.5 * f.atr, 2.5 * f.atr)
    prev = f.close.shift()
    fast, slow, n = (round(s * scale) for s in (20, 50, 4))
    f["ema_fast"] = prev.ewm(span=fast, adjust=False, min_periods=fast).mean()
    f["ema_slow"] = prev.ewm(span=slow, adjust=False, min_periods=slow).mean()
    f["slope"] = f.ema_fast.diff(n)

    def direction(buy, sell):
        return np.select(
            [ready & (f.close > f.open) & buy, ready & (f.close < f.open) & sell],
            [1, -1],
            default=0,
        )

    up, down = f.close.gt(high + f.buffer), f.close.lt(low - f.buffer)
    bull, bear = f.opening_close > f.opening_open, f.opening_close < f.opening_open
    f["breakout"] = direction(up & (prev <= high), down & (prev >= low))
    f["retest"] = direction(
        up & (prev > high) & (f.low <= high), down & (prev < low) & (f.high >= low)
    )
    inside = f.close.between(low, high, inclusive="neither")
    f["rejection"] = direction(
        inside & (f.low < low - f.buffer), inside & (f.high > high + f.buffer)
    )
    f["drive"] = direction(
        (f.breakout == 1) & bull & (f.slope > 0) & (f.ema_fast > f.ema_slow),
        (f.breakout == -1) & bear & (f.slope < 0) & (f.ema_fast < f.ema_slow),
    )
    f["continuation"] = direction(
        bull & (f.close > mid) & (f.close > prev), bear & (f.close < mid) & (f.close < prev)
    )
    f["fade"] = direction(
        bear & (prev <= mid) & (f.close > mid), bull & (prev >= mid) & (f.close < mid)
    )
    return f.set_axis(entry).rename_axis("entry_ts")


def causality_gate(h1):
    rows = []
    for scale in SCALES:
        original = features(h1, scale)
        for cut in _CUTS:
            before = original.loc[:cut]
            future = h1.index >= cut
            if before.empty or not future.any():
                raise ValueError("cutoff outside history")
            counts = {
                f"{s}/{k}": int(before.loc[before.session == s, k].ne(0).sum())
                for s, k in product(SESSIONS, RULES)
            }
            for factor in (1.35, 0.65):
                shock = h1.copy()
                shock.loc[future, _OHLC] = shock.loc[future, _OHLC] * factor
                pd.testing.assert_frame_equal(
                    before, features(shock, scale).loc[:cut], check_exact=True
                )
                rows.append(
                    dict(
                        scale=scale,
                        cut=cut.isoformat(),
                        factor=factor,
                        counts=counts,
                        rows=len(before),
                        diffs=0,
                    )
                )
    return rows
