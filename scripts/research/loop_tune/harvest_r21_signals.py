"""Closed H1/H4 research signals. H1 inputs are indexed by UTC bar open."""

import numpy as np
import pandas as pd

from .weekly_challengers import adx, resample_ohlc, true_range, wilder

SCALES = (0.8, 0.9, 1.0, 1.1, 1.2)
_OHLC = ["open", "high", "low", "close"]
_CUTS = (pd.Timestamp("2018-06-15 12:00", tz="UTC"), pd.Timestamp("2018-06-14 13:00", tz="UTC"))


def _daily(h1: pd.DataFrame) -> pd.DataFrame:
    daily = resample_ohlc(h1, "1D")
    daily = daily.loc[daily.index.weekday < 5]
    ranges = daily.high - daily.low
    result = pd.DataFrame(
        {
            "d_close": daily.close,
            "d_range": ranges,
            "d_min4": ranges.rolling(4).min(),
            "ema20": daily.close.ewm(span=20, adjust=False, min_periods=20).mean(),
            "ema50": daily.close.ewm(span=50, adjust=False, min_periods=50).mean(),
        }
    )
    # Relabel the completed rows, never reindex the original Series by tomorrow's date.
    return result.set_axis(daily.index + pd.Timedelta(days=1))


def features(h1: pd.DataFrame, track: str, scale: float) -> pd.DataFrame:
    """Return every bar's decision and its inputs, stamped at first possible entry."""
    index = h1.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None:
        raise ValueError("timezone-aware H1 index required")
    if (
        not index.is_monotonic_increasing
        or not index.is_unique
        or not index.equals(index.floor("h"))
    ):
        raise ValueError("H1 timestamps must be unique, increasing and hourly")
    if track not in ("A", "B") or scale not in SCALES:
        raise ValueError("unknown track or scale")
    h1 = h1[_OHLC].tz_convert("UTC")
    bars = h1
    if track == "B":
        h4 = resample_ohlc(h1, "4h")
        counts = h1.close.resample("4h").count()
        bars = h4.loc[counts.reindex(h4.index) == 4]
    # Even a bar ending at midnight may use only the D1 context known when it opened.
    out = bars.join(_daily(h1).reindex(bars.index, method="ffill"))
    out["atr"] = wilder(true_range(bars), 14)
    out["prev_close"] = bars.close.shift()
    out.index = bars.index + pd.Timedelta(hours=1 if track == "A" else 4)
    out.index.name = "entry_ts"
    ready = out.atr.gt(0) & (out.index.weekday < 5)
    if track == "A":
        ready &= out.d_range.gt(0) & out.d_range.eq(out.d_min4)
        ready &= (out.index.hour >= 8) & (out.index.hour <= 16)
        half = 0.5 * scale * out.d_range
        out["upper"] = out.d_close + half
        out["lower"] = out.d_close - half
        prior_upper, prior_lower = out.upper, out.lower
        stop_atr = 1.5
    else:
        lookback = round(12 * scale)
        out["adx"] = adx(bars).to_numpy()
        ready &= out.adx.ge(18)
        out["upper"] = out.high.shift().rolling(lookback).max()
        out["lower"] = out.low.shift().rolling(lookback).min()
        prior_upper, prior_lower = out.upper.shift(), out.lower.shift()
        stop_atr = 2.0
    buy = (
        ready & (out.ema20 > out.ema50) & (out.close > out.upper) & (out.prev_close <= prior_upper)
    )
    sell = (
        ready & (out.ema20 < out.ema50) & (out.close < out.lower) & (out.prev_close >= prior_lower)
    )
    out["side"] = np.select([buy, sell], [1, -1], default=0)
    out["sl"] = stop_atr * scale * out.atr
    out["tp"] = 2 * out.sl
    return out


def causality_gate(h1: pd.DataFrame) -> list[dict]:
    """Fail before replay if either future shock changes any prefix decision or input."""
    records = []
    for cut in _CUTS:
        future = h1.index >= cut
        if not future.any() or future.all():
            raise ValueError(f"missing prices before or after {cut}")
        for track in ("A", "B"):
            for scale in SCALES:
                before = features(h1, track, scale).loc[:cut]
                if before.empty:
                    raise ValueError(f"no completed bars before {cut}")
                for factor in (1.35, 0.65):
                    shocked = h1.copy()
                    shocked.loc[future, _OHLC] = shocked.loc[future, _OHLC] * factor
                    after = features(shocked, track, scale).loc[:cut]
                    pd.testing.assert_frame_equal(
                        before, after, check_exact=True, obj=f"{track} {scale=} {cut=} {factor=}"
                    )
                    records.append(
                        {
                            "track": track,
                            "scale": scale,
                            "cut": cut.isoformat(),
                            "factor": factor,
                            "signals": int(before.side.ne(0).sum()),
                            "rows": len(before),
                            "diffs": 0,
                        }
                    )
    return records
