"""Causal bar signals for the preregistered families. No price forward-fill."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from scripts.research.data import bars
from scripts.research.strategies import wilder

from .preregister import SPEC_BY_NAME, Spec


@dataclass(frozen=True)
class Intent:
    available_time: pd.Timestamp
    direction: int
    stop_distance: float
    reward_risk: float
    spec_name: str


def mid_as_bid_frame(paired: pd.DataFrame) -> pd.DataFrame:
    """Midpoint of pinned bid/ask. Exness spread is applied later, not the source spread."""
    out = pd.DataFrame(index=paired.index)
    for col in ("open", "high", "low", "close"):
        out[f"bid_{col}"] = (paired[f"bid_{col}"] + paired[f"ask_{col}"]) / 2.0
    return out


def resample_mid(paired_or_bid: pd.DataFrame, minutes: int) -> pd.DataFrame:
    frame = paired_or_bid
    if "bid_open" not in frame.columns:
        frame = mid_as_bid_frame(paired_or_bid)
    resampled = bars(frame, minutes)
    resampled = resampled.rename(columns=str.lower)
    return resampled


def add_features(frame: pd.DataFrame, atr_period: int = 14, efficiency_n: int = 20) -> pd.DataFrame:
    out = frame.copy()
    prior = out.close.shift()
    tr = pd.concat(
        [out.high - out.low, (out.high - prior).abs(), (out.low - prior).abs()],
        axis=1,
    ).max(axis=1)
    out["atr"] = wilder(tr, atr_period)
    change = (out.close - out.close.shift(efficiency_n)).abs()
    path = out.close.diff().abs().rolling(efficiency_n).sum()
    out["efficiency"] = change / path.replace(0, np.nan)
    delta = out.close.diff()
    gain = wilder(delta.clip(lower=0).fillna(0), atr_period)
    loss = wilder((-delta.clip(upper=0)).fillna(0), atr_period)
    rsi = 100 - 100 / (1 + gain / loss)
    rsi = rsi.where(~((loss == 0) & (gain > 0)), 100.0)
    rsi = rsi.where(~((loss == 0) & (gain == 0)), 50.0)
    out["rsi"] = rsi
    return out


def _directions(spec: Spec, frame: pd.DataFrame) -> np.ndarray:
    params = spec.params
    close = frame.close
    if spec.kind == "donchian":
        lookback = int(params["lookback"])
        prior_high = frame.high.shift(1).rolling(lookback).max()
        prior_low = frame.low.shift(1).rolling(lookback).min()
        direction = np.where(close > prior_high, 1, np.where(close < prior_low, -1, 0))
    elif spec.kind == "ema":
        fast = close.ewm(
            span=int(params["fast"]), adjust=False, min_periods=int(params["fast"])
        ).mean()
        slow = close.ewm(
            span=int(params["slow"]), adjust=False, min_periods=int(params["slow"])
        ).mean()
        direction = np.where(
            (fast > slow) & (fast.shift(1) <= slow.shift(1)),
            1,
            np.where((fast < slow) & (fast.shift(1) >= slow.shift(1)), -1, 0),
        )
    elif spec.kind == "sma_fade":
        period = int(params["period"])
        sma = close.rolling(period).mean()
        extension = float(params["extension"]) * frame.atr
        quiet = frame.efficiency < float(params["efficiency_max"])
        buy = quiet & (frame.low <= sma - extension) & (close > frame.open) & (close < sma)
        sell = quiet & (frame.high >= sma + extension) & (close < frame.open) & (close > sma)
        direction = np.where(buy, 1, np.where(sell, -1, 0))
    elif spec.kind == "rsi_fade":
        quiet = frame.efficiency < float(params["efficiency_max"])
        buy = quiet & (frame.rsi.shift(1) < float(params["buy_level"])) & (close > frame.open)
        sell = quiet & (frame.rsi.shift(1) > float(params["sell_level"])) & (close < frame.open)
        direction = np.where(buy, 1, np.where(sell, -1, 0))
    elif spec.kind == "squeeze_break":
        squeezed = frame.atr < float(params["ratio"]) * frame.atr.shift(
            int(params["squeeze_lookback"])
        )
        armed = squeezed.shift(1).fillna(False)
        lookback = int(params["break_lookback"])
        prior_high = frame.high.shift(1).rolling(lookback).max()
        prior_low = frame.low.shift(1).rolling(lookback).min()
        buy = armed & (close > prior_high)
        sell = armed & (close < prior_low)
        direction = np.where(buy, 1, np.where(sell, -1, 0))
    else:
        raise ValueError(spec.kind)
    floor = params.get("efficiency_min")
    if floor is not None:
        direction = np.where(frame.efficiency >= float(floor), direction, 0)
    invalid = ~(frame.atr > 0) | frame.atr.isna() | (frame.high <= frame.low)
    return np.where(invalid, 0, direction).astype(int)


def intents_from_frame(spec: Spec, frame: pd.DataFrame) -> list[Intent]:
    featured = frame if "atr" in frame.columns else add_features(frame)
    direction = _directions(spec, featured)
    out: list[Intent] = []
    delta = pd.Timedelta(minutes=spec.timeframe)
    atr = featured.atr.to_numpy(float)
    index = featured.index
    for i, side in enumerate(direction):
        if side == 0 or not np.isfinite(atr[i]) or atr[i] <= 0:
            continue
        stamp = index[i]
        if stamp.tzinfo is None:
            raise ValueError("signal bars must be timezone-aware")
        out.append(
            Intent(
                available_time=stamp + delta,
                direction=int(side),
                stop_distance=float(atr[i] * spec.params["atr_mult"]),
                reward_risk=float(spec.params["rr"]),
                spec_name=spec.name,
            )
        )
    return out


def intents_for_spec(spec: Spec, frames: dict[int, pd.DataFrame]) -> list[Intent]:
    if spec.timeframe not in frames:
        raise ValueError(f"missing {spec.timeframe}-minute bars for {spec.name}")
    return intents_from_frame(spec, frames[spec.timeframe])


def is_h4_close(stamp: pd.Timestamp) -> bool:
    """True when `stamp` is a 4-hour boundary. H4 signals become tradable then."""
    return stamp == stamp.floor("240min")


def latest_h4_efficiency(h4: pd.DataFrame, when: pd.Timestamp) -> float:
    """Efficiency of the last H4 bar whose close is at or before `when`."""
    if "efficiency" not in h4.columns:
        raise ValueError("H4 frame is missing efficiency")
    closes = h4.index + pd.Timedelta(minutes=240)
    prior = closes[closes <= when]
    if len(prior) == 0:
        return float("nan")
    return float(h4.efficiency.iloc[len(prior) - 1])


def route_intents(
    trend: list[Intent],
    compression: list[Intent],
    mean_revert: list[Intent],
    h4: pd.DataFrame,
    *,
    trend_min: float = 0.35,
    range_max: float = 0.25,
    spec_name: str = "router_v1",
) -> list[Intent]:
    """Shared-clock router. Trend regime does not fall through to range."""
    by_time: dict[pd.Timestamp, list[tuple[str, Intent]]] = {}
    for family, bucket in (("trend", trend), ("compression", compression), ("range", mean_revert)):
        for intent in bucket:
            by_time.setdefault(intent.available_time, []).append((family, intent))
    routed: list[Intent] = []
    for stamp in sorted(by_time):
        efficiency = latest_h4_efficiency(h4, stamp)
        chosen: Intent | None = None
        grouped = {family: intent for family, intent in by_time[stamp]}
        if np.isfinite(efficiency) and efficiency >= trend_min:
            # Trend regime stays flat unless an H4 signal closes on this timestamp.
            candidate = grouped.get("trend")
            if candidate is not None and is_h4_close(stamp):
                chosen = candidate
        elif "compression" in grouped:
            chosen = grouped["compression"]
        elif np.isfinite(efficiency) and efficiency < range_max:
            chosen = grouped.get("range")
        if chosen is not None:
            routed.append(
                Intent(
                    stamp,
                    chosen.direction,
                    chosen.stop_distance,
                    chosen.reward_risk,
                    spec_name,
                )
            )
    return routed


def spec_or_raise(name: str) -> Spec:
    try:
        return SPEC_BY_NAME[name]
    except KeyError as exc:
        raise ValueError(f"spec is not in the preregistered grid: {name}") from exc
