"""London opening range on closed UTC H1 bars. No synthetic bars or quote lookup."""

import numpy as np
import pandas as pd

from .harvest_r21_signals import SCALES, _OHLC, _CUTS
from .weekly_challengers import true_range, wilder

RULES = ("breakout", "retest", "rejection", "drive")
HOUR = pd.Timedelta(hours=1)


def features(h1, scale):
    if scale not in SCALES or not isinstance(h1.index, pd.DatetimeIndex) or h1.index.tz is None:
        raise ValueError("expected a registered scale and timezone-aware H1 index")
    f = h1[_OHLC].tz_convert("UTC").copy()
    index = f.index
    if (
        not index.is_unique
        or not index.is_monotonic_increasing
        or not index.equals(index.floor("h"))
    ):
        raise ValueError("expected ordered unique UTC hours")
    entry = index + HOUR
    local = index.tz_convert("Europe/London")
    f["local_hour"] = entry.tz_convert("Europe/London").hour
    f["atr"] = wilder(true_range(f), 14).shift()
    f["sl"] = 1.5 * scale * f.atr
    f["tp"] = 2.25 * scale * f.atr
    f["buffer"] = 0.1 * scale * f.atr
    # A lag of k observed candles must span exactly k hours back to the opening bar.
    for field in _OHLC:
        f["opening_" + field] = np.nan
    for k in range(1, 5):
        match = (local.weekday < 5) & (local.hour == 8 + k) & index.to_series().diff(k).eq(k * HOUR)
        f.loc[match, ["opening_" + field for field in _OHLC]] = (
            f[_OHLC].shift(k).loc[match].to_numpy()
        )
    high, low = f.opening_high, f.opening_low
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
    f["breakout"] = direction(up & (prev <= high), down & (prev >= low))
    f["retest"] = direction(
        up & (prev > high) & (f.low <= high), down & (prev < low) & (f.high >= low)
    )
    inside = f.close.between(low, high, inclusive="neither")
    f["rejection"] = direction(
        inside & (f.low < low - f.buffer), inside & (f.high > high + f.buffer)
    )
    f["drive"] = direction(
        (f.breakout == 1)
        & (f.opening_close > f.opening_open)
        & (f.slope > 0)
        & (f.ema_fast > f.ema_slow),
        (f.breakout == -1)
        & (f.opening_close < f.opening_open)
        & (f.slope < 0)
        & (f.ema_fast < f.ema_slow),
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
            counts = {k: int(before[k].ne(0).sum()) for k in RULES}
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
