"""R26 intraday H1 signals. Same lagged volatility and decision times for every pair."""

import numpy as np
import pandas as pd

from . import harvest_r21_signals as r21
from .weekly_challengers import true_range, wilder

RULES = ("sweep", "squeeze", "pullback", "body", "failure")
SCALES = r21.SCALES
_HOUR = pd.Timedelta(hours=1)


def features(h1: pd.DataFrame, scale: float) -> pd.DataFrame:
    """Use each H1 close once. No level or risk distance includes that bar's range."""
    if scale not in SCALES:
        raise ValueError("unknown R26 scale")
    if not isinstance(h1.index, pd.DatetimeIndex) or h1.index.tz is None:
        raise ValueError("timezone-aware H1 index required")
    out = h1[r21._OHLC].tz_convert("UTC").copy()
    index = out.index
    if (
        not index.is_unique
        or not index.is_monotonic_increasing
        or not index.equals(index.floor("h"))
    ):
        raise ValueError("H1 timestamps must be unique, increasing and hourly")
    entry = index + _HOUR
    out["atr"] = wilder(true_range(out), 14).shift()
    out["sl"] = 1.5 * scale * out.atr
    out["tp"] = 2.25 * scale * out.atr
    ready = (entry.weekday < 5) & (entry.hour >= 6) & (entry.hour <= 15) & out.atr.gt(0)
    fast, middle, slow, ema_fast, ema_slow = (round(n * scale) for n in (4, 8, 12, 20, 50))
    prior = out.close.shift()
    up, down = out.close > out.open, out.close < out.open
    width = out.high - out.low

    def side(n, long, short):
        valid = ready & index.to_series().diff(n).eq(n * _HOUR)
        return np.select([valid & long, valid & short], [1, -1], default=0)

    for name, n in (("short", fast), ("medium", middle), ("long", slow)):
        out[name + "_high"] = out.high.shift().rolling(n).max()
        out[name + "_low"] = out.low.shift().rolling(n).min()
    back_inside = out.close.between(out.medium_low, out.medium_high, inclusive="neither")
    out["sweep"] = side(
        middle,
        up & back_inside & (out.low < out.medium_low),
        down & back_inside & (out.high > out.medium_high),
    )
    out["mean_range"] = width.shift().rolling(fast).mean()
    compressed = out.mean_range <= 0.75 * out.atr
    out["squeeze"] = side(
        fast, compressed & (out.close > out.short_high), compressed & (out.close < out.short_low)
    )

    out["ema_fast"] = prior.ewm(span=ema_fast, min_periods=ema_fast, adjust=False).mean()
    out["ema_slow"] = prior.ewm(span=ema_slow, min_periods=ema_slow, adjust=False).mean()
    out["slope"] = out.ema_fast.diff(fast)
    rising = (out.ema_fast > out.ema_slow) & out.slope.gt(0)
    falling = (out.ema_fast < out.ema_slow) & out.slope.lt(0)
    out["pullback"] = side(
        fast + 1,
        up & rising & (out.low <= out.ema_fast) & (out.close > out.ema_fast),
        down & falling & (out.high >= out.ema_fast) & (out.close < out.ema_fast),
    )
    out["body_ratio"] = (out.close - out.open) / width.where(width > 0)
    out["body"] = side(
        slow,
        out.body_ratio.ge(0.6) & (out.close > out.long_high),
        out.body_ratio.le(-0.6) & (out.close < out.long_low),
    )

    # Freeze both channel edges before the failed breakout, not after it.
    lower, upper = out.medium_low.shift(), out.medium_high.shift()
    reclaimed = out.close.between(lower, upper, inclusive="neither")
    out["failure"] = side(
        middle + 1, up & reclaimed & (prior < lower), down & reclaimed & (prior > upper)
    )
    return out.set_axis(entry).rename_axis("entry_ts")


def causality_gate(h1: pd.DataFrame) -> list[dict]:
    """Compare every input, indicator and decision through both perturbation cutoffs."""
    records = []
    for scale in SCALES:
        base = features(h1, scale)
        for cut in r21._CUTS:
            future = h1.index >= cut
            before = base.loc[:cut]
            if not future.any() or before.empty:
                raise ValueError(f"missing observations before or after {cut}")
            counts = {rule: int(before[rule].ne(0).sum()) for rule in RULES}
            for factor in (1.35, 0.65):
                shocked = h1.copy()
                shocked.loc[future, r21._OHLC] = shocked.loc[future, r21._OHLC] * factor
                after = features(shocked, scale).loc[:cut]
                pd.testing.assert_frame_equal(
                    before, after, check_exact=True, obj=f"R26 {scale=} {cut=} {factor=}"
                )
                records.append(
                    {
                        "scale": scale,
                        "cut": cut.isoformat(),
                        "factor": factor,
                        "rows": len(before),
                        "diffs": 0,
                        "counts": counts,
                    }
                )
    return records
