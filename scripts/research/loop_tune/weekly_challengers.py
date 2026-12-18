"""Weekly-income challenger suite: multi-symbol H4/D1 portfolio engine and gates.

Research fills only. Nothing here sends orders or reads the live C22 release.

Fill model (all symbols, M1 bars):
- Signals are computed on closed H4 bars and become tradable at the H4 close. Entry is the
  open of the first M1 bar at or after that close, within 60 minutes, plus half spread
  (``mid`` basis) or full spread (``bid`` basis) and entry slippage.
- Stops are stop-market fills with slippage; a gap through the stop fills at the bar open
  minus slippage. Targets and partials are limits with no slippage. A same-bar stop and
  target collision resolves to the stop. Time and end-of-window exits pay slippage.
- Swap is charged per UTC rollover crossed, in USD per minimum lot, with the symbol's
  triple-swap weekday at 3x and Saturday/Sunday at 0.
- A trading week runs Sunday 00:00 UTC to the next Sunday 00:00 UTC, so the Sunday open
  belongs to the week it starts. Weekly PnL is realized cash (partials count when filled).
"""

from __future__ import annotations

import heapq
import json
import math
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

NS_PER_MIN = 60_000_000_000
NS_PER_HOUR = 60 * NS_PER_MIN
NS_PER_DAY = 24 * NS_PER_HOUR
H4_NS = 4 * NS_PER_HOUR
START_EQUITY = 400.0
# Hard per-trade cap shared with the pinned XAUUSD policy. A min-lot fill may exceed the
# target risk but never this cap.
MAX_RISK_PCT = 0.10
ZERO_WEEK_EPS = 0.005
ENTRY_MAX_DELAY_NS = 60 * NS_PER_MIN
# 1970-01-01 was a Thursday (weekday 3 with Monday = 0).
_EPOCH_WEEKDAY = 3
# About one year of H4 bars (6 per day, ~260 trading days).
VOL_LOOKBACK_H4 = 1560
VOL_MIN_PERIODS = 260

SPLITS: dict[str, tuple[str, str]] = {
    "holdout": ("2011-01-01", "2015-01-01"),
    "is": ("2015-01-01", "2021-01-01"),
    "oos": ("2021-01-01", "2026-11-14"),
}

# Verified Round 0-7 numbers from the box (real Exness costs, 400 USD base per split).
VERIFIED_BENCHMARKS: dict[str, dict[str, dict[str, float]]] = {
    "5751_ref": {
        "is": {"net_usd": 348.01, "profit_factor": 1.803, "pos_weeks_pct": 9.9,
               "zero_weeks_pct": 69.7, "max_dd_pct": 13.4, "max_non_pos_streak": 52},
        "oos": {"net_usd": 3317.42, "profit_factor": 4.406, "pos_weeks_pct": 17.5,
                "zero_weeks_pct": 58.6, "max_dd_pct": 20.7, "max_non_pos_streak": 35},
        "holdout": {"net_usd": 150.17, "profit_factor": 1.382, "pos_weeks_pct": 11.5,
                    "zero_weeks_pct": 67.0, "max_dd_pct": 14.2, "max_non_pos_streak": 24},
    },
    "R6b_ref": {
        "is": {"net_usd": 458.03, "profit_factor": 1.298, "pos_weeks_pct": 35.7,
               "zero_weeks_pct": 16.9, "max_dd_pct": 36.7, "worst_week": -19.97,
               "max_non_pos_streak": 9},
        "oos": {"net_usd": 2542.77, "profit_factor": 2.254, "pos_weeks_pct": 42.3,
                "zero_weeks_pct": 10.1, "max_dd_pct": 17.2, "worst_week": -46.75,
                "max_non_pos_streak": 11},
        "holdout": {"net_usd": 214.33, "profit_factor": 1.178, "pos_weeks_pct": 35.4,
                    "zero_weeks_pct": 9.6, "max_dd_pct": 30.4, "worst_week": -26.34,
                    "max_non_pos_streak": 16},
        "oos_stress": {"net_usd": 2473.24, "profit_factor": 2.163, "pos_weeks_pct": 42.0,
                       "max_dd_pct": 18.5},
    },
    "R6a_ref": {
        "is": {"net_usd": 478.19, "profit_factor": 1.230, "pos_weeks_pct": 39.2,
               "zero_weeks_pct": 10.2, "max_dd_pct": 38.2},
        "oos": {"net_usd": 3417.08, "profit_factor": 2.253, "pos_weeks_pct": 45.0,
                "zero_weeks_pct": 7.5, "max_dd_pct": 28.7},
        "holdout": {"net_usd": 263.72, "profit_factor": 1.178, "pos_weeks_pct": 37.3,
                    "zero_weeks_pct": 6.7, "max_dd_pct": 28.6},
    },
}  # fmt: skip


# --------------------------------------------------------------------------------------
# Costs
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SymbolCost:
    """Exness cost row. Swap is USD per minimum lot per rollover (negative is a charge)."""

    symbol: str
    spread: float
    slippage: float
    swap_long: float
    swap_short: float
    contract: float
    quote: str = "USD"
    triple_weekday: int = 2
    bucket: str = "usd_fx"
    lot_min: float = 0.01
    lot_step: float = 0.01
    verified: bool = True

    def __post_init__(self):
        if not self.spread > 0 or self.slippage < 0 or not self.contract > 0:
            raise ValueError(f"invalid cost row for {self.symbol}")
        if self.quote not in ("USD", "JPY"):
            raise ValueError(f"unsupported quote currency {self.quote} for {self.symbol}")
        if not 0 <= self.triple_weekday <= 4:
            raise ValueError("triple swap weekday must be Monday..Friday")
        if not (self.lot_min > 0 and self.lot_step > 0):
            raise ValueError("lot sizes must be positive")

    def swap_per_night(self, direction: int) -> float:
        return self.swap_long if direction == 1 else self.swap_short

    def usd_per_price(self, price):
        """USD value of a 1.0 price move on 1.0 lot. JPY-quoted pairs convert at `price`."""
        if self.quote == "USD":
            return self.contract
        return self.contract / price


# Index contract size 1 is inferred from the per-min-lot swap magnitudes; confirm on the
# terminal. AUDUSD has no operator-verified row yet.
DEFAULT_COSTS: dict[str, SymbolCost] = {
    "XAUUSD": SymbolCost("XAUUSD", 0.24, 0.10, -0.4679, 0.0, 100.0, bucket="index_metal"),
    "USDJPY": SymbolCost("USDJPY", 0.012, 0.005, 0.0, -0.0867, 100_000.0, quote="JPY"),
    "EURUSD": SymbolCost("EURUSD", 0.000096, 0.00004, -0.054, 0.0, 100_000.0),
    "AUDUSD": SymbolCost("AUDUSD", 0.00012, 0.00005, 0.0, -0.03, 100_000.0, verified=False),
    "SPXUSD": SymbolCost(
        "SPXUSD", 0.48, 0.20, -0.0152, 0.0, 1.0, triple_weekday=4, bucket="index_metal"
    ),
    "NSXUSD": SymbolCost(
        "NSXUSD", 1.344, 0.56, -0.0593, 0.0, 1.0, triple_weekday=4, bucket="index_metal"
    ),
}


def load_costs(path: str | Path | None = None) -> dict[str, SymbolCost]:
    """Defaults merged with a JSON override `{SYMBOL: {field: value}}`. Overrides are verified."""
    costs = dict(DEFAULT_COSTS)
    if path is None:
        return costs
    payload = json.loads(Path(path).read_text())
    for symbol, fields in payload.items():
        symbol = symbol.upper()
        merged = dict(fields)
        merged.setdefault("verified", True)
        if symbol in costs:
            costs[symbol] = replace(costs[symbol], **merged)
        else:
            costs[symbol] = SymbolCost(symbol=symbol, **merged)
    return costs


@dataclass(frozen=True)
class CostScenario:
    name: str
    spread_mult: float = 1.0
    slip_mult: float = 1.0
    swap_mult: float = 1.0

    def __post_init__(self):
        if min(self.spread_mult, self.slip_mult, self.swap_mult) < 1.0:
            raise ValueError("cost scenario cannot be cheaper than the Exness base")

    def swap(self, value: float) -> float:
        # Stress makes charges larger and credits smaller, never the reverse.
        return value * self.swap_mult if value < 0 else value / self.swap_mult


BASE = CostScenario("base")
STRESS = CostScenario("stress_1p5x_1p3swap", 1.5, 1.5, 1.3)


def swap_nights(entry_ns: int, exit_ns: int, triple_weekday: int) -> int:
    """Weighted rollovers crossed between two UTC instants."""
    d0 = int(entry_ns) // NS_PER_DAY
    d1 = int(exit_ns) // NS_PER_DAY
    if d1 <= d0:
        return 0
    weekdays = (np.arange(d0, d1) + _EPOCH_WEEKDAY) % 7
    return int(np.where(weekdays == triple_weekday, 3, np.where(weekdays < 5, 1, 0)).sum())


# --------------------------------------------------------------------------------------
# Weeks and windows
# --------------------------------------------------------------------------------------


def week_key(ns) -> np.ndarray | int:
    """Day number of the Monday of the trading week. Sunday maps to the following week."""
    days = (np.asarray(ns, dtype=np.int64) + NS_PER_DAY) // NS_PER_DAY
    out = days - (days + _EPOCH_WEEKDAY) % 7
    return int(out) if np.ndim(out) == 0 else out


def window_weeks(start: pd.Timestamp, end: pd.Timestamp) -> np.ndarray:
    """Week keys whose Monday..Friday days intersect [start, end)."""
    first = _ns(start) // NS_PER_DAY
    last = (_ns(end) - 1) // NS_PER_DAY
    days = np.arange(first, last + 1)
    days = days[(days + _EPOCH_WEEKDAY) % 7 < 5]
    return np.unique(days - (days + _EPOCH_WEEKDAY) % 7)


def split_bounds(
    split: str, overrides: Mapping[str, tuple[str, str]] | None = None
) -> tuple[pd.Timestamp, pd.Timestamp]:
    table = dict(SPLITS)
    if overrides:
        table.update(overrides)
    if split not in table:
        raise ValueError(f"unknown split {split}")
    start, end = table[split]
    lo, hi = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    if hi <= lo:
        raise ValueError(f"split {split} is empty")
    return lo, hi


def _ns(stamp) -> int:
    stamp = pd.Timestamp(stamp)
    if stamp.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware UTC")
    return int(stamp.tz_convert("UTC").as_unit("ns").value)


# --------------------------------------------------------------------------------------
# Bars and indicators
# --------------------------------------------------------------------------------------


def _utc_ns_index(index: pd.Index) -> pd.DatetimeIndex:
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None:
        raise ValueError("bars need a timezone-aware DatetimeIndex")
    return index.tz_convert("UTC").as_unit("ns")


def resample_ohlc(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    frame = m1[["open", "high", "low", "close"]]
    out = frame.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    return out.dropna()


def wilder(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def true_range(frame: pd.DataFrame) -> pd.Series:
    prior = frame.close.shift()
    return pd.concat(
        [frame.high - frame.low, (frame.high - prior).abs(), (frame.low - prior).abs()], axis=1
    ).max(axis=1)


def adx(frame: pd.DataFrame, n: int = 14) -> pd.Series:
    up = frame.high.diff()
    down = -frame.low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=frame.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=frame.index)
    atr_w = wilder(true_range(frame), n)
    plus_di = 100.0 * wilder(plus_dm, n) / atr_w
    minus_di = 100.0 * wilder(minus_dm, n) / atr_w
    total = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / total
    return wilder(dx.fillna(0.0), n)


def h4_features(m1: pd.DataFrame) -> pd.DataFrame:
    """Closed-bar H4 features with the last completed D1 context aligned at each H4 close."""
    h4 = resample_ohlc(m1, "240min")
    d1 = resample_ohlc(m1, "1D")
    out = h4.copy()
    out["atr"] = wilder(true_range(h4), 14)
    out["adx"] = adx(h4, 14)
    atr_pct = out.atr / out.close
    median = atr_pct.rolling(VOL_LOOKBACK_H4, min_periods=VOL_MIN_PERIODS).median()
    out["vol_scalar"] = (median / atr_pct).clip(lower=0.25, upper=1.0).fillna(1.0)
    ema_fast = d1.close.ewm(span=20, adjust=False, min_periods=20).mean()
    ema_slow = d1.close.ewm(span=50, adjust=False, min_periods=50).mean()
    d1_trend = np.where(ema_fast > ema_slow, 1, np.where(ema_fast < ema_slow, -1, 0))
    d1_trend = np.where(ema_slow.isna(), 0, d1_trend)
    d1_adx = adx(d1, 14).to_numpy(float)
    h4_close = _utc_ns_index(h4.index).asi8 + H4_NS
    d1_close = _utc_ns_index(d1.index).asi8 + NS_PER_DAY
    pos = np.searchsorted(d1_close, h4_close, side="right") - 1
    valid = pos >= 0
    safe = np.where(valid, pos, 0)
    out["d1_trend"] = np.where(valid, d1_trend[safe], 0).astype(int)
    out["d1_adx"] = np.where(valid, d1_adx[safe], np.nan)
    out["close_ns"] = h4_close
    return out


# --------------------------------------------------------------------------------------
# Rules and exits
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TrendRule:
    """R6 entry: D1 EMA20/50 direction, H4 ADX floor, H4 close beyond prior Donchian."""

    donchian: int = 12
    adx_min: float = 20.0


@dataclass(frozen=True)
class RevertRule:
    """Bollinger re-entry fade, armed only when the last completed D1 ADX is below a ceiling."""

    adx_max: float = 20.0
    bb_n: int = 20
    bb_k: float = 2.0
    min_reward_r: float = 0.5


@dataclass(frozen=True)
class ExitPlan:
    sl_atr: float = 2.0
    tp_atr: float | None = 5.0
    be_r: float | None = 1.5
    partial_r: float | None = None
    partial_frac: float = 0.5
    trail_atr: float | None = None
    max_hold_h: float | None = None

    def __post_init__(self):
        if not self.sl_atr > 0:
            raise ValueError("stop multiple must be positive")
        if not 0 < self.partial_frac < 1:
            raise ValueError("partial fraction must be inside (0, 1)")


R6_PLAN = ExitPlan(sl_atr=2.0, tp_atr=5.0, be_r=1.5)


def signal_table(features: pd.DataFrame, rule: TrendRule | RevertRule) -> pd.DataFrame:
    """Signals at H4 close. `time_ns` is when the bar is closed and tradable."""
    close, high, low = features.close, features.high, features.low
    atr = features.atr
    target = pd.Series(np.nan, index=features.index)
    if isinstance(rule, TrendRule):
        prior_hi = high.shift(1).rolling(rule.donchian).max()
        prior_lo = low.shift(1).rolling(rule.donchian).min()
        strong = features.adx >= rule.adx_min
        buy = (close > prior_hi) & strong & (features.d1_trend == 1)
        sell = (close < prior_lo) & strong & (features.d1_trend == -1)
    elif isinstance(rule, RevertRule):
        mid = close.rolling(rule.bb_n).mean()
        width = rule.bb_k * close.rolling(rule.bb_n).std(ddof=0)
        lower, upper = mid - width, mid + width
        ranging = features.d1_adx < rule.adx_max
        buy = ranging & (close.shift(1) < lower.shift(1)) & (close > lower) & (close < mid)
        sell = ranging & (close.shift(1) > upper.shift(1)) & (close < upper) & (close > mid)
        target = mid
    else:
        raise TypeError(f"unsupported rule {rule!r}")
    direction = np.where(buy, 1, np.where(sell, -1, 0))
    ok = (direction != 0) & np.isfinite(atr.to_numpy(float)) & (atr.to_numpy(float) > 0)
    return pd.DataFrame(
        {
            "time_ns": features.close_ns.to_numpy(np.int64)[ok],
            "direction": direction[ok].astype(int),
            "atr": atr.to_numpy(float)[ok],
            "target_price": target.to_numpy(float)[ok],
            "vol_scalar": features.vol_scalar.to_numpy(float)[ok],
        }
    )


@dataclass
class Market:
    symbol: str
    times: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    features: pd.DataFrame
    _signals: dict = field(default_factory=dict, repr=False)

    @property
    def h4_close_ns(self) -> np.ndarray:
        return self.features.close_ns.to_numpy(np.int64)

    def signals(self, rule) -> pd.DataFrame:
        if rule not in self._signals:
            self._signals[rule] = signal_table(self.features, rule)
        return self._signals[rule]


def prepare_market(symbol: str, m1: pd.DataFrame) -> Market:
    index = _utc_ns_index(m1.index)
    frame = m1.set_axis(index)
    if not index.is_monotonic_increasing or index.has_duplicates:
        frame = frame[~frame.index.duplicated(keep="last")].sort_index()
        index = frame.index
    features = h4_features(frame)
    return Market(
        symbol=symbol,
        times=index.asi8.copy(),
        open=frame.open.to_numpy(float),
        high=frame.high.to_numpy(float),
        low=frame.low.to_numpy(float),
        close=frame.close.to_numpy(float),
        features=features,
    )


@dataclass
class TradeOutcome:
    entry_i: int
    exit_i: int
    direction: int
    entry: float
    exit: float
    stop_dist: float
    target_dist: float
    lots: float
    partial_lots: float
    partial_i: int | None
    partial_usd: float
    final_usd: float
    swap_usd: float
    cost_usd: float
    reason: str
    mae_r: float
    mfe_r: float
    partial_blocked: bool
    mark_ns: np.ndarray
    mark_usd: np.ndarray

    @property
    def net_usd(self) -> float:
        return self.partial_usd + self.final_usd


def _first(mask: np.ndarray) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if hits.size else None


def _floor_lots(value: float, cost: SymbolCost) -> float:
    steps = math.floor(value / cost.lot_step + 1e-9)
    return round(steps * cost.lot_step, 8)


_SCAN_CHUNK = 4096


def _stop_path(mkt, plan, t, u_fav, horizon, risk, entry, direction, bid_off, ask_off):
    """Stop level in profit units for bars [0, horizon). BE and trail act from the next bar."""
    k_part = _first(u_fav[:horizon] >= plan.partial_r * risk) if plan.partial_r else None
    k_be = _first(u_fav[:horizon] >= plan.be_r * risk) if plan.be_r else None
    armed = [k for k in (k_part, k_be) if k is not None]
    k_arm = min(armed) if armed else None
    stop = np.full(horizon, -risk)
    if k_arm is not None and k_arm + 1 < horizon:
        stop[k_arm + 1 :] = 0.0
    if plan.trail_atr is None:
        return stop, k_part, k_arm
    if plan.partial_r is None and plan.be_r is None:
        arm_ns = int(t[0])
    elif k_arm is not None:
        arm_ns = int(t[k_arm])
    else:
        return stop, k_part, k_arm
    h4_close_ns = mkt.h4_close_ns
    j0 = int(np.searchsorted(h4_close_ns, arm_ns, side="right"))
    j1 = int(np.searchsorted(h4_close_ns, int(t[horizon - 1]), side="right"))
    if j1 <= j0:
        return stop, k_part, k_arm
    hc = mkt.features.close.to_numpy(float)[j0:j1]
    ha = mkt.features.atr.to_numpy(float)[j0:j1]
    side = hc + bid_off - entry if direction == 1 else entry - (hc + ask_off)
    cand = side - plan.trail_atr * ha
    ks = np.searchsorted(t[:horizon], h4_close_ns[j0:j1], side="left")
    ok = (ks < horizon) & np.isfinite(cand)
    trail = np.full(horizon, -np.inf)
    np.maximum.at(trail, ks[ok], cand[ok])
    return np.maximum(stop, np.maximum.accumulate(trail)), k_part, k_arm


def simulate_trade(
    mkt: Market,
    cost: SymbolCost,
    scen: CostScenario,
    *,
    entry_i: int,
    end_i: int,
    direction: int,
    stop_dist: float,
    plan: ExitPlan,
    lots: float,
    target_dist: float | None = None,
    target_price: float | None = None,
    min_target_dist: float = 0.0,
    price_basis: str = "mid",
) -> TradeOutcome | None:
    """Vectorized M1 path for one position. Returns None when the target is not reachable."""
    if direction not in (1, -1) or not stop_dist > 0 or end_i < entry_i:
        return None
    spread = cost.spread * scen.spread_mult
    slip = cost.slippage * scen.slip_mult
    if price_basis == "mid":
        bid_off, ask_off = -spread / 2.0, spread / 2.0
    elif price_basis == "bid":
        bid_off, ask_off = 0.0, spread
    else:
        raise ValueError(f"unknown price basis {price_basis}")
    t_all = mkt.times[entry_i : end_i + 1]
    n = len(t_all)
    first_open = float(mkt.open[entry_i])
    entry = first_open + ask_off + slip if direction == 1 else first_open + bid_off - slip
    if target_price is not None and np.isfinite(target_price):
        tgt = direction * (target_price - entry)
        if tgt <= max(min_target_dist, 0.0):
            return None
    elif target_dist is not None and np.isfinite(target_dist):
        tgt = float(target_dist)
    else:
        tgt = math.inf
    risk = float(stop_dist)

    lim = n
    if plan.max_hold_h is not None:
        deadline = t_all[0] + int(plan.max_hold_h * NS_PER_HOUR)
        lim = max(1, min(n, int(np.searchsorted(t_all, deadline, side="left"))))

    # Every exit rule is a causal first hit, so scanning a growing prefix gives the same
    # answer as scanning to the window end without touching millions of later bars.
    horizon = min(lim, _SCAN_CHUNK)
    while True:
        span_end = min(n, horizon + 1)
        sl = slice(entry_i, entry_i + span_end)
        o, h, lo, c = mkt.open[sl], mkt.high[sl], mkt.low[sl], mkt.close[sl]
        t = t_all[:span_end]
        if direction == 1:
            u_open, u_adv = o + bid_off - entry, lo + bid_off - entry
            u_fav, u_close = h + bid_off - entry, c + bid_off - entry
        else:
            u_open, u_adv = entry - (o + ask_off), entry - (h + ask_off)
            u_fav, u_close = entry - (lo + ask_off), entry - (c + ask_off)
        stop, k_part, _ = _stop_path(
            mkt, plan, t, u_fav, horizon, risk, entry, direction, bid_off, ask_off
        )
        gap_stop = u_open[:horizon] <= stop
        gap_tp = u_open[:horizon] >= tgt
        gap_stop[0] = False
        gap_tp[0] = False
        hit_stop = u_adv[:horizon] <= stop
        hit_tp = u_fav[:horizon] >= tgt
        k = _first(gap_stop | gap_tp | hit_stop | hit_tp)
        if k is not None or horizon >= lim:
            break
        horizon = min(lim, horizon * 4)
    if k is not None:
        if gap_stop[k]:
            exit_u, reason = u_open[k] - slip, "SL_GAP"
        elif gap_tp[k]:
            exit_u, reason = tgt, "TP_OPEN"
        elif hit_stop[k]:
            exit_u = stop[k] - slip
            reason = "SL" if stop[k] < 0 else ("BE" if stop[k] == 0 else "TRAIL")
        else:
            exit_u, reason = tgt, "TP"
    elif lim < n:
        k, exit_u, reason = lim, u_open[lim] - slip, "TIME"
    else:
        k, exit_u, reason = n - 1, u_close[n - 1] - slip, "END_OF_WINDOW"

    partial_lots = 0.0
    partial_i = None
    partial_blocked = False
    if plan.partial_r is not None and k_part is not None:
        reached = k_part < k or (k_part == k and reason in ("TP", "TP_OPEN", "END_OF_WINDOW"))
        if reached:
            want = _floor_lots(lots * plan.partial_frac, cost)
            if want >= cost.lot_min and lots - want >= cost.lot_min - 1e-12:
                partial_lots = want
                partial_i = k_part
            else:
                partial_blocked = True
    remaining = round(lots - partial_lots, 8)
    exit_price = entry + direction * exit_u
    swap_rate = scen.swap(cost.swap_per_night(direction))
    swap_final = (
        swap_rate * (remaining / cost.lot_min) * swap_nights(t[0], t[k], cost.triple_weekday)
    )
    final_usd = exit_u * remaining * cost.usd_per_price(exit_price) + swap_final
    partial_usd = 0.0
    swap_partial = 0.0
    if partial_i is not None:
        part_u = plan.partial_r * risk
        part_price = entry + direction * part_u
        swap_partial = (
            swap_rate
            * (partial_lots / cost.lot_min)
            * swap_nights(t[0], t[partial_i], cost.triple_weekday)
        )
        partial_usd = part_u * partial_lots * cost.usd_per_price(part_price) + swap_partial
    market_exit = reason not in ("TP", "TP_OPEN")
    cost_usd = (spread + slip + (slip if market_exit else 0.0)) * lots * cost.usd_per_price(entry)

    # Hourly marks while the position is open across a full hour boundary.
    hours = t[: k + 1] // NS_PER_HOUR
    bars = np.flatnonzero(hours[:-1] != hours[1:])
    open_lots = np.full(bars.size, lots)
    if partial_i is not None:
        open_lots = np.where(bars >= partial_i, remaining, lots)
    mark_ns = (hours[bars] + 1) * NS_PER_HOUR
    mark_usd = u_close[bars] * open_lots * cost.usd_per_price(c[bars])
    # A time exit fills at the open of bar k, so that bar's range was never held.
    span = k if reason == "TIME" else k + 1

    return TradeOutcome(
        entry_i=entry_i,
        exit_i=entry_i + k,
        direction=direction,
        entry=float(entry),
        exit=float(exit_price),
        stop_dist=risk,
        target_dist=float(tgt),
        lots=float(lots),
        partial_lots=float(partial_lots),
        partial_i=None if partial_i is None else entry_i + partial_i,
        partial_usd=float(partial_usd),
        final_usd=float(final_usd),
        swap_usd=float(swap_final + swap_partial),
        cost_usd=float(cost_usd),
        reason=reason,
        mae_r=float(u_adv[:span].min() / risk),
        mfe_r=float(u_fav[:span].max() / risk),
        partial_blocked=partial_blocked,
        mark_ns=mark_ns.astype(np.int64),
        mark_usd=np.asarray(mark_usd, dtype=float),
    )


# --------------------------------------------------------------------------------------
# Portfolio
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sizing:
    """Fixed-fractional risk on realized balance, floored to the lot step."""

    risk_pct: float = 0.02
    vol_target: bool = False
    max_risk_pct: float = MAX_RISK_PCT
    external_scale: float = 1.0

    def __post_init__(self):
        if not 0 < self.risk_pct <= self.max_risk_pct <= MAX_RISK_PCT:
            raise ValueError("risk must be positive and inside the 10% hard cap")


def size_lots(
    equity: float,
    stop_dist: float,
    cost: SymbolCost,
    scen: CostScenario,
    price: float,
    sizing: Sizing,
    vol_scalar: float = 1.0,
) -> float | None:
    if equity <= 0 or not stop_dist > 0 or not np.isfinite(price) or price <= 0:
        return None
    scale = min(max(float(vol_scalar), 0.0), 1.0) if sizing.vol_target else 1.0
    budget = equity * sizing.risk_pct * scale
    per_lot = (stop_dist + cost.slippage * scen.slip_mult) * cost.usd_per_price(price)
    lots = _floor_lots(budget / per_lot, cost)
    if lots >= cost.lot_min:
        return lots
    if per_lot * cost.lot_min <= equity * sizing.max_risk_pct + 1e-9:
        return cost.lot_min
    return None


@dataclass(frozen=True)
class Governor:
    max_concurrent: int | None = None
    max_weekly_losses: int | None = None
    weekly_loss_brake_pct: float | None = None
    bucket_caps: tuple[tuple[str, int], ...] = ()
    one_per_symbol: bool = True


@dataclass(frozen=True)
class Sleeve:
    name: str
    symbol: str
    rule: TrendRule | RevertRule | None
    plan: ExitPlan | None
    carry_plan: ExitPlan | None = None
    priority: int = 0

    @property
    def external(self) -> bool:
        return self.rule is None


@dataclass(frozen=True)
class Variant:
    name: str
    family: str
    role: str
    sleeves: tuple[Sleeve, ...]
    governor: Governor
    sizing: Sizing
    rationale: str = ""
    carry_exempt_long: tuple[str, ...] = ()
    neighbors_of: str | None = None

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(sorted({s.symbol for s in self.sleeves if not s.external}))

    def needs_external(self) -> bool:
        return any(s.external for s in self.sleeves)


def adverse_swap(cost: SymbolCost, direction: int, exempt_long: Sequence[str] = ()) -> bool:
    if direction == 1 and cost.symbol in exempt_long:
        return False
    return cost.swap_per_night(direction) < 0


@dataclass
class PortfolioResult:
    variant: str
    split: str
    scenario: str
    start_ns: int
    end_ns: int
    trades: list[dict]
    event_ns: np.ndarray
    event_usd: np.ndarray
    max_dd_usd: float
    max_dd_realized_usd: float
    ending_equity: float
    skips: dict[str, int]
    start_equity: float = START_EQUITY

    def week_pnl(self) -> pd.Series:
        weeks = window_weeks(
            pd.Timestamp(self.start_ns, tz="UTC"), pd.Timestamp(self.end_ns, tz="UTC")
        )
        totals = pd.Series(0.0, index=weeks)
        if self.event_ns.size:
            keys = week_key(self.event_ns)
            grouped = pd.Series(self.event_usd).groupby(keys).sum()
            grouped = grouped[grouped.index.isin(weeks)]
            totals.loc[grouped.index] += grouped.to_numpy()
        totals.index = pd.to_datetime(totals.index.to_numpy() * NS_PER_DAY, utc=True)
        totals.index.name = "week_monday"
        return totals


def run_portfolio(
    variant: Variant,
    markets: Mapping[str, Market],
    costs: Mapping[str, SymbolCost],
    scen: CostScenario,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    external: pd.DataFrame | None = None,
    price_basis: str = "mid",
    split: str = "",
    start_equity: float = START_EQUITY,
) -> PortfolioResult:
    """Event-ordered portfolio replay. Each window starts flat at `start_equity`."""
    start_ns, end_ns = _ns(start), _ns(end)
    gov = variant.governor
    caps = dict(gov.bucket_caps)
    cands: list[tuple[int, int, int, int]] = []
    tables: dict[int, pd.DataFrame] = {}
    end_index: dict[str, int] = {}
    for s_i, sleeve in enumerate(variant.sleeves):
        if sleeve.external:
            if external is None:
                raise ValueError(f"{variant.name} needs the external 5751 trade list")
            table = external
            times = table.entry_ns.to_numpy(np.int64)
        else:
            mkt = markets[sleeve.symbol]
            table = mkt.signals(sleeve.rule)
            times = table.time_ns.to_numpy(np.int64)
            end_index[sleeve.symbol] = int(np.searchsorted(mkt.times, end_ns, side="left")) - 1
        tables[s_i] = table
        rows = np.flatnonzero((times >= start_ns) & (times < end_ns))
        cands.extend((int(times[r]), sleeve.priority, s_i, int(r)) for r in rows)
    cands.sort()

    balance = start_equity
    heap: list[tuple[int, int, float, float | None]] = []
    seq = 0
    weeks: dict[int, list[float]] = {}
    events: list[tuple[int, float]] = []
    open_pos: list[tuple[int, str, str]] = []
    trades: list[dict] = []
    marks_ns: list[np.ndarray] = []
    marks_usd: list[np.ndarray] = []
    skips: dict[str, int] = {}

    def skip(reason: str) -> None:
        skips[reason] = skips.get(reason, 0) + 1

    def apply_until(limit_ns: int) -> None:
        nonlocal balance
        while heap and heap[0][0] < limit_ns:
            when, _, usd, net = heapq.heappop(heap)
            balance += usd
            state = weeks.get(week_key(when))
            if state is not None:
                state[1] += usd
                if net is not None and net < 0:
                    state[2] += 1

    def push(when: int, usd: float, net: float | None) -> None:
        nonlocal seq
        seq += 1
        heapq.heappush(heap, (when, seq, usd, net))
        events.append((when, usd))

    for when, _, s_i, row in cands:
        sleeve = variant.sleeves[s_i]
        symbol = sleeve.symbol
        cost = costs[symbol]
        open_pos = [p for p in open_pos if p[0] >= when]
        if gov.one_per_symbol and any(p[1] == symbol for p in open_pos):
            skip("busy_symbol")
            continue
        if gov.max_concurrent is not None and len(open_pos) >= gov.max_concurrent:
            skip("concurrency")
            continue
        cap = caps.get(cost.bucket)
        if cap is not None and sum(p[2] == cost.bucket for p in open_pos) >= cap:
            skip("bucket_cap")
            continue
        wk = week_key(when)
        apply_until((wk - 1) * NS_PER_DAY)
        state = weeks.setdefault(wk, [balance, 0.0, 0])
        apply_until(when)
        if gov.max_weekly_losses is not None and state[2] >= gov.max_weekly_losses:
            skip("weekly_losses")
            continue
        if (
            gov.weekly_loss_brake_pct is not None
            and state[1] <= -gov.weekly_loss_brake_pct * state[0]
        ):
            skip("weekly_brake")
            continue
        if balance <= 0:
            skip("ruin")
            continue
        table = tables[s_i]
        if sleeve.external:
            exit_ns = min(int(table.exit_ns.iat[row]), end_ns - 1)
            net = float(table.net_usd.iat[row]) * variant.sizing.external_scale
            push(exit_ns, net, net)
            open_pos.append((exit_ns, symbol, cost.bucket))
            trades.append(
                {
                    "sleeve": sleeve.name,
                    "symbol": symbol,
                    "direction": int(table.direction.iat[row]) if "direction" in table else 0,
                    "entry_time": pd.Timestamp(when, tz="UTC"),
                    "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                    "net_usd": net,
                    "reason": "EXTERNAL",
                }
            )
            continue
        mkt = markets[symbol]
        end_i = end_index[symbol]
        entry_i = int(np.searchsorted(mkt.times, when, side="left"))
        if entry_i > end_i or mkt.times[entry_i] - when > ENTRY_MAX_DELAY_NS:
            skip("no_entry_bar")
            continue
        direction = int(table.direction.iat[row])
        atr = float(table.atr.iat[row])
        plan = sleeve.plan
        if sleeve.carry_plan is not None and adverse_swap(
            cost, direction, variant.carry_exempt_long
        ):
            plan = sleeve.carry_plan
        stop_dist = plan.sl_atr * atr
        lots = size_lots(
            balance,
            stop_dist,
            cost,
            scen,
            float(mkt.open[entry_i]),
            variant.sizing,
            float(table.vol_scalar.iat[row]),
        )
        if lots is None:
            skip("minlot_over_cap")
            continue
        target_price = float(table.target_price.iat[row])
        min_reward = (
            sleeve.rule.min_reward_r * stop_dist if isinstance(sleeve.rule, RevertRule) else 0.0
        )
        out = simulate_trade(
            mkt,
            cost,
            scen,
            entry_i=entry_i,
            end_i=end_i,
            direction=direction,
            stop_dist=stop_dist,
            plan=plan,
            lots=lots,
            target_dist=None if plan.tp_atr is None else plan.tp_atr * atr,
            target_price=target_price if np.isfinite(target_price) else None,
            min_target_dist=min_reward,
            price_basis=price_basis,
        )
        if out is None:
            skip("target_unreachable")
            continue
        exit_ns = int(mkt.times[out.exit_i])
        if out.partial_i is not None:
            push(int(mkt.times[out.partial_i]), out.partial_usd, None)
        push(exit_ns, out.final_usd, out.net_usd)
        if out.partial_blocked:
            skip("partial_blocked_minlot")
        open_pos.append((exit_ns, symbol, cost.bucket))
        marks_ns.append(out.mark_ns)
        marks_usd.append(out.mark_usd)
        trades.append(
            {
                "sleeve": sleeve.name,
                "symbol": symbol,
                "direction": direction,
                "entry_time": pd.Timestamp(int(mkt.times[out.entry_i]), tz="UTC"),
                "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                "entry": out.entry,
                "exit": out.exit,
                "stop_dist": out.stop_dist,
                "target_dist": out.target_dist,
                "lots": out.lots,
                "partial_lots": out.partial_lots,
                "partial_time": None
                if out.partial_i is None
                else pd.Timestamp(int(mkt.times[out.partial_i]), tz="UTC"),
                "partial_usd": out.partial_usd,
                "final_usd": out.final_usd,
                "swap_usd": out.swap_usd,
                "cost_usd": out.cost_usd,
                "net_usd": out.net_usd,
                "reason": out.reason,
                "r_multiple": out.net_usd
                / (out.stop_dist * out.lots * cost.usd_per_price(out.entry)),
                "mae_r": out.mae_r,
                "mfe_r": out.mfe_r,
                "carry_plan": plan is sleeve.carry_plan and plan is not sleeve.plan,
            }
        )
    apply_until(np.iinfo(np.int64).max)

    if events:
        ev = np.array(events, dtype=[("t", np.int64), ("usd", float)])
        ev.sort(order="t", kind="stable")
        ev_ns, ev_usd = ev["t"], ev["usd"]
    else:
        ev_ns, ev_usd = np.zeros(0, np.int64), np.zeros(0)
    max_dd, max_dd_realized = _drawdowns(start_equity, ev_ns, ev_usd, marks_ns, marks_usd)
    return PortfolioResult(
        variant=variant.name,
        split=split,
        scenario=scen.name,
        start_ns=start_ns,
        end_ns=end_ns,
        trades=trades,
        event_ns=ev_ns,
        event_usd=ev_usd,
        max_dd_usd=max_dd,
        max_dd_realized_usd=max_dd_realized,
        ending_equity=start_equity + float(ev_usd.sum()),
        skips=skips,
        start_equity=start_equity,
    )


def _max_drawdown(curve: np.ndarray, start_equity: float) -> float:
    if curve.size == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[start_equity], curve]))
    return float(max(0.0, (peak[1:] - curve).max()))


def _drawdowns(start_equity, ev_ns, ev_usd, marks_ns, marks_usd) -> tuple[float, float]:
    realized = start_equity + np.cumsum(ev_usd)
    dd_realized = _max_drawdown(realized, start_equity)
    hour_keys = [(ev_ns // NS_PER_HOUR + 1) * NS_PER_HOUR] if ev_ns.size else []
    all_marks = np.concatenate(marks_ns) if marks_ns else np.zeros(0, np.int64)
    all_usd = np.concatenate(marks_usd) if marks_usd else np.zeros(0)
    keys = (
        np.unique(np.concatenate([all_marks, *hour_keys]))
        if (all_marks.size or hour_keys)
        else np.zeros(0, np.int64)
    )
    if keys.size == 0:
        return dd_realized, dd_realized
    unreal = np.zeros(keys.size)
    if all_marks.size:
        np.add.at(unreal, np.searchsorted(keys, all_marks), all_usd)
    upto = np.searchsorted(ev_ns, keys, side="left")
    cum = np.concatenate([[0.0], np.cumsum(ev_usd)])
    curve = start_equity + cum[upto] + unreal
    return max(_max_drawdown(curve, start_equity), dd_realized), dd_realized


# --------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class WeeklyMetrics:
    weeks: int
    pos_weeks_pct: float
    neg_weeks_pct: float
    zero_weeks_pct: float
    active_pos_weeks_pct: float | None
    worst_week: float
    best_week: float
    mean_week: float
    max_non_pos_streak: int
    weekly_sharpe: float | None
    profit_factor: float | None
    max_dd_pct: float
    max_dd_realized_pct: float
    net_usd: float
    trades: int
    win_rate: float | None

    def as_dict(self) -> dict:
        return asdict(self)


def profit_factor(nets: Sequence[float]) -> float | None:
    losses = -sum(v for v in nets if v < 0)
    if not len(nets) or losses == 0:
        return None
    return sum(v for v in nets if v > 0) / losses


def max_non_positive_streak(values: Sequence[float], eps: float = ZERO_WEEK_EPS) -> int:
    best = run = 0
    for value in values:
        run = run + 1 if value <= eps else 0
        best = max(best, run)
    return best


def weekly_metrics(
    week_pnl: pd.Series,
    trade_nets: Sequence[float],
    *,
    max_dd_usd: float = 0.0,
    max_dd_realized_usd: float = 0.0,
    start_equity: float = START_EQUITY,
) -> WeeklyMetrics:
    values = np.asarray(week_pnl, dtype=float)
    weeks = int(values.size)
    pos = int((values > ZERO_WEEK_EPS).sum())
    neg = int((values < -ZERO_WEEK_EPS).sum())
    zero = weeks - pos - neg
    std = float(values.std(ddof=1)) if weeks > 1 else 0.0
    nets = [float(v) for v in trade_nets]

    def pct(count: int) -> float:
        return 100.0 * count / weeks if weeks else 0.0

    return WeeklyMetrics(
        weeks=weeks,
        pos_weeks_pct=pct(pos),
        neg_weeks_pct=pct(neg),
        zero_weeks_pct=pct(zero),
        active_pos_weeks_pct=(100.0 * pos / (pos + neg)) if (pos + neg) else None,
        worst_week=float(values.min()) if weeks else 0.0,
        best_week=float(values.max()) if weeks else 0.0,
        mean_week=float(values.mean()) if weeks else 0.0,
        max_non_pos_streak=max_non_positive_streak(values),
        weekly_sharpe=(float(values.mean()) / std * math.sqrt(52.0)) if std > 0 else None,
        profit_factor=profit_factor(nets),
        max_dd_pct=100.0 * max_dd_usd / start_equity,
        max_dd_realized_pct=100.0 * max_dd_realized_usd / start_equity,
        net_usd=float(sum(nets)),
        trades=len(nets),
        win_rate=(sum(v > 0 for v in nets) / len(nets)) if nets else None,
    )


def metrics_for(result: PortfolioResult) -> WeeklyMetrics:
    return weekly_metrics(
        result.week_pnl(),
        [t["net_usd"] for t in result.trades],
        max_dd_usd=result.max_dd_usd,
        max_dd_realized_usd=result.max_dd_realized_usd,
        start_equity=result.start_equity,
    )


# --------------------------------------------------------------------------------------
# Challenger catalog (preregistered; neighbors only feed the robustness ring)
# --------------------------------------------------------------------------------------

R6_SYMBOLS = ("XAUUSD", "USDJPY", "EURUSD", "SPXUSD")
EXTENSION_SYMBOLS = ("AUDUSD", "NSXUSD")
REVERT_SYMBOLS = ("EURUSD", "AUDUSD", "USDJPY")
EQUITY_DRIFT_LONG = ("SPXUSD", "NSXUSD")
R6_TREND = TrendRule()
R6B_GOVERNOR = Governor(max_concurrent=2, max_weekly_losses=2)


def _trend_sleeves(
    symbols: Sequence[str],
    plan: ExitPlan,
    *,
    use_5751: bool,
    carry_plan: ExitPlan | None = None,
    xau_rule_based: bool = False,
) -> tuple[Sleeve, ...]:
    out = []
    for symbol in symbols:
        if symbol == "XAUUSD" and use_5751 and not xau_rule_based:
            out.append(Sleeve("XAUUSD_5751", "XAUUSD", None, None))
        else:
            out.append(Sleeve(f"{symbol}_trend", symbol, R6_TREND, plan, carry_plan))
    return tuple(out)


def _revert_sleeves(rule: RevertRule, plan: ExitPlan) -> tuple[Sleeve, ...]:
    return tuple(Sleeve(f"{s}_revert", s, rule, plan, priority=1) for s in REVERT_SYMBOLS)


def build_variants(
    *, use_5751: bool, risk_pct: float = 0.02, external_scale: float = 1.0
) -> tuple[Variant, ...]:
    sizing = Sizing(risk_pct=risk_pct, external_scale=external_scale)
    vol_sizing = replace(sizing, vol_target=True)
    trend = _trend_sleeves(R6_SYMBOLS, R6_PLAN, use_5751=use_5751)
    variants: list[Variant] = [
        Variant(
            "R6a_ref", "reference", "reference", trend, Governor(), sizing,
            "R6a control: 4-symbol uniform D1/H4 trend, no weekly or concurrency guard.",
        ),
        Variant(
            "R6b_ref", "reference", "reference", trend, R6B_GOVERNOR, sizing,
            "R6b control: R6a plus max 2 weekly losses and max 2 concurrent positions.",
        ),
    ]  # fmt: skip
    if use_5751:
        variants.append(
            Variant(
                "5751_ref", "reference", "reference",
                (Sleeve("XAUUSD_5751", "XAUUSD", None, None),), Governor(), sizing,
                "Live 5751 trade list replayed alone.",
            )
        )  # fmt: skip

    def c1(name, role, partial_r=1.5, trail=2.0, symbols=R6_SYMBOLS, of=None):
        plan = ExitPlan(sl_atr=2.0, tp_atr=5.0, be_r=None, partial_r=partial_r, trail_atr=trail)
        return Variant(
            name, "C1", role, _trend_sleeves(symbols, plan, use_5751=use_5751), R6B_GOVERNOR,
            sizing,
            "Bank half at +R to convert BE scratches into paid weeks; remainder at BE trails "
            "H4 ATR with the 5R cap so the right tail is kept.",
            neighbors_of=of,
        )  # fmt: skip

    variants += [
        c1("C1_partial50_1p5R_trail2atr", "primary"),
        c1("C1n_partial50_1p0R_trail2atr", "neighbor", partial_r=1.0, of="C1_partial50_1p5R_trail2atr"),
        c1("C1n_partial50_2p0R_trail2atr", "neighbor", partial_r=2.0, of="C1_partial50_1p5R_trail2atr"),
        c1("C1n_partial50_1p5R_trail3atr", "neighbor", trail=3.0, of="C1_partial50_1p5R_trail2atr"),
        c1("C1x_partial50_1p5R_trail2atr_ext6", "extension", symbols=R6_SYMBOLS + EXTENSION_SYMBOLS),
    ]  # fmt: skip

    def c2(name, role, hold_h=48.0, of=None):
        carry = replace(R6_PLAN, max_hold_h=hold_h)
        sleeves = _trend_sleeves(
            R6_SYMBOLS + ("AUDUSD",),
            R6_PLAN,
            use_5751=use_5751,
            carry_plan=carry,
            xau_rule_based=True,
        )
        return Variant(
            name, "C2", role, sleeves, R6B_GOVERNOR, sizing,
            "Hold only the carry-neutral side; a side that pays swap (XAU long, USDJPY short, "
            "EURUSD long) is time-capped so a multi-week trend cannot bleed rollover. Index "
            "longs are exempt: the equity premium exceeds the financing charge.",
            carry_exempt_long=EQUITY_DRIFT_LONG, neighbors_of=of,
        )  # fmt: skip

    variants += [
        c2("C2_carry_hold48h", "primary"),
        c2("C2n_carry_hold24h", "neighbor", hold_h=24.0, of="C2_carry_hold48h"),
        c2("C2n_carry_hold96h", "neighbor", hold_h=96.0, of="C2_carry_hold48h"),
    ]

    revert_plan = ExitPlan(sl_atr=1.5, tp_atr=None, be_r=None, max_hold_h=24.0)

    def c3(name, role, adx_max=20.0, bb_k=2.0, of=None):
        rule = RevertRule(adx_max=adx_max, bb_k=bb_k)
        return Variant(
            name, "C3", role, trend + _revert_sleeves(rule, revert_plan), R6B_GOVERNOR, sizing,
            "Trend sleeves idle in ranging weeks; an H4 Bollinger re-entry fade on FX majors, "
            "armed only when D1 ADX is low, earns the mean-reversion premium in those weeks. "
            "FX H4 friction is under 10% of ATR, unlike the failed M15/H1 XAU fades.",
            neighbors_of=of,
        )  # fmt: skip

    variants += [
        c3("C3_trend_fxrevert_adx20", "primary"),
        c3("C3n_trend_fxrevert_adx18", "neighbor", adx_max=18.0, of="C3_trend_fxrevert_adx20"),
        c3("C3n_trend_fxrevert_adx22", "neighbor", adx_max=22.0, of="C3_trend_fxrevert_adx20"),
        c3("C3n_trend_fxrevert_bb2p5", "neighbor", bb_k=2.5, of="C3_trend_fxrevert_adx20"),
    ]  # fmt: skip

    def c4(name, role, brake=0.04, vol=True, of=None):
        gov = Governor(
            max_weekly_losses=2,
            weekly_loss_brake_pct=brake,
            bucket_caps=(("usd_fx", 1), ("index_metal", 1)),
        )
        sleeves = _trend_sleeves(R6_SYMBOLS + EXTENSION_SYMBOLS, R6_PLAN, use_5751=use_5751)
        return Variant(
            name, "C4", role, sleeves, gov, vol_sizing if vol else sizing,
            "Equal-R sizing de-risked when a sleeve's ATR% is above its 1-year median; a soft "
            "weekly brake stops entries after 2 losses or -X% of week-start equity; at most "
            "one USD-FX and one index/metal position so correlated USD moves cannot stack.",
            neighbors_of=of,
        )  # fmt: skip

    variants += [
        c4("C4_rp_volt_brake4_corr", "primary"),
        c4("C4n_rp_volt_brake3_corr", "neighbor", brake=0.03, of="C4_rp_volt_brake4_corr"),
        c4("C4n_rp_volt_brake6_corr", "neighbor", brake=0.06, of="C4_rp_volt_brake4_corr"),
        c4("C4n_rp_novolt_brake4_corr", "neighbor", vol=False, of="C4_rp_volt_brake4_corr"),
    ]  # fmt: skip
    names = [v.name for v in variants]
    if len(names) != len(set(names)):
        raise ValueError("duplicate variant names")
    return tuple(variants)


# --------------------------------------------------------------------------------------
# Gates, verdicts, root causes
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GateThresholds:
    is_min_pf: float = 1.10
    holdout_min_pf: float = 1.05
    holdout_max_dd_pct: float = 40.0
    holdout_pos_weeks_tolerance_pp: float = 3.0
    stress_min_pf: float = 1.0
    swap_drag_share: float = 0.30
    friction_share: float = 0.35
    low_activity_zero_weeks_pct: float = 30.0
    minlot_skip_share: float = 0.20


GATES = GateThresholds()

ROOT_CAUSES = {
    "IS_FAIL": "In-sample net <= 0 or PF below floor; no edge where it was designed.",
    "HOLDOUT_FAIL": "2011-2014 holdout loses or PF/MDD outside bounds; edge is regime-bound.",
    "HOLDOUT_WEEKS_DECAY": "Holdout +Wks% falls more than tolerance below the R6b control.",
    "COST_STRESS_FAIL": "OOS fails at 1.5x spread/slip and 1.3x swap.",
    "PARAMETER_FRAGILE": "Majority of preregistered neighbors lose in-sample.",
    "NO_WEEKLY_EDGE": "OOS +Wks% does not beat the R6b control.",
    "DRAWDOWN_BREACH": "OOS MDD worse than the R6b control.",
    "DRY_SPELL": "OOS max non-positive week streak longer than the R6b control.",
    "SWAP_DRAG": "Swap consumes a large share of gross profit.",
    "FRICTION_DOMINATED": "Spread/slippage consume a large share of gross profit.",
    "LOW_ACTIVITY": "Too many zero weeks; the sleeve sits idle.",
    "MINLOT_GRANULARITY": "400 USD equity cannot size many signals inside the 10% cap.",
    "DATA_ABSENT": "Required symbol data missing; not measured.",
}


def _beats(c: WeeklyMetrics, ref: Mapping[str, float]) -> dict[str, bool]:
    return {
        "pos_weeks": c.pos_weeks_pct > float(ref["pos_weeks_pct"]),
        "max_dd": c.max_dd_pct <= float(ref["max_dd_pct"]),
        "dry": c.max_non_pos_streak <= int(ref.get("max_non_pos_streak", 10**9)),
    }


def challenger_verdict(
    name: str,
    metrics: Mapping[str, WeeklyMetrics],
    stress_oos: WeeklyMetrics,
    reference: Mapping[str, WeeklyMetrics],
    neighbors_is: Sequence[WeeklyMetrics],
    *,
    verified: Mapping[str, Mapping[str, float]] | None = None,
    diagnostics: Mapping[str, float] | None = None,
    gates: GateThresholds = GATES,
) -> dict:
    """Fail-closed verdict. Beating R6b needs both the engine control and verified numbers."""
    oos, ins, hold = metrics["oos"], metrics["is"], metrics["holdout"]
    ref_oos = reference["oos"]
    engine_beat = _beats(oos, asdict(ref_oos))
    verified_beat = _beats(oos, verified["oos"]) if verified and "oos" in verified else None
    ring_ok = bool(neighbors_is) and 2 * sum(
        n.net_usd > 0 and (n.profit_factor or 0.0) > 1.0 for n in neighbors_is
    ) > len(neighbors_is)
    checks = {
        "oos_pos_weeks_beats_r6b": engine_beat["pos_weeks"]
        and (verified_beat is None or verified_beat["pos_weeks"]),
        "oos_mdd_not_worse": engine_beat["max_dd"]
        and (verified_beat is None or verified_beat["max_dd"]),
        "oos_dry_not_worse": engine_beat["dry"] and (verified_beat is None or verified_beat["dry"]),
        "is_positive": ins.net_usd > 0 and (ins.profit_factor or 0.0) >= gates.is_min_pf,
        "holdout_positive": hold.net_usd > 0
        and (hold.profit_factor or 0.0) >= gates.holdout_min_pf
        and hold.max_dd_pct <= gates.holdout_max_dd_pct,
        "holdout_pos_weeks_floor": hold.pos_weeks_pct
        >= reference["holdout"].pos_weeks_pct - gates.holdout_pos_weeks_tolerance_pp,
        "oos_stress_positive": stress_oos.net_usd > 0
        and (stress_oos.profit_factor or 0.0) >= gates.stress_min_pf,
        "neighbor_ring": ring_ok,
    }
    robust = all(
        checks[k]
        for k in (
            "is_positive",
            "holdout_positive",
            "holdout_pos_weeks_floor",
            "oos_stress_positive",
            "neighbor_ring",
        )
    )
    beat = (
        checks["oos_pos_weeks_beats_r6b"]
        and checks["oos_mdd_not_worse"]
        and checks["oos_dry_not_worse"]
    )
    if robust and beat:
        verdict = "BEATS_R6B"
    elif robust:
        verdict = "ROBUST_NOT_BETTER"
    else:
        verdict = "FAIL"
    return {
        "candidate": name,
        "verdict": verdict,
        "checks": checks,
        "root_causes": classify_root_causes(checks, oos, diagnostics or {}, gates),
    }


def classify_root_causes(
    checks: Mapping[str, bool],
    oos: WeeklyMetrics,
    diagnostics: Mapping[str, float],
    gates: GateThresholds = GATES,
) -> list[str]:
    mapping = (
        ("is_positive", "IS_FAIL"),
        ("holdout_positive", "HOLDOUT_FAIL"),
        ("holdout_pos_weeks_floor", "HOLDOUT_WEEKS_DECAY"),
        ("oos_stress_positive", "COST_STRESS_FAIL"),
        ("neighbor_ring", "PARAMETER_FRAGILE"),
        ("oos_pos_weeks_beats_r6b", "NO_WEEKLY_EDGE"),
        ("oos_mdd_not_worse", "DRAWDOWN_BREACH"),
        ("oos_dry_not_worse", "DRY_SPELL"),
    )
    causes = [code for key, code in mapping if not checks.get(key, False)]
    gross = float(diagnostics.get("gross_profit_usd", 0.0))
    if gross > 0 and -float(diagnostics.get("swap_usd", 0.0)) > gates.swap_drag_share * gross:
        causes.append("SWAP_DRAG")
    if gross > 0 and float(diagnostics.get("cost_usd", 0.0)) > gates.friction_share * gross:
        causes.append("FRICTION_DOMINATED")
    if oos.zero_weeks_pct > gates.low_activity_zero_weeks_pct:
        causes.append("LOW_ACTIVITY")
    signals = float(diagnostics.get("signals_considered", 0.0))
    if (
        signals > 0
        and float(diagnostics.get("minlot_skips", 0.0)) > gates.minlot_skip_share * signals
    ):
        causes.append("MINLOT_GRANULARITY")
    return causes


def trade_diagnostics(result: PortfolioResult) -> dict[str, float]:
    gross = sum(max(t["net_usd"], 0.0) for t in result.trades)
    skips = result.skips
    considered = len(result.trades) + skips.get("minlot_over_cap", 0)
    return {
        "gross_profit_usd": float(gross),
        "swap_usd": float(sum(t.get("swap_usd", 0.0) or 0.0 for t in result.trades)),
        "cost_usd": float(sum(t.get("cost_usd", 0.0) or 0.0 for t in result.trades)),
        "signals_considered": float(considered),
        "minlot_skips": float(skips.get("minlot_over_cap", 0)),
        "partial_blocked_minlot": float(skips.get("partial_blocked_minlot", 0)),
    }


@dataclass(frozen=True)
class RootCauseRecord:
    timestamp: str
    round_id: str
    candidate: str
    verdict: str
    root_causes: tuple[str, ...]
    evidence: Mapping[str, object]
    next_action: str

    def __post_init__(self):
        unknown = [c for c in self.root_causes if c not in ROOT_CAUSES]
        if unknown:
            raise ValueError(f"unknown root-cause codes: {unknown}")

    def to_markdown(self) -> str:
        causes = ", ".join(self.root_causes) if self.root_causes else "NONE"
        lines = [
            f"### {self.timestamp} | {self.round_id} | {self.candidate} | {self.verdict}",
            "",
            f"- root_causes: {causes}",
        ]
        for code in self.root_causes:
            lines.append(f"  - `{code}`: {ROOT_CAUSES[code]}")
        for key, value in self.evidence.items():
            lines.append(f"- {key}: {_fmt(value)}")
        lines.append(f"- next_action: {self.next_action}")
        payload = json.dumps(asdict(self), sort_keys=True, default=str)
        lines.append(f"- record: `{payload}`")
        return "\n".join(lines) + "\n\n"


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.4g}" if abs(value) < 1000 else f"{value:.2f}"
    return str(value)


ROOT_CAUSE_HEADER = "# ROOT_CAUSE_LOG\n\nAppend-only. One entry per measured candidate verdict.\n\n"


def append_root_cause(path: str | Path, record: RootCauseRecord) -> None:
    """Append one record. Existing bytes are never rewritten."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if not path.exists() or path.stat().st_size == 0:
        prefix = ROOT_CAUSE_HEADER
    else:
        with path.open("rb") as handle:
            handle.seek(-1, 2)
            if handle.read(1) != b"\n":
                prefix = "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(prefix + record.to_markdown())


def next_action_for(verdict: str, causes: Sequence[str]) -> str:
    if verdict == "BEATS_R6B":
        return "Shadow-run beside R6b on demo; no live promotion from research."
    if verdict == "ROBUST_NOT_BETTER":
        return "Keep as diversifier candidate; do not replace R6b."
    if "HOLDOUT_FAIL" in causes or "PARAMETER_FRAGILE" in causes:
        return "Drop; do not retune on holdout."
    return "Drop or redesign the lever named by the root cause; do not retune the same grid."
