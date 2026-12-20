"""Round 25 H1 research signals. No execution or pricing assumptions."""

import numpy as np
import pandas as pd

from . import harvest_r21_signals as r21
from .weekly_challengers import true_range, wilder

RULES = ("session", "pullback", "momentum")
SCALES = r21.SCALES
_HOUR = pd.Timedelta(hours=1)


def features(h1: pd.DataFrame, scale: float) -> pd.DataFrame:
    """Stamp decisions at the closed signal bar's end, never a later available open."""
    if scale not in SCALES:
        raise ValueError("unknown R25 scale")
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
    prior = out.close.shift()
    out["ema20"] = prior.ewm(span=20, adjust=False, min_periods=20).mean()
    out["ema50"] = prior.ewm(span=50, adjust=False, min_periods=50).mean()
    out["atr"] = wilder(true_range(out), 14)
    out["sl"] = 1.5 * scale * out.atr
    out["tp"] = 2 * out.sl
    ready = (
        (entry.weekday < 5)
        & (entry.hour >= 6)
        & (entry.hour <= 15)
        & index.to_series().diff().eq(_HOUR)
        & out.atr.gt(0)
    )
    buy = ready & out.ema20.gt(out.ema50)
    sell = ready & out.ema20.lt(out.ema50)

    # Keep range levels hidden until the UTC [00, 06) interval has finished.
    day = index.normalize()
    early = out.loc[index.hour < 6]
    ranges = early.groupby(early.index.normalize()).agg(
        upper=("high", "max"), lower=("low", "min"), hours=("close", "count")
    )
    levels = ranges.reindex(day).set_axis(index)
    known = (index.hour >= 6) & levels.hours.ge(4)
    out["session_high"] = levels.upper.where(known)
    out["session_low"] = levels.lower.where(known)
    up = buy & prior.le(out.session_high) & out.close.gt(out.session_high)
    down = sell & prior.ge(out.session_low) & out.close.lt(out.session_low)
    first = (up | down).groupby(day).cumsum().eq(1)
    out["session"] = np.select([first & up, first & down], [1, -1], default=0)

    up = buy & prior.le(out.ema20) & out.close.gt(out.ema20)
    down = sell & prior.ge(out.ema20) & out.close.lt(out.ema20)
    out["pullback"] = np.select([up, down], [1, -1], default=0)

    # Both the current and previous channel must span consecutive H1 observations.
    n = round(6 * scale)
    out["upper"] = out.high.shift().rolling(n).max()
    out["lower"] = out.low.shift().rolling(n).min()
    continuous = index.to_series().diff(n + 1).eq((n + 1) * _HOUR)
    up = buy & prior.le(out.upper.shift()) & out.close.gt(out.upper)
    down = sell & prior.ge(out.lower.shift()) & out.close.lt(out.lower)
    out["momentum"] = np.select([continuous & up, continuous & down], [1, -1], default=0)
    return out.set_axis(entry).rename_axis("entry_ts")


def causality_gate(h1: pd.DataFrame) -> list[dict]:
    """Reject any change to an indicator or decision through either UTC cutoff."""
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
                    before, after, check_exact=True, obj=f"R25 {scale=} {cut=} {factor=}"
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
