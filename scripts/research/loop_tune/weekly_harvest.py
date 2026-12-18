"""Round-15 weekly harvest: F15 session drift + F01 TSMOM sleeves around the live 5751 anchor.

Research fills only. Nothing here sends orders, reads the live 5751 release, or edits a live
config. The best verdict is PROMOTE_TO_SHADOW; live promotion stays BLOCKED.

Fills reuse `weekly_challengers.simulate_trade` on M1 bars: entry at the first M1 open at or
after the signal close (within 60 minutes) plus half spread and slippage, stop-market exits with
slippage, limit targets without slippage, a same-bar stop/target collision resolves to the stop,
and swap per UTC rollover crossed with the symbol's triple weekday. Weeks run Sunday 00:00 UTC
to Sunday 00:00 UTC and weekly PnL is realized cash.

Signal families, with one canonical parameter set on every symbol:

- F15_SESSION_DRIFT (Breedon & Ranaldo 2013): the H1 bar that closes at 12:00 UTC (11:00-12:00),
  Monday to Thursday. Long when D1 EMA20 > EMA50, the D1 5-day return is positive, and that H1
  bar closed above its open; short mirrored. Stop 1.6 H1 ATR(14), target 2.4 H1 ATR(14), 8 h
  maximum hold, hard flat 20:00 UTC. Entry at 12:00 plus 8 h lands on the flat, and the flat is
  before the earliest Exness rollover (21:00 UTC), so session sleeves never pay swap.
- F01_TSMOM (Moskowitz, Ooi & Pedersen 2012): at an H4 close with ADX(14) >= 18, long when the
  D1 20- and 60-day returns are positive and the H4 close crosses above the prior 10-bar
  Donchian high (close[k] > hi[k] and close[k-1] <= hi[k-1]); short mirrored. Stop 1.8 H4 ATR,
  target 3.2 H4 ATR, 72 h maximum hold, break-even from +1.2R.

D1 bars are UTC calendar days, Monday to Friday only, so N-day lookbacks count trading days. A
signal reads the last D1 bar that closed at or before it.

Portfolio conventions:

- Sleeves are independent strategies: one open position per sleeve, and different sleeves may
  hold the same symbol (G0 has no other limit).
- The 5751 anchor is replayed from its trade list as-is. A protected anchor bypasses every guard
  (busy, concurrency, weekly lock, weekly brake) but counts as an open position and its PnL
  counts toward the weekly guard. Anchor trades are not cost-stressed; they are identical in the
  controls and the challengers.
- Fixed min-lot trades every research signal at the symbol's minimum lot and never refuses a
  signal on risk; trades whose min-lot risk exceeds 10% of realized equity are flagged.
- Comp_Step500_Cap8_DD12 sizes research sleeves at min lot x floor(realized equity / 500),
  clamped to 1..8, halved (floored to the lot step, never below min lot) while realized equity is
  at least 12% below its running peak.
- `max_dd_pct` is relative to the window's start equity (weekly-challenger parity);
  `max_dd_peak_pct` is relative to the running peak and gates compounding.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

from .weekly_challengers import (
    _EPOCH_WEEKDAY,
    DEFAULT_COSTS,
    ENTRY_MAX_DELAY_NS,
    H4_NS,
    MAX_RISK_PCT,
    NS_PER_DAY,
    NS_PER_HOUR,
    START_EQUITY,
    ZERO_WEEK_EPS,
    CostScenario,
    ExitPlan,
    Market,
    PortfolioResult,
    SymbolCost,
    WeeklyMetrics,
    _drawdowns,
    _floor_lots,
    _fmt,
    _ns,
    _utc_ns_index,
    adverse_swap,
    adx,
    append_root_cause,
    profit_factor,
    resample_ohlc,
    simulate_trade,
    true_range,
    week_key,
    weekly_metrics,
    wilder,
)

ATR_N = 14
# Exness rolls swap at 21:00 UTC in summer and 22:00 UTC in winter.
EARLIEST_ROLLOVER_UTC_H = 21.0
BARS_PER_DAY = {"H1": 24, "H4": 6}
SPLIT_NAMES = ("holdout", "is", "oos")

LIVE4 = ("XAUUSD", "USDJPY", "EURUSD", "SPXUSD")
ISPOS7 = LIVE4 + ("GBPUSD", "AUDUSD", "NSXUSD", "WTIUSD")
UNIVERSES: dict[str, tuple[str, ...]] = {"Live4": LIVE4, "ISPos7": ISPOS7}

# Box-verified Round 10-14 numbers (fixed min-lot, live Exness specs, 400 USD per split).
VERIFIED_HARVEST: dict[str, dict[str, dict[str, float]]] = {
    "A0_5751_Anchor": {
        "is": {"net_usd": 347.0, "pos_weeks_pct": 9.9},
        "oos": {"net_usd": 3094.0, "pos_weeks_pct": 17.3},
        "holdout": {"net_usd": 150.0, "pos_weeks_pct": 11.5},
        "years_positive": {"positive": 11, "total": 16},
    },
    "P2_Live4_G0": {
        "is": {"pos_weeks_pct": 49.4, "zero_weeks_pct": 0.3, "net_usd": 1023.4, "max_dd_pct": 23.7,
               "max_non_pos_streak": 7},
        "oos": {"pos_weeks_pct": 53.7, "zero_weeks_pct": 1.6, "net_usd": 5438.5, "max_dd_pct": 20.0,
                "max_non_pos_streak": 5},
        "holdout": {"pos_weeks_pct": 45.9, "zero_weeks_pct": 0.0, "net_usd": 846.0,
                    "max_dd_pct": 26.6, "max_non_pos_streak": 10},
        "oos_stress": {"net_usd": 5075.3},
        "compound": {"ending_equity": 37660.8, "max_dd_peak_pct": 23.7},
        "years_positive": {"positive": 15, "total": 16},
    },
    "P1_Live4_G2": {
        "is": {"pos_weeks_pct": 49.0, "net_usd": 771.3, "max_dd_pct": 26.7, "max_non_pos_streak": 9},
        "oos": {"pos_weeks_pct": 55.4, "profit_factor": 2.13, "net_usd": 4439.1, "max_dd_pct": 25.8,
                "max_non_pos_streak": 6},
        "holdout": {"pos_weeks_pct": 50.2, "net_usd": 739.6, "max_dd_pct": 21.5,
                    "max_non_pos_streak": 5},
    },
    "P8_ISPos7_G0": {
        "is": {"pos_weeks_pct": 54.5, "net_usd": 1608.6, "max_dd_pct": 19.4},
        "oos": {"pos_weeks_pct": 56.4, "net_usd": 4755.5, "max_dd_pct": 19.3},
        "holdout": {"pos_weeks_pct": 54.5, "net_usd": 1090.6, "max_dd_pct": 22.4},
        "compound": {"ending_equity": 37728.7, "max_dd_peak_pct": 23.4},
        "years_positive": {"positive": 15, "total": 16},
    },
}  # fmt: skip


# --------------------------------------------------------------------------------------
# Costs
# --------------------------------------------------------------------------------------

# Live-verified Exness rows for the four live symbols. Swap is USD per minimum lot per
# rollover. US500m trades a 0.14 minimum lot at 0.14 USD per index point (contract 1).
HARVEST_COSTS: dict[str, SymbolCost] = {
    "XAUUSD": SymbolCost("XAUUSD", 0.24, 0.10, -0.4725, 0.0, 100.0, bucket="index_metal"),
    "USDJPY": SymbolCost("USDJPY", 0.010, 0.005, 0.0, -0.0987, 100_000.0, quote="JPY"),
    "EURUSD": SymbolCost("EURUSD", 0.00006, 0.00004, -0.058, 0.0, 100_000.0),
    "SPXUSD": SymbolCost(
        "SPXUSD", 0.40, 0.20, -0.2006, 0.0, 1.0, triple_weekday=4, bucket="index_metal",
        lot_min=0.14,
    ),
    # Not operator-verified: pass --costs to pin them before reading P8 or ISPos7 results.
    "GBPUSD": SymbolCost("GBPUSD", 0.00012, 0.00005, -0.04, -0.02, 100_000.0, verified=False),
    "AUDUSD": replace(DEFAULT_COSTS["AUDUSD"], verified=False),
    "NSXUSD": replace(DEFAULT_COSTS["NSXUSD"], verified=False),
    "WTIUSD": SymbolCost(
        "WTIUSD", 0.04, 0.02, -0.08, -0.04, 100.0, triple_weekday=4, bucket="energy",
        verified=False,
    ),
}  # fmt: skip

SYMBOL_CANON = {
    "GOLD": "XAUUSD", "SILVER": "XAGUSD", "US500": "SPXUSD", "SPX500": "SPXUSD",
    "USA500": "SPXUSD", "USTEC": "NSXUSD", "NAS100": "NSXUSD", "US100": "NSXUSD",
    "NDX100": "NSXUSD", "USOIL": "WTIUSD", "XTIUSD": "WTIUSD",
}  # fmt: skip

_COST_ALIASES: dict[str, tuple[str, ...]] = {
    "spread": ("spread_conservative", "sp_conservative", "spread", "sp", "spread_price"),
    "slippage": ("slippage", "slip", "slippage_price"),
    "swap_long": ("swap_long", "swl", "swap_long_usd", "swap_long_usd_per_min_lot"),
    "swap_short": ("swap_short", "sws", "swap_short_usd", "swap_short_usd_per_min_lot"),
    "contract": ("contract", "contract_size", "trade_contract_size"),
    "lot_min": ("lot_min", "vol_min", "volume_min", "min_lot"),
    "lot_step": ("lot_step", "vol_step", "volume_step"),
    "quote": ("quote", "currency_profit", "profit_currency"),
    "bucket": ("bucket",),
    "verified": ("verified",),
    "triple_weekday": ("triple_weekday", "triple", "triple_day"),
}
# MT5 ENUM_DAY_OF_WEEK counts Sunday as 0; the engine counts Monday as 0.
_MT5_TRIPLE_KEYS = ("swap_rollover3days",)
_USD_PER_PT_KEYS = ("usd_per_pt", "usd_per_point", "usd_per_pt_min_lot")
_WEEKDAY_NAMES = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4}
_FLOAT_FIELDS = ("spread", "slippage", "swap_long", "swap_short", "contract", "lot_min", "lot_step")
_KNOWN_COST_KEYS = (
    {name for names in _COST_ALIASES.values() for name in names}
    | set(_MT5_TRIPLE_KEYS)
    | set(_USD_PER_PT_KEYS)
    | {"spread_points", "point"}
)


def canonical_symbol(name: str) -> str:
    """Broker symbol -> research symbol: `US500m` -> SPXUSD, `XAUUSDm` -> XAUUSD."""
    raw = re.sub(r"[^A-Z0-9]", "", str(name).upper())
    known = set(HARVEST_COSTS) | set(DEFAULT_COSTS) | set(SYMBOL_CANON.values())
    candidates = [raw] + ([raw[:-1]] if len(raw) > 4 and raw[-1] in "MC" else [])
    for cand in candidates:
        if cand in SYMBOL_CANON:
            return SYMBOL_CANON[cand]
        if cand in known:
            return cand
    return raw


def _triple_weekday(value, mt5: bool) -> int:
    if isinstance(value, str) and value.strip()[:3].upper() in _WEEKDAY_NAMES:
        return _WEEKDAY_NAMES[value.strip()[:3].upper()]
    day = int(value) - (1 if mt5 else 0)
    if not 0 <= day <= 4:
        raise ValueError(f"triple swap day {value!r} is not Monday..Friday")
    return day


def cost_row_from_spec(
    symbol: str, spec: Mapping, base: SymbolCost | None
) -> tuple[SymbolCost, list[str]]:
    """One cost row from a JSON spec with box or MT5 field names. Returns (row, ignored keys)."""
    lowered = {str(k).strip().lower(): v for k, v in spec.items() if v is not None}
    fields: dict[str, object] = {}
    used: set[str] = set()
    for target, names in _COST_ALIASES.items():
        hit = next((n for n in names if n in lowered), None)
        if hit is not None:
            fields[target] = lowered[hit]
            used.add(hit)
    if "triple_weekday" in fields:
        fields["triple_weekday"] = _triple_weekday(fields["triple_weekday"], mt5=False)
    hit = next((n for n in _MT5_TRIPLE_KEYS if n in lowered), None)
    if hit is not None and "triple_weekday" not in fields:
        fields["triple_weekday"] = _triple_weekday(lowered[hit], mt5=True)
        used.add(hit)
    if "spread" not in fields and {"spread_points", "point"} <= set(lowered):
        fields["spread"] = float(lowered["spread_points"]) * float(lowered["point"])
        used.update({"spread_points", "point"})
    for key in _FLOAT_FIELDS:
        if key in fields:
            fields[key] = float(fields[key])
    hit = next((n for n in _USD_PER_PT_KEYS if n in lowered), None)
    if hit is not None and "contract" not in fields:
        lot_min = float(fields.get("lot_min", base.lot_min if base else 0.01))
        fields["contract"] = float(lowered[hit]) / lot_min
        used.add(hit)
    if "quote" in fields:
        fields["quote"] = str(fields["quote"]).upper()
    if "verified" in fields:
        fields["verified"] = bool(fields["verified"])
    fields.setdefault("verified", True)
    if base is not None:
        row = replace(base, symbol=symbol, **fields)
    else:
        missing = [k for k in ("spread", "contract", "swap_long", "swap_short") if k not in fields]
        if missing:
            raise ValueError(f"cost row for {symbol} is missing {missing}")
        fields.setdefault("slippage", 0.4 * float(fields["spread"]))
        row = SymbolCost(symbol=symbol, **fields)
    ignored = sorted(set(lowered) - used - {"symbol", "name"})
    return row, ignored


def _iter_cost_specs(payload):
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, Mapping) and (item.get("symbol") or item.get("name")):
                yield str(item.get("symbol") or item.get("name")), item
        return
    if not isinstance(payload, Mapping):
        raise ValueError("cost file must be a JSON object or a list of objects")
    for key in ("symbols", "specs", "costs", "instruments"):
        if isinstance(payload.get(key), (Mapping, list)):
            yield from _iter_cost_specs(payload[key])
            return
    for key, value in payload.items():
        if isinstance(value, Mapping):
            yield str(key), value


def load_harvest_costs(
    path: str | Path | None = None,
) -> tuple[dict[str, SymbolCost], dict[str, dict]]:
    """Harvest defaults merged with a JSON spec file. Returns (costs, per-symbol load report)."""
    costs = dict(HARVEST_COSTS)
    report: dict[str, dict] = {}
    if path is None:
        return costs, report
    payload = json.loads(Path(path).read_text())
    for raw, spec in _iter_cost_specs(payload):
        if not {str(k).strip().lower() for k in spec} & _KNOWN_COST_KEYS:
            report.setdefault("_skipped", {"keys": []})["keys"].append(raw)
            continue
        symbol = canonical_symbol(raw)
        row, ignored = cost_row_from_spec(
            symbol, spec, costs.get(symbol) or DEFAULT_COSTS.get(symbol)
        )
        costs[symbol] = row
        report[symbol] = {"source_key": raw, "ignored": ignored}
    return costs, report


# --------------------------------------------------------------------------------------
# Rules, gates, plans
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionDriftRule:
    """F15: trade the direction of one H1 bar per day when D1 trend and weekly drift agree."""

    signal_close_hour: int = 12
    flat_hour: float = 20.0
    weekdays: tuple[int, ...] = (0, 1, 2, 3)
    ema_fast: int = 20
    ema_slow: int = 50
    ret_days: int = 5
    timeframe = "H1"

    def __post_init__(self):
        if not 1 <= self.signal_close_hour < self.flat_hour <= EARLIEST_ROLLOVER_UTC_H:
            raise ValueError("session must flatten after the signal and by 21:00 UTC")
        if not self.weekdays or any(d not in range(5) for d in self.weekdays):
            raise ValueError("session weekdays must be Monday..Friday")
        if not 0 < self.ema_fast < self.ema_slow or self.ret_days < 1:
            raise ValueError("invalid D1 trend lookbacks")


@dataclass(frozen=True)
class TsmomRule:
    """F01: H4 Donchian cross in the direction of the D1 20- and 60-day returns."""

    donchian: int = 10
    adx_min: float = 18.0
    ret_short_days: int = 20
    ret_long_days: int = 60
    timeframe = "H4"

    def __post_init__(self):
        if self.donchian < 2 or not self.adx_min >= 0:
            raise ValueError("invalid TSMOM breakout settings")
        if not 0 < self.ret_short_days < self.ret_long_days:
            raise ValueError("invalid TSMOM return lookbacks")


@dataclass(frozen=True)
class VolRegimeGate:
    """V1: ATR% percentile band on the signal timeframe plus D1 EMA slope in trade direction."""

    lo_pct: float = 0.10
    hi_pct: float = 0.95
    lookback_days: int = 260
    slope_days: int = 5
    slope_ema: int = 50

    def __post_init__(self):
        if not 0.0 <= self.lo_pct < self.hi_pct <= 1.0:
            raise ValueError("percentile band must satisfy 0 <= lo < hi <= 1")
        if self.lookback_days < 20 or self.slope_days < 1 or self.slope_ema < 2:
            raise ValueError("invalid gate lookbacks")


@dataclass(frozen=True)
class XsConfirm:
    """V4: keep longs in the top and shorts in the bottom `frac` of the universe by D1 momentum.

    The score is the 20-day log return over its 60-day daily volatility (scaled to the
    horizon), so FX, metals, energy, and indices rank on one scale.
    """

    lookback_days: int = 20
    vol_days: int = 60
    frac: float = 0.4
    min_universe: int = 3

    def __post_init__(self):
        if self.lookback_days < 2 or self.vol_days < 5 or not 0 < self.frac <= 0.5:
            raise ValueError("invalid cross-sectional settings")
        if self.min_universe < 2:
            raise ValueError("cross-sectional rank needs at least two symbols")


F15_RULE = SessionDriftRule()
LDN_RULE = SessionDriftRule(signal_close_hour=7, flat_hour=11.5)
F01_RULE = TsmomRule()
F15_PLAN = ExitPlan(sl_atr=1.6, tp_atr=2.4, be_r=None, max_hold_h=8.0)
LDN_PLAN = ExitPlan(sl_atr=1.6, tp_atr=2.4, be_r=None, max_hold_h=4.5)
F01_PLAN = ExitPlan(sl_atr=1.8, tp_atr=3.2, be_r=1.2, max_hold_h=72.0)
V1_GATE = VolRegimeGate()
V4_XS = XsConfirm()
V5_CARRY_HOLD_H = 24.0


# --------------------------------------------------------------------------------------
# Markets and features
# --------------------------------------------------------------------------------------


@dataclass
class HarvestMarket(Market):
    """M1 arrays for the fill engine plus H1, H4 (`features`), and weekday D1 bars."""

    h1: pd.DataFrame | None = None
    d1: pd.DataFrame | None = None
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def h4(self) -> pd.DataFrame:
        return self.features


def _bars(frame: pd.DataFrame, rule: str, step_ns: int) -> pd.DataFrame:
    bars = resample_ohlc(frame, rule)
    bars["atr"] = wilder(true_range(bars), ATR_N)
    bars["close_ns"] = _utc_ns_index(bars.index).asi8 + step_ns
    return bars


def daily_bars(m1: pd.DataFrame) -> pd.DataFrame:
    """UTC calendar-day bars, Monday..Friday only, with the close instant in `close_ns`."""
    d1 = resample_ohlc(m1, "1D")
    d1 = d1[d1.index.day_of_week < 5].copy()
    d1["close_ns"] = _utc_ns_index(d1.index).asi8 + NS_PER_DAY
    return d1


def prepare_harvest_market(symbol: str, m1: pd.DataFrame) -> HarvestMarket:
    index = _utc_ns_index(m1.index)
    frame = m1.set_axis(index)
    if not index.is_monotonic_increasing or index.has_duplicates:
        frame = frame[~frame.index.duplicated(keep="last")].sort_index()
        index = frame.index
    return HarvestMarket(
        symbol=symbol,
        times=index.asi8.copy(),
        open=frame.open.to_numpy(float),
        high=frame.high.to_numpy(float),
        low=frame.low.to_numpy(float),
        close=frame.close.to_numpy(float),
        features=_bars(frame, "240min", H4_NS),
        h1=_bars(frame, "60min", NS_PER_HOUR),
        d1=daily_bars(frame),
    )


def last_closed(close_ns: np.ndarray, values, at_ns) -> np.ndarray:
    """Value of the last bar whose close is at or before each instant (NaN before the first)."""
    values = np.asarray(values, dtype=float)
    pos = np.searchsorted(close_ns, np.asarray(at_ns, dtype=np.int64), side="right") - 1
    out = np.full(pos.shape, np.nan)
    ok = pos >= 0
    out[ok] = values[pos[ok]]
    return out


def _d1_return(d1: pd.DataFrame, days: int) -> np.ndarray:
    return (d1.close / d1.close.shift(days) - 1.0).to_numpy(float)


def _d1_ema(d1: pd.DataFrame, span: int) -> pd.Series:
    return d1.close.ewm(span=span, adjust=False, min_periods=span).mean()


# --------------------------------------------------------------------------------------
# Signals
# --------------------------------------------------------------------------------------


def _signal_frame(time_ns, direction, atr, bar_i, flat_ns=None) -> pd.DataFrame:
    n = len(time_ns)
    return pd.DataFrame(
        {
            "time_ns": np.asarray(time_ns, dtype=np.int64),
            "direction": np.asarray(direction, dtype=int),
            "atr": np.asarray(atr, dtype=float),
            "target_price": np.full(n, np.nan),
            "vol_scalar": np.ones(n),
            "bar_i": np.asarray(bar_i, dtype=np.int64),
            "flat_ns": np.full(n, -1, np.int64)
            if flat_ns is None
            else np.asarray(flat_ns, np.int64),
        }
    )


def session_signals(hm: HarvestMarket, rule: SessionDriftRule) -> pd.DataFrame:
    h1 = hm.h1
    close_ns = h1.close_ns.to_numpy(np.int64)
    day = close_ns // NS_PER_DAY
    hour = (close_ns % NS_PER_DAY) // NS_PER_HOUR
    weekday = (day + _EPOCH_WEEKDAY) % 7
    on_hour = (close_ns % NS_PER_HOUR == 0) & (hour == rule.signal_close_hour)
    rows = np.flatnonzero(on_hour & np.isin(weekday, rule.weekdays))
    t = close_ns[rows]
    d1_ns = hm.d1.close_ns.to_numpy(np.int64)
    fast = last_closed(d1_ns, _d1_ema(hm.d1, rule.ema_fast), t)
    slow = last_closed(d1_ns, _d1_ema(hm.d1, rule.ema_slow), t)
    drift = last_closed(d1_ns, _d1_return(hm.d1, rule.ret_days), t)
    o = h1.open.to_numpy(float)[rows]
    c = h1.close.to_numpy(float)[rows]
    up = (fast > slow) & (drift > 0) & (c > o)
    down = (fast < slow) & (drift < 0) & (c < o)
    direction = np.where(up, 1, np.where(down, -1, 0))
    atr = h1.atr.to_numpy(float)[rows]
    ok = (direction != 0) & np.isfinite(atr) & (atr > 0)
    flat = day[rows] * NS_PER_DAY + int(round(rule.flat_hour * NS_PER_HOUR))
    return _signal_frame(t[ok], direction[ok], atr[ok], rows[ok], flat[ok])


def tsmom_signals(hm: HarvestMarket, rule: TsmomRule) -> pd.DataFrame:
    h4 = hm.h4
    close, high, low = h4.close, h4.high, h4.low
    don_hi = high.shift(1).rolling(rule.donchian).max()
    don_lo = low.shift(1).rolling(rule.donchian).min()
    cross_up = ((close > don_hi) & (close.shift(1) <= don_hi.shift(1))).to_numpy()
    cross_dn = ((close < don_lo) & (close.shift(1) >= don_lo.shift(1))).to_numpy()
    strong = (adx(h4, ATR_N) >= rule.adx_min).to_numpy()
    t = h4.close_ns.to_numpy(np.int64)
    d1_ns = hm.d1.close_ns.to_numpy(np.int64)
    short_ret = last_closed(d1_ns, _d1_return(hm.d1, rule.ret_short_days), t)
    long_ret = last_closed(d1_ns, _d1_return(hm.d1, rule.ret_long_days), t)
    buy = cross_up & strong & (short_ret > 0) & (long_ret > 0)
    sell = cross_dn & strong & (short_ret < 0) & (long_ret < 0)
    direction = np.where(buy, 1, np.where(sell, -1, 0))
    atr = h4.atr.to_numpy(float)
    rows = np.flatnonzero((direction != 0) & np.isfinite(atr) & (atr > 0))
    return _signal_frame(t[rows], direction[rows], atr[rows], rows)


def atr_percentile(hm: HarvestMarket, timeframe: str, lookback_days: int) -> np.ndarray:
    """Trailing percentile (0, 1] of ATR/close on the signal timeframe, NaN during warmup."""
    key = ("atr_pct", timeframe, lookback_days)
    if key not in hm._cache:
        frame = hm.h1 if timeframe == "H1" else hm.h4
        window = lookback_days * BARS_PER_DAY[timeframe]
        ratio = frame.atr / frame.close
        rank = ratio.rolling(window, min_periods=max(ATR_N, window // 6)).rank(pct=True)
        hm._cache[key] = rank.to_numpy(float)
    return hm._cache[key]


def apply_vol_gate(
    hm: HarvestMarket, table: pd.DataFrame, timeframe: str, gate: VolRegimeGate
) -> pd.DataFrame:
    pct = atr_percentile(hm, timeframe, gate.lookback_days)[table.bar_i.to_numpy(np.int64)]
    ema = _d1_ema(hm.d1, gate.slope_ema)
    slope = last_closed(
        hm.d1.close_ns.to_numpy(np.int64),
        (ema - ema.shift(gate.slope_days)).to_numpy(float),
        table.time_ns.to_numpy(np.int64),
    )
    direction = table.direction.to_numpy()
    keep = (pct >= gate.lo_pct) & (pct <= gate.hi_pct) & (np.sign(slope) == direction)
    out = table[keep].copy()
    out["atr_pct_rank"] = pct[keep]
    return out.reset_index(drop=True)


def sleeve_signals(hm: HarvestMarket, rule, gate: VolRegimeGate | None = None) -> pd.DataFrame:
    """Per-market signal table for (rule, gate), cached on the market under that key."""
    key = (rule, gate)
    if key not in hm._signals:
        if gate is not None:
            table = apply_vol_gate(hm, sleeve_signals(hm, rule), rule.timeframe, gate)
        elif isinstance(rule, SessionDriftRule):
            table = session_signals(hm, rule)
        elif isinstance(rule, TsmomRule):
            table = tsmom_signals(hm, rule)
        else:
            raise TypeError(f"unsupported rule {rule!r}")
        hm._signals[key] = table
    return hm._signals[key]


@dataclass(frozen=True)
class XsPanel:
    close_ns: np.ndarray
    long_ok: Mapping[str, np.ndarray]
    short_ok: Mapping[str, np.ndarray]


def xs_score(d1: pd.DataFrame, xs: XsConfirm) -> pd.Series:
    logc = np.log(d1.close)
    vol = logc.diff().rolling(xs.vol_days, min_periods=xs.vol_days).std()
    score = (logc - logc.shift(xs.lookback_days)) / (vol * math.sqrt(xs.lookback_days))
    return pd.Series(score.to_numpy(float), index=d1.close_ns.to_numpy(np.int64))


def build_xs_panel(
    markets: Mapping[str, HarvestMarket], symbols: Sequence[str], xs: XsConfirm
) -> XsPanel:
    """Per-day eligibility. A symbol's last score carries over at most 3 missing days."""
    names = sorted(set(symbols))
    scores = pd.DataFrame({s: xs_score(markets[s].d1, xs) for s in names}).sort_index()
    scores = scores.ffill(limit=3)
    values = scores.to_numpy(float)
    valid = np.isfinite(values)
    count = valid.sum(axis=1)
    k = np.maximum(1, np.floor(xs.frac * count + 0.5))
    enough = count >= xs.min_universe
    desc = scores.rank(axis=1, ascending=False, method="first").to_numpy(float)
    asc = scores.rank(axis=1, ascending=True, method="first").to_numpy(float)
    long_ok, short_ok = {}, {}
    for j, name in enumerate(scores.columns):
        long_ok[name] = enough & valid[:, j] & (desc[:, j] <= k) & (values[:, j] > 0)
        short_ok[name] = enough & valid[:, j] & (asc[:, j] <= k) & (values[:, j] < 0)
    return XsPanel(scores.index.to_numpy(np.int64), long_ok, short_ok)


def apply_xs(table: pd.DataFrame, symbol: str, panel: XsPanel) -> pd.DataFrame:
    if panel.close_ns.size == 0 or table.empty:
        return table.iloc[0:0].reset_index(drop=True)
    t = table.time_ns.to_numpy(np.int64)
    pos = np.searchsorted(panel.close_ns, t, side="right") - 1
    ok = pos >= 0
    safe = np.where(ok, pos, 0)
    direction = table.direction.to_numpy()
    allowed = np.where(direction == 1, panel.long_ok[symbol][safe], panel.short_ok[symbol][safe])
    return table[allowed & ok].reset_index(drop=True)


# --------------------------------------------------------------------------------------
# Lot policies
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LotPolicy:
    name: str
    compounding: bool = False
    step_usd: float = 500.0
    cap_mult: int = 8
    dd_throttle_pct: float = 0.12
    dd_factor: float = 0.5
    scale_anchor: bool = False

    def __post_init__(self):
        if self.step_usd <= 0 or self.cap_mult < 1 or not 0 < self.dd_factor <= 1:
            raise ValueError("invalid lot policy")
        if not 0 < self.dd_throttle_pct < 1:
            raise ValueError("drawdown throttle must be inside (0, 1)")

    def multiplier(self, equity: float, peak: float) -> float:
        if not self.compounding:
            return 1.0
        mult = float(min(self.cap_mult, max(1, math.floor(equity / self.step_usd + 1e-9))))
        if peak > 0 and (peak - equity) / peak >= self.dd_throttle_pct - 1e-12:
            mult *= self.dd_factor
        return mult

    def lots(self, cost: SymbolCost, equity: float, peak: float) -> float:
        want = _floor_lots(cost.lot_min * self.multiplier(equity, peak), cost)
        return max(cost.lot_min, want)


FIXED_MIN_LOT = LotPolicy("FixedMinLot")
COMP_STEP500_CAP8_DD12 = LotPolicy("Comp_Step500_Cap8_DD12", compounding=True)


# --------------------------------------------------------------------------------------
# Guards, sleeves, variants
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HarvestGuard:
    """Entry guard for research sleeves. Weekly figures are realized cash in the trading week."""

    name: str = "G0"
    max_concurrent: int | None = None
    weekly_lock_usd: float | None = None
    weekly_lock_pct: float | None = None
    weekly_brake_pct: float | None = None
    protect_anchor: bool = True

    def __post_init__(self):
        for value in (self.weekly_lock_usd, self.weekly_lock_pct, self.weekly_brake_pct):
            if value is not None and not value > 0:
                raise ValueError("weekly guard thresholds must be positive")
        if self.max_concurrent is not None and self.max_concurrent < 1:
            raise ValueError("max_concurrent must be at least 1")


G0 = HarvestGuard("G0")
G2 = HarvestGuard("G2", max_concurrent=4, weekly_lock_usd=15.0)
G3_SCALED = HarvestGuard(
    "G3_scaled", max_concurrent=4, weekly_lock_pct=0.02, weekly_brake_pct=0.035
)


@dataclass(frozen=True)
class HarvestSleeve:
    name: str
    symbol: str
    family: str
    rule: SessionDriftRule | TsmomRule | None
    plan: ExitPlan | None
    carry_plan: ExitPlan | None = None
    gate: VolRegimeGate | None = None
    xs: XsConfirm | None = None
    priority: int = 2

    @property
    def anchor(self) -> bool:
        return self.rule is None


@dataclass(frozen=True)
class HarvestVariant:
    name: str
    family: str
    role: str
    universe: str
    sleeves: tuple[HarvestSleeve, ...]
    guard: HarvestGuard
    rationale: str = ""
    neighbors_of: str | None = None

    @property
    def symbols(self) -> tuple[str, ...]:
        """Symbols that need M1 data (the anchor replays its own trade list)."""
        return tuple(sorted({s.symbol for s in self.sleeves if not s.anchor}))

    def needs_external(self) -> bool:
        return any(s.anchor for s in self.sleeves)


@dataclass
class HarvestResult(PortfolioResult):
    lot_policy: str = FIXED_MIN_LOT.name
    max_dd_peak_pct: float = 0.0
    flags: dict = field(default_factory=dict)


# --------------------------------------------------------------------------------------
# Portfolio engine
# --------------------------------------------------------------------------------------


def _panel_for(markets, symbols, xs, cache) -> XsPanel:
    key = (tuple(sorted(symbols)), xs)
    if cache is None:
        return build_xs_panel(markets, symbols, xs)
    if key not in cache:
        cache[key] = build_xs_panel(markets, symbols, xs)
    return cache[key]


def variant_tables(
    variant: HarvestVariant,
    markets: Mapping[str, HarvestMarket],
    external: pd.DataFrame | None,
    panel_cache: dict | None = None,
) -> list[pd.DataFrame]:
    """Candidate table per sleeve: anchor trades or gated, cross-section-filtered signals."""
    tables = []
    for sleeve in variant.sleeves:
        if sleeve.anchor:
            if external is None:
                raise ValueError(f"{variant.name} needs the external 5751 trade list")
            tables.append(external)
            continue
        table = sleeve_signals(markets[sleeve.symbol], sleeve.rule, sleeve.gate)
        if sleeve.xs is not None:
            panel = _panel_for(markets, variant.symbols, sleeve.xs, panel_cache)
            table = apply_xs(table, sleeve.symbol, panel)
        tables.append(table)
    return tables


def _marked_curve(start_equity, ev_ns, ev_usd, marks_ns, marks_usd) -> np.ndarray:
    hour_keys = [(ev_ns // NS_PER_HOUR + 1) * NS_PER_HOUR] if ev_ns.size else []
    all_marks = np.concatenate(marks_ns) if marks_ns else np.zeros(0, np.int64)
    all_usd = np.concatenate(marks_usd) if marks_usd else np.zeros(0)
    if not (all_marks.size or hour_keys):
        return np.zeros(0)
    keys = np.unique(np.concatenate([all_marks, *hour_keys]))
    unreal = np.zeros(keys.size)
    if all_marks.size:
        np.add.at(unreal, np.searchsorted(keys, all_marks), all_usd)
    cum = np.concatenate([[0.0], np.cumsum(ev_usd)])
    return start_equity + cum[np.searchsorted(ev_ns, keys, side="left")] + unreal


def peak_drawdown_pct(curve: np.ndarray, start_equity: float) -> float:
    """Largest fall from the running peak, as a percent of that peak."""
    if curve.size == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[start_equity], curve]))[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = np.where(peak > 0, (peak - curve) / peak, 0.0)
    return float(max(0.0, dd.max())) * 100.0


def run_harvest(
    variant: HarvestVariant,
    markets: Mapping[str, HarvestMarket],
    costs: Mapping[str, SymbolCost],
    scen: CostScenario,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    external: pd.DataFrame | None = None,
    lot_policy: LotPolicy = FIXED_MIN_LOT,
    price_basis: str = "mid",
    split: str = "",
    start_equity: float = START_EQUITY,
    external_scale: float = 1.0,
    panel_cache: dict | None = None,
) -> HarvestResult:
    """Event-ordered replay of one variant over [start, end) from `start_equity`."""
    start_ns, end_ns = _ns(start), _ns(end)
    guard = variant.guard
    tables = variant_tables(variant, markets, external, panel_cache)
    cands: list[tuple[int, int, int, int]] = []
    end_index: dict[str, int] = {}
    for s_i, (sleeve, table) in enumerate(zip(variant.sleeves, tables)):
        times = (table.entry_ns if sleeve.anchor else table.time_ns).to_numpy(np.int64)
        if not sleeve.anchor and sleeve.symbol not in end_index:
            mkt = markets[sleeve.symbol]
            end_index[sleeve.symbol] = int(np.searchsorted(mkt.times, end_ns, side="left")) - 1
        rows = np.flatnonzero((times >= start_ns) & (times < end_ns))
        cands.extend((int(times[r]), sleeve.priority, s_i, int(r)) for r in rows)
    cands.sort()

    balance = peak = start_equity
    heap: list[tuple[int, int, float]] = []
    seq = 0
    weeks: dict[int, list[float]] = {}
    events: list[tuple[int, float]] = []
    open_pos: list[tuple[int, int]] = []
    trades: list[dict] = []
    marks_ns: list[np.ndarray] = []
    marks_usd: list[np.ndarray] = []
    skips: dict[str, int] = {}
    flags: dict[str, int] = {"zero_swap_breach": 0, "risk_over_cap": 0, "session_trades": 0}

    def skip(reason: str) -> None:
        skips[reason] = skips.get(reason, 0) + 1

    def apply_until(limit_ns: int) -> None:
        nonlocal balance, peak
        while heap and heap[0][0] < limit_ns:
            when, _, usd = heapq.heappop(heap)
            balance += usd
            peak = max(peak, balance)
            state = weeks.get(week_key(when))
            if state is not None:
                state[1] += usd

    def push(when: int, usd: float) -> None:
        nonlocal seq
        seq += 1
        heapq.heappush(heap, (when, seq, usd))
        events.append((when, usd))

    for when, _, s_i, row in cands:
        sleeve = variant.sleeves[s_i]
        table = tables[s_i]
        protected = sleeve.anchor and guard.protect_anchor
        open_pos = [p for p in open_pos if p[0] >= when]
        if not protected and any(p[1] == s_i for p in open_pos):
            skip("busy_sleeve")
            continue
        if not protected and guard.max_concurrent is not None:
            if len(open_pos) >= guard.max_concurrent:
                skip("concurrency")
                continue
        wk = week_key(when)
        apply_until((wk - 1) * NS_PER_DAY)
        state = weeks.setdefault(wk, [balance, 0.0])
        apply_until(when)
        if balance <= 0:
            skip("ruin")
            continue
        if not protected:
            if guard.weekly_lock_usd is not None and state[1] >= guard.weekly_lock_usd:
                skip("weekly_lock")
                continue
            if guard.weekly_lock_pct is not None and state[1] >= guard.weekly_lock_pct * state[0]:
                skip("weekly_lock")
                continue
            if (
                guard.weekly_brake_pct is not None
                and state[1] <= -guard.weekly_brake_pct * state[0]
            ):
                skip("weekly_brake")
                continue
        mult = lot_policy.multiplier(balance, peak)
        if sleeve.anchor:
            exit_ns = min(int(table.exit_ns.iat[row]), end_ns - 1)
            scale = external_scale * (mult if lot_policy.scale_anchor else 1.0)
            net = float(table.net_usd.iat[row]) * scale
            push(exit_ns, net)
            open_pos.append((exit_ns, s_i))
            trades.append(
                {
                    "sleeve": sleeve.name,
                    "family": sleeve.family,
                    "symbol": sleeve.symbol,
                    "direction": int(table.direction.iat[row]) if "direction" in table else 0,
                    "entry_time": pd.Timestamp(when, tz="UTC"),
                    "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                    "lot_mult": scale,
                    "net_usd": net,
                    "reason": "EXTERNAL",
                }
            )
            continue
        symbol = sleeve.symbol
        mkt = markets[symbol]
        cost = costs[symbol]
        end_i = end_index[symbol]
        entry_i = int(np.searchsorted(mkt.times, when, side="left"))
        if entry_i > end_i or mkt.times[entry_i] - when > ENTRY_MAX_DELAY_NS:
            skip("no_entry_bar")
            continue
        entry_ns = int(mkt.times[entry_i])
        direction = int(table.direction.iat[row])
        atr = float(table.atr.iat[row])
        plan = sleeve.plan
        carry = sleeve.carry_plan is not None and adverse_swap(cost, direction)
        if carry:
            plan = sleeve.carry_plan
        flat_ns = int(table.flat_ns.iat[row])
        session = flat_ns > 0
        if session:
            if entry_ns >= flat_ns:
                skip("session_closed")
                continue
            room_h = (flat_ns - entry_ns) / NS_PER_HOUR
            if plan.max_hold_h is None or plan.max_hold_h > room_h:
                plan = replace(plan, max_hold_h=room_h)
        lots = lot_policy.lots(cost, balance, peak)
        stop_dist = plan.sl_atr * atr
        price = float(mkt.open[entry_i])
        risk_usd = (stop_dist + cost.slippage * scen.slip_mult) * lots * cost.usd_per_price(price)
        if risk_usd > MAX_RISK_PCT * balance + 1e-9:
            flags["risk_over_cap"] += 1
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
            price_basis=price_basis,
        )
        if out is None:
            skip("target_unreachable")
            continue
        exit_ns = int(mkt.times[out.exit_i])
        breach = session and (exit_ns // NS_PER_DAY != entry_ns // NS_PER_DAY or out.swap_usd != 0)
        flags["session_trades"] += int(session)
        flags["zero_swap_breach"] += int(breach)
        if out.partial_i is not None:
            push(int(mkt.times[out.partial_i]), out.partial_usd)
        push(exit_ns, out.final_usd)
        open_pos.append((exit_ns, s_i))
        marks_ns.append(out.mark_ns)
        marks_usd.append(out.mark_usd)
        trades.append(
            {
                "sleeve": sleeve.name,
                "family": sleeve.family,
                "symbol": symbol,
                "direction": direction,
                "entry_time": pd.Timestamp(entry_ns, tz="UTC"),
                "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                "entry": out.entry,
                "exit": out.exit,
                "stop_dist": out.stop_dist,
                "target_dist": out.target_dist,
                "lots": out.lots,
                "lot_mult": mult,
                "swap_usd": out.swap_usd,
                "cost_usd": out.cost_usd,
                "net_usd": out.net_usd,
                "reason": out.reason,
                "r_multiple": out.net_usd
                / (out.stop_dist * out.lots * cost.usd_per_price(out.entry)),
                "mae_r": out.mae_r,
                "mfe_r": out.mfe_r,
                "carry_plan": carry,
                "session_flat": session,
                "zero_swap_breach": breach,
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
    realized = start_equity + np.cumsum(ev_usd)
    marked = _marked_curve(start_equity, ev_ns, ev_usd, marks_ns, marks_usd)
    peak_pct = max(
        peak_drawdown_pct(marked, start_equity), peak_drawdown_pct(realized, start_equity)
    )
    return HarvestResult(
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
        lot_policy=lot_policy.name,
        max_dd_peak_pct=peak_pct,
        flags=flags,
    )


# --------------------------------------------------------------------------------------
# Metrics and yearly table
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HarvestMetrics(WeeklyMetrics):
    max_dd_peak_pct: float = 0.0
    ending_equity: float = START_EQUITY
    return_sharpe: float | None = None
    cagr_pct: float | None = None
    swap_usd: float = 0.0
    cost_usd: float = 0.0
    zero_swap_breaches: int = 0
    session_trades: int = 0
    risk_over_cap: int = 0


def weekly_frame(result: PortfolioResult) -> pd.DataFrame:
    """Weekly realized PnL with the realized equity at each week's Sunday 00:00 UTC start."""
    weeks = result.week_pnl()
    monday_ns = pd.DatetimeIndex(weeks.index).as_unit("ns").asi8
    cum = np.concatenate([[0.0], np.cumsum(result.event_usd)])
    upto = np.searchsorted(result.event_ns, monday_ns - NS_PER_DAY, side="left")
    return pd.DataFrame(
        {
            "week_monday": weeks.index,
            "pnl_usd": weeks.to_numpy(float),
            "start_equity": result.start_equity + cum[upto],
        }
    )


def harvest_metrics(result: HarvestResult) -> HarvestMetrics:
    frame = weekly_frame(result)
    nets = [t["net_usd"] for t in result.trades]
    base = weekly_metrics(
        frame.set_index("week_monday").pnl_usd,
        nets,
        max_dd_usd=result.max_dd_usd,
        max_dd_realized_usd=result.max_dd_realized_usd,
        start_equity=result.start_equity,
    )
    eq = frame.start_equity.to_numpy(float)
    rets = np.where(eq > 0, frame.pnl_usd.to_numpy(float) / np.where(eq > 0, eq, 1.0), np.nan)
    rets = rets[np.isfinite(rets)]
    std = float(rets.std(ddof=1)) if rets.size > 1 else 0.0
    years = (result.end_ns - result.start_ns) / (365.25 * NS_PER_DAY)
    ratio = result.ending_equity / result.start_equity
    return HarvestMetrics(
        **base.as_dict(),
        max_dd_peak_pct=result.max_dd_peak_pct,
        ending_equity=result.ending_equity,
        return_sharpe=float(rets.mean()) / std * math.sqrt(52.0) if std > 0 else None,
        cagr_pct=100.0 * (ratio ** (1.0 / years) - 1.0) if ratio > 0 and years > 0 else None,
        swap_usd=float(sum(t.get("swap_usd") or 0.0 for t in result.trades)),
        cost_usd=float(sum(t.get("cost_usd") or 0.0 for t in result.trades)),
        zero_swap_breaches=int(result.flags.get("zero_swap_breach", 0)),
        session_trades=int(result.flags.get("session_trades", 0)),
        risk_over_cap=int(result.flags.get("risk_over_cap", 0)),
    )


def yearly_table(result: PortfolioResult) -> list[dict]:
    """Calendar-year rows. Net and PF use close time; +Wks% uses the week's Monday."""
    weeks = result.week_pnl()
    week_years = pd.DatetimeIndex(weeks.index).year.to_numpy()
    ev_years = (
        pd.DatetimeIndex(pd.to_datetime(result.event_ns, utc=True)).year.to_numpy()
        if result.event_ns.size
        else np.zeros(0, int)
    )
    exit_years = np.array([t["exit_time"].year for t in result.trades], dtype=int)
    nets = np.array([t["net_usd"] for t in result.trades], dtype=float)
    first = pd.Timestamp(result.start_ns, tz="UTC").year
    last = pd.Timestamp(result.end_ns - 1, tz="UTC").year
    equity = result.start_equity
    rows = []
    for year in range(first, last + 1):
        net = float(result.event_usd[ev_years == year].sum())
        equity += net
        wk = weeks.to_numpy(float)[week_years == year]
        year_nets = nets[exit_years == year].tolist()
        rows.append(
            {
                "year": year,
                "net_usd": net,
                "profit_factor": profit_factor(year_nets),
                "trades": len(year_nets),
                "weeks": int(wk.size),
                "pos_weeks_pct": 100.0 * float((wk > ZERO_WEEK_EPS).mean()) if wk.size else 0.0,
                "ending_equity": equity,
                "positive": net > ZERO_WEEK_EPS,
            }
        )
    return rows


def years_positive(rows: Sequence[Mapping]) -> dict[str, int]:
    return {"positive": int(sum(bool(r["positive"]) for r in rows)), "total": len(rows)}


def harvest_diagnostics(result: HarvestResult) -> dict[str, float]:
    gross = sum(max(t["net_usd"], 0.0) for t in result.trades)
    research = [t for t in result.trades if t.get("reason") != "EXTERNAL"]
    return {
        "gross_profit_usd": float(gross),
        "swap_usd": float(sum(t.get("swap_usd") or 0.0 for t in research)),
        "cost_usd": float(sum(t.get("cost_usd") or 0.0 for t in research)),
        "research_trades": float(len(research)),
        "risk_over_cap": float(result.flags.get("risk_over_cap", 0)),
    }


# --------------------------------------------------------------------------------------
# Preregistered catalog
# --------------------------------------------------------------------------------------


def _tag(value: float) -> str:
    return f"{value:g}".replace(".", "p")


def harvest_sleeves(
    symbols: Sequence[str],
    *,
    use_5751: bool,
    drift: SessionDriftRule | None = F15_RULE,
    drift_plan: ExitPlan = F15_PLAN,
    london: SessionDriftRule | None = None,
    london_plan: ExitPlan = LDN_PLAN,
    tsmom: TsmomRule | None = F01_RULE,
    tsmom_plan: ExitPlan = F01_PLAN,
    carry_plan: ExitPlan | None = None,
    gate: VolRegimeGate | None = None,
    xs: XsConfirm | None = None,
) -> tuple[HarvestSleeve, ...]:
    """Anchor first, then per symbol F01 (priority 1) and session sleeves (priority 2)."""
    out = []
    if use_5751 and "XAUUSD" in symbols:
        out.append(HarvestSleeve("XAUUSD_5751", "XAUUSD", "ANCHOR", None, None, priority=0))
    for s in symbols:
        if tsmom is not None:
            out.append(
                HarvestSleeve(f"{s}_F01", s, "F01", tsmom, tsmom_plan, carry_plan, gate, xs, 1)
            )
        if london is not None:
            out.append(
                HarvestSleeve(f"{s}_F15LDN", s, "F15_LDN", london, london_plan, None, gate, xs)
            )
        if drift is not None:
            out.append(HarvestSleeve(f"{s}_F15", s, "F15", drift, drift_plan, None, gate, xs))
    return tuple(out)


RATIONALE = {
    "P2": "Control: 5751 anchor + F15 and F01 on the four live symbols, no guard.",
    "P1": "Control: P2 sleeves with a 15 USD weekly profit lock and max 4 concurrent; 5751 exempt.",
    "P8": "Control: 5751 anchor + F15 and F01 on the seven IS-positive symbols, no guard.",
    "P8G2": "Control: P8 sleeves with the G2 guard (15 USD weekly lock, max 4 concurrent).",
    "P3": "Control: F15 and F01 on the four live symbols without the 5751 anchor.",
    "A0": "Reference: the live 5751 trade list replayed alone.",
    "V1": (
        "Spread and slippage are fixed in price, so bottom-decile ATR% bars hand most of a 2.4 ATR "
        "target to friction, and top-5% ATR% bars are news shocks where a 1.6-1.8 ATR stop is "
        "noise. Requiring the D1 EMA50 slope to agree drops stale EMA crosses in a turning trend."
    ),
    "V2": (
        "Session drift is an order-flow effect at both the London and the New York opens "
        "(Breedon & Ranaldo 2013). A Frankfurt/London sleeve (signal 07:00, flat 11:30) adds a "
        "second independent draw per day before the NY sleeve starts, and both are flat before "
        "rollover, so every research trade is zero-swap."
    ),
    "V3": (
        "A fixed 15 USD lock is 3.75% of 400 USD but shrinks to noise as equity compounds. Locking "
        "at +2% of week-start equity and braking at -3.5% keeps the banked-week behaviour scale-"
        "free, while the 5751 anchor always trades."
    ),
    "V4": (
        "Absolute TSMOM and session drift both buy USD weakness on every USD pair at once. A "
        "vol-normalised 20-day cross-sectional rank (Moskowitz-Ooi-Pedersen scaling) keeps longs "
        "in the strongest and shorts in the weakest names, so one USD whipsaw cannot hit every "
        "sleeve in the same week."
    ),
    "V5": (
        "Overnight carry is a known, recurring cost. F01 keeps its 72 h hold where the side pays "
        "no swap and harvests within 24 h where it pays swap (Koijen et al. 2018 carry), on top "
        "of the V3 equity-scaled weekly guard and F15."
    ),
}


def build_harvest_variants(
    *, use_5751: bool = True, f15_signal_hour: int = 12
) -> tuple[HarvestVariant, ...]:
    """Every control, challenger, extension, and +/-20% neighbor, in a fixed order."""
    f15 = replace(F15_RULE, signal_close_hour=f15_signal_hour)
    variants: list[HarvestVariant] = []

    def add(name, family, role, universe, guard, rationale, of=None, **sleeve_kw):
        sleeves = harvest_sleeves(UNIVERSES[universe], use_5751=use_5751, **sleeve_kw)
        variants.append(HarvestVariant(name, family, role, universe, sleeves, guard, rationale, of))

    if use_5751:
        variants.append(
            HarvestVariant(
                "A0_5751_Anchor", "CONTROL", "control", "Live4",
                (HarvestSleeve("XAUUSD_5751", "XAUUSD", "ANCHOR", None, None, priority=0),),
                G0, RATIONALE["A0"],
            )
        )  # fmt: skip
    add("P2_Live4_G0", "CONTROL", "control", "Live4", G0, RATIONALE["P2"], drift=f15)
    add("P1_Live4_G2", "CONTROL", "control", "Live4", G2, RATIONALE["P1"], drift=f15)
    add("P8_ISPos7_G0", "CONTROL", "control", "ISPos7", G0, RATIONALE["P8"], drift=f15)
    add("P8_ISPos7_G2", "CONTROL", "control", "ISPos7", G2, RATIONALE["P8G2"], drift=f15)
    if use_5751:
        sleeves = harvest_sleeves(LIVE4, use_5751=False, drift=f15)
        variants.append(
            HarvestVariant(
                "P3_Live4_Standalone", "CONTROL", "control", "Live4", sleeves, G0, RATIONALE["P3"]
            )
        )

    core = "P2_Live4_G0"
    for k in (0.8, 1.2):
        plan = replace(F15_PLAN, sl_atr=F15_PLAN.sl_atr * k, tp_atr=F15_PLAN.tp_atr * k)
        name = f"P2n_f15_sl{_tag(plan.sl_atr)}_tp{_tag(plan.tp_atr)}"
        add(name, "CORE", "neighbor", "Live4", G0, "", core, drift=f15, drift_plan=plan)
    for k in (0.8, 1.2):
        plan = replace(F01_PLAN, sl_atr=F01_PLAN.sl_atr * k, tp_atr=F01_PLAN.tp_atr * k)
        name = f"P2n_f01_sl{_tag(plan.sl_atr)}_tp{_tag(plan.tp_atr)}"
        add(name, "CORE", "neighbor", "Live4", G0, "", core, drift=f15, tsmom_plan=plan)
    for rule in (replace(F01_RULE, adx_min=14.4), replace(F01_RULE, adx_min=21.6)):
        name = f"P2n_f01_adx{_tag(rule.adx_min)}"
        add(name, "CORE", "neighbor", "Live4", G0, "", core, drift=f15, tsmom=rule)
    for rule in (replace(F01_RULE, donchian=8), replace(F01_RULE, donchian=12)):
        name = f"P2n_f01_don{rule.donchian}"
        add(name, "CORE", "neighbor", "Live4", G0, "", core, drift=f15, tsmom=rule)

    def challenger(family, name, guard, neighbors, **kw):
        add(name, family, "primary", "ISPos7", guard, RATIONALE[family], **kw)
        add(f"{name}_Live4", family, "extension", "Live4", guard, RATIONALE[family], **kw)
        for suffix, n_guard, n_kw in neighbors:
            add(f"{family}n_{suffix}", family, "neighbor", "ISPos7", n_guard, "", name, **n_kw)

    g = V1_GATE
    challenger("V1", "V1_VOL_REGIME_GATE", G0, [
        ("lo8", G0, {"drift": f15, "gate": replace(g, lo_pct=0.08)}),
        ("lo12", G0, {"drift": f15, "gate": replace(g, lo_pct=0.12)}),
        ("hi94", G0, {"drift": f15, "gate": replace(g, hi_pct=0.94)}),
        ("hi96", G0, {"drift": f15, "gate": replace(g, hi_pct=0.96)}),
        ("slope4", G0, {"drift": f15, "gate": replace(g, slope_days=4)}),
        ("slope6", G0, {"drift": f15, "gate": replace(g, slope_days=6)}),
    ], drift=f15, gate=g)  # fmt: skip

    v2 = {"drift": f15, "london": LDN_RULE, "tsmom": None}
    challenger("V2", "V2_DUAL_SESSION_ZERO_SWAP", G0, [
        (f"ldn_sl{_tag(1.6 * k)}", G0, {**v2, "london_plan": replace(LDN_PLAN, sl_atr=1.6 * k)})
        for k in (0.8, 1.2)
    ] + [
        (f"ldn_tp{_tag(2.4 * k)}", G0, {**v2, "london_plan": replace(LDN_PLAN, tp_atr=2.4 * k)})
        for k in (0.8, 1.2)
    ], **v2)  # fmt: skip
    add("V2x_DUAL_SESSION_PLUS_TSMOM", "V2", "extension", "ISPos7", G0, RATIONALE["V2"],
        drift=f15, london=LDN_RULE)  # fmt: skip

    challenger("V3", "V3_SCALED_WEEKLY_GUARD", G3_SCALED, [
        ("lock1p6", replace(G3_SCALED, weekly_lock_pct=0.016), {"drift": f15}),
        ("lock2p4", replace(G3_SCALED, weekly_lock_pct=0.024), {"drift": f15}),
        ("brake2p8", replace(G3_SCALED, weekly_brake_pct=0.028), {"drift": f15}),
        ("brake4p2", replace(G3_SCALED, weekly_brake_pct=0.042), {"drift": f15}),
    ], drift=f15)  # fmt: skip
    add("V3x_SCALED_WEEKLY_GUARD_lock3", "V3", "extension", "ISPos7",
        replace(G3_SCALED, name="G3_scaled_lock3", weekly_lock_pct=0.03), RATIONALE["V3"],
        drift=f15)  # fmt: skip

    x = V4_XS
    challenger("V4", "V4_XS_CONFIRM_HARVEST", G0, [
        ("lb16", G0, {"drift": f15, "xs": replace(x, lookback_days=16)}),
        ("lb24", G0, {"drift": f15, "xs": replace(x, lookback_days=24)}),
        ("vol48", G0, {"drift": f15, "xs": replace(x, vol_days=48)}),
        ("vol72", G0, {"drift": f15, "xs": replace(x, vol_days=72)}),
    ], drift=f15, xs=x)  # fmt: skip

    def carry(hours):
        return replace(F01_PLAN, max_hold_h=hours)

    c = carry(V5_CARRY_HOLD_H)
    challenger("V5", "V5_ASYM_CARRY_HARVEST", G3_SCALED, [
        ("carry19p2", G3_SCALED, {"drift": f15, "carry_plan": carry(19.2)}),
        ("carry28p8", G3_SCALED, {"drift": f15, "carry_plan": carry(28.8)}),
        ("lock1p6", replace(G3_SCALED, weekly_lock_pct=0.016), {"drift": f15, "carry_plan": c}),
        ("lock2p4", replace(G3_SCALED, weekly_lock_pct=0.024), {"drift": f15, "carry_plan": c}),
    ], drift=f15, carry_plan=c)  # fmt: skip

    names = [v.name for v in variants]
    if len(names) != len(set(names)):
        raise ValueError("duplicate variant names")
    return tuple(variants)


def catalog_fingerprint(variants: Sequence[HarvestVariant]) -> str:
    """SHA-256 of the preregistered catalog, so a silent grid edit changes the manifest."""
    payload = json.dumps([asdict(v) for v in variants], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


# --------------------------------------------------------------------------------------
# Verdict gate, root causes, parity
# --------------------------------------------------------------------------------------

CONTROL_TAGS = {"P2": "P2_Live4_G0", "P8": "P8_ISPos7_G0"}
VERDICTS = ("PROMOTE_TO_SHADOW", "PARTIAL_BEAT", "ROBUST_NOT_BETTER", "FAIL", "NOT_MEASURED")
ROBUST_CHECKS = (
    "is_positive",
    "oos_positive",
    "holdout_positive",
    "stress_all_positive",
    "neighbor_ring",
    "neighbor_plateau",
    "zero_swap_clean",
)


@dataclass(frozen=True)
class HarvestGates:
    is_min_pf: float = 1.10
    oos_min_pf: float = 1.10
    holdout_min_pf: float = 1.05
    holdout_max_dd_pct: float = 40.0
    stress_min_pf: float = 1.0
    weeks_floor_pp: float = 3.0
    plateau_pp: float = 5.0
    swap_drag_share: float = 0.30
    friction_share: float = 0.35
    low_activity_zero_weeks_pct: float = 10.0


HARVEST_GATES = HarvestGates()

HARVEST_ROOT_CAUSES: dict[str, str] = {
    "IS_FAIL": "In-sample net <= 0 or PF below the floor.",
    "OOS_FAIL": "Out-of-sample net <= 0 or PF below the floor.",
    "HOLDOUT_FAIL": "2011-2014 holdout loses or PF/MDD outside bounds; edge is regime-bound.",
    "COST_STRESS_FAIL": "Net or PF fails at 1.5x spread/slippage and 1.3x swap on a split.",
    "PARAMETER_FRAGILE": "A majority of the +/-20% neighbors lose in IS or OOS.",
    "PARAMETER_CLIFF": "Median +/-20% neighbor OOS +Wks% falls past tolerance below the primary.",
    "NEIGHBORS_ABSENT": "No +/-20% neighbor was measured; stability cannot be shown.",
    "ZERO_SWAP_BREACH": "A session-drift trade crossed a UTC rollover.",
    "SWAP_DRAG": "Swap consumes a large share of gross profit.",
    "FRICTION_DOMINATED": "Spread/slippage consume a large share of gross profit.",
    "LOW_ACTIVITY": "Too many zero weeks for a multi-sleeve weekly book.",
    "MINLOT_RISK_OVER_CAP": "Some min-lot trades risk more than 10% of realized equity.",
    "DATA_ABSENT": "Required symbol data or trade list missing; not measured.",
}
# Diagnostics only: they explain a verdict but never decide one.
INFO_CAUSES = frozenset({"SWAP_DRAG", "FRICTION_DOMINATED", "LOW_ACTIVITY", "MINLOT_RISK_OVER_CAP"})

_CONTROL_CAUSE_TEXT = {
    "NO_WEEKLY_EDGE": "OOS +Wks% does not beat {}.",
    "DRAWDOWN_BREACH": "OOS max DD worse than {}.",
    "DRY_SPELL": "OOS longest non-positive week run longer than {}.",
    "HOLDOUT_WEEKS_DECAY": "Holdout +Wks% more than tolerance below {}.",
    "IS_WEEKS_DECAY": "IS +Wks% more than tolerance below {}.",
    "COMPOUND_SHARPE_WORSE": "Compounded weekly-return Sharpe below {}.",
    "COMPOUND_DRAWDOWN_WORSE": "Compounded peak drawdown worse than {}.",
    "CONTROL_ABSENT": "{} not measured; beating it cannot be shown.",
}
HARVEST_ROOT_CAUSES.update(
    {
        f"{code}_{tag}": text.format(control)
        for tag, control in CONTROL_TAGS.items()
        for code, text in _CONTROL_CAUSE_TEXT.items()
    }
)

_CONTROL_CHECK_CAUSES = (
    ("oos_pos_weeks_beats", "NO_WEEKLY_EDGE"),
    ("oos_mdd_not_worse", "DRAWDOWN_BREACH"),
    ("oos_dry_not_worse", "DRY_SPELL"),
    ("holdout_pos_weeks_floor", "HOLDOUT_WEEKS_DECAY"),
    ("is_pos_weeks_floor", "IS_WEEKS_DECAY"),
    ("compound_sharpe_not_worse", "COMPOUND_SHARPE_WORSE"),
    ("compound_mdd_not_worse", "COMPOUND_DRAWDOWN_WORSE"),
)


@dataclass(frozen=True)
class ControlEvidence:
    fixed: Mapping[str, HarvestMetrics]
    compound: HarvestMetrics | None
    verified: Mapping[str, Mapping[str, float]] | None = None


def _ok_vs(value: float, engine: float, verified: Mapping | None, key: str, better) -> bool:
    if not better(value, engine):
        return False
    return verified is None or key not in verified or better(value, float(verified[key]))


def _control_checks(
    tag: str,
    fixed: Mapping[str, HarvestMetrics],
    compound: HarvestMetrics | None,
    ctrl: ControlEvidence | None,
    gates: HarvestGates,
) -> dict[str, bool]:
    keys = [f"{check}_{tag}" for check, _ in _CONTROL_CHECK_CAUSES]
    if ctrl is None:
        return dict.fromkeys(keys, False)
    ver = ctrl.verified or {}
    oos, hold, ins = fixed["oos"], fixed["holdout"], fixed["is"]
    co, ch, ci = ctrl.fixed["oos"], ctrl.fixed["holdout"], ctrl.fixed["is"]
    pp = gates.weeks_floor_pp

    def gt(a, b):
        return a > b

    def le(a, b):
        return a <= b

    def floor(a, b):
        return a >= b - pp

    checks = [
        _ok_vs(oos.pos_weeks_pct, co.pos_weeks_pct, ver.get("oos"), "pos_weeks_pct", gt),
        _ok_vs(oos.max_dd_pct, co.max_dd_pct, ver.get("oos"), "max_dd_pct", le),
        _ok_vs(
            oos.max_non_pos_streak, co.max_non_pos_streak, ver.get("oos"), "max_non_pos_streak", le
        ),
        _ok_vs(hold.pos_weeks_pct, ch.pos_weeks_pct, ver.get("holdout"), "pos_weeks_pct", floor),
        _ok_vs(ins.pos_weeks_pct, ci.pos_weeks_pct, ver.get("is"), "pos_weeks_pct", floor),
    ]
    comp_ctrl = ctrl.compound
    if compound is None or comp_ctrl is None or compound.return_sharpe is None:
        checks += [False, False]
    else:
        ref_sharpe = comp_ctrl.return_sharpe if comp_ctrl.return_sharpe is not None else -math.inf
        checks.append(compound.return_sharpe >= ref_sharpe)
        checks.append(
            _ok_vs(
                compound.max_dd_peak_pct,
                comp_ctrl.max_dd_peak_pct,
                ver.get("compound"),
                "max_dd_peak_pct",
                le,
            )
        )
    return dict(zip(keys, (bool(c) for c in checks)))


def harvest_verdict(
    name: str,
    fixed: Mapping[str, HarvestMetrics],
    stress: Mapping[str, HarvestMetrics],
    compound: HarvestMetrics | None,
    controls: Mapping[str, ControlEvidence | None],
    neighbors: Sequence[tuple[HarvestMetrics, HarvestMetrics]],
    *,
    zero_swap_breaches: int = 0,
    diagnostics: Mapping[str, float] | None = None,
    gates: HarvestGates = HARVEST_GATES,
) -> dict:
    """Fail-closed verdict against P2 and P8 on IS, OOS, holdout, stress, and neighbors.

    PROMOTE_TO_SHADOW needs every robustness check and a beat of both controls. A missing
    split, scenario, compounding run, control, or neighbor counts as a failed check.
    """
    ins, oos, hold = fixed["is"], fixed["oos"], fixed["holdout"]
    checks: dict[str, bool] = {
        "is_positive": ins.net_usd > 0 and (ins.profit_factor or 0.0) >= gates.is_min_pf,
        "oos_positive": oos.net_usd > 0 and (oos.profit_factor or 0.0) >= gates.oos_min_pf,
        "holdout_positive": hold.net_usd > 0
        and (hold.profit_factor or 0.0) >= gates.holdout_min_pf
        and hold.max_dd_pct <= gates.holdout_max_dd_pct,
        "stress_all_positive": all(
            stress.get(s) is not None
            and stress[s].net_usd > 0
            and (stress[s].profit_factor or 0.0) >= gates.stress_min_pf
            for s in SPLIT_NAMES
        ),
    }
    n = len(neighbors)
    ring_is = sum(a.net_usd > 0 and (a.profit_factor or 0.0) > 1.0 for a, _ in neighbors)
    ring_oos = sum(b.net_usd > 0 for _, b in neighbors)
    checks["neighbor_ring"] = n > 0 and 2 * ring_is > n and 2 * ring_oos > n
    median_wks = float(np.median([b.pos_weeks_pct for _, b in neighbors])) if n else -math.inf
    checks["neighbor_plateau"] = n > 0 and median_wks >= oos.pos_weeks_pct - gates.plateau_pp
    checks["neighbors_measured"] = n > 0
    checks["zero_swap_clean"] = zero_swap_breaches == 0
    beats = {}
    for tag in CONTROL_TAGS:
        ctrl = controls.get(tag)
        result = _control_checks(tag, fixed, compound, ctrl, gates)
        checks.update(result)
        beats[tag] = ctrl is not None and all(result.values())
    robust = all(checks[k] for k in ROBUST_CHECKS)
    if robust and all(beats.values()):
        verdict = "PROMOTE_TO_SHADOW"
    elif robust and any(beats.values()):
        verdict = "PARTIAL_BEAT"
    elif robust:
        verdict = "ROBUST_NOT_BETTER"
    else:
        verdict = "FAIL"
    causes = classify_harvest_causes(checks, controls, oos, diagnostics or {}, gates)
    return {
        "candidate": name,
        "verdict": verdict,
        "beats": beats,
        "checks": checks,
        "root_causes": causes,
        "neighbors": {"count": n, "is_positive": int(ring_is), "oos_positive": int(ring_oos),
                      "median_oos_pos_weeks_pct": None if not n else median_wks},
        "live_promotion": "BLOCKED",
    }  # fmt: skip


def classify_harvest_causes(
    checks: Mapping[str, bool],
    controls: Mapping[str, ControlEvidence | None],
    oos: HarvestMetrics,
    diagnostics: Mapping[str, float],
    gates: HarvestGates = HARVEST_GATES,
) -> list[str]:
    ring = (
        (("neighbor_ring", "PARAMETER_FRAGILE"), ("neighbor_plateau", "PARAMETER_CLIFF"))
        if checks.get("neighbors_measured", True)
        else (("neighbors_measured", "NEIGHBORS_ABSENT"),)
    )
    mapping = (
        ("is_positive", "IS_FAIL"),
        ("oos_positive", "OOS_FAIL"),
        ("holdout_positive", "HOLDOUT_FAIL"),
        ("stress_all_positive", "COST_STRESS_FAIL"),
        *ring,
        ("zero_swap_clean", "ZERO_SWAP_BREACH"),
    )
    causes = [code for key, code in mapping if not checks.get(key, False)]
    for tag in CONTROL_TAGS:
        if controls.get(tag) is None:
            causes.append(f"CONTROL_ABSENT_{tag}")
            continue
        causes += [
            f"{code}_{tag}"
            for check, code in _CONTROL_CHECK_CAUSES
            if not checks.get(f"{check}_{tag}", False)
        ]
    gross = float(diagnostics.get("gross_profit_usd", 0.0))
    if gross > 0 and -float(diagnostics.get("swap_usd", 0.0)) > gates.swap_drag_share * gross:
        causes.append("SWAP_DRAG")
    if gross > 0 and float(diagnostics.get("cost_usd", 0.0)) > gates.friction_share * gross:
        causes.append("FRICTION_DOMINATED")
    if oos.zero_weeks_pct > gates.low_activity_zero_weeks_pct:
        causes.append("LOW_ACTIVITY")
    if float(diagnostics.get("risk_over_cap", 0.0)) > 0:
        causes.append("MINLOT_RISK_OVER_CAP")
    return causes


def harvest_next_action(verdict: str, causes: Sequence[str]) -> str:
    if verdict == "PROMOTE_TO_SHADOW":
        return (
            "Shadow-run on demo beside 5751, P2 and P8 for at least 8 weeks; live promotion "
            "stays BLOCKED pending owner review."
        )
    if verdict == "PARTIAL_BEAT":
        return "Shadow only as a diversifier against the beaten control; do not replace P2/P8."
    if verdict == "ROBUST_NOT_BETTER":
        return "Keep as diversifier candidate; do not replace P2/P8."
    if verdict == "NOT_MEASURED":
        return "Provide the missing data and rerun the unchanged catalog."
    if "ZERO_SWAP_BREACH" in causes:
        return "Fix session flat enforcement before any rerun."
    if "NEIGHBORS_ABSENT" in causes:
        return "Provide data for the preregistered neighbor universe and rerun unchanged."
    if {"HOLDOUT_FAIL", "PARAMETER_FRAGILE", "PARAMETER_CLIFF"} & set(causes):
        return "Drop; do not retune on holdout or neighbors."
    return "Drop or redesign the lever named by the root cause; do not retune the same grid."


@dataclass(frozen=True)
class HarvestRootCause:
    """One append-only ROOT_CAUSE_LOG entry, written as Markdown and as one JSONL line."""

    timestamp: str
    round_id: str
    candidate: str
    verdict: str
    root_causes: tuple[str, ...]
    evidence: Mapping[str, object]
    next_action: str

    def __post_init__(self):
        if not (self.timestamp and self.round_id and self.candidate and self.next_action):
            raise ValueError("root-cause records need timestamp, round, candidate, and action")
        if self.verdict not in VERDICTS:
            raise ValueError(f"unknown verdict {self.verdict}")
        unknown = [c for c in self.root_causes if c not in HARVEST_ROOT_CAUSES]
        if unknown:
            raise ValueError(f"unknown root-cause codes: {unknown}")
        if self.verdict == "PROMOTE_TO_SHADOW" and set(self.root_causes) - INFO_CAUSES:
            raise ValueError("a promoted candidate cannot carry blocking root causes")

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, default=str)

    def to_markdown(self) -> str:
        causes = ", ".join(self.root_causes) if self.root_causes else "NONE"
        lines = [
            f"### {self.timestamp} | {self.round_id} | {self.candidate} | {self.verdict}",
            "",
            f"- root_causes: {causes}",
        ]
        lines += [f"  - `{c}`: {HARVEST_ROOT_CAUSES[c]}" for c in self.root_causes]
        lines += [f"- {k}: {_fmt(v)}" for k, v in self.evidence.items()]
        lines.append(f"- next_action: {self.next_action}")
        lines.append(f"- record: `{self.to_json()}`")
        return "\n".join(lines) + "\n\n"


def append_harvest_root_cause(
    md_path: str | Path, record: HarvestRootCause, jsonl_path: str | Path | None = None
) -> None:
    """Append to the Markdown log and its JSONL twin. Existing bytes are never rewritten."""
    md_path = Path(md_path)
    append_root_cause(md_path, record)
    jsonl = Path(jsonl_path) if jsonl_path else md_path.with_suffix(".jsonl")
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if jsonl.exists() and jsonl.stat().st_size:
        with jsonl.open("rb") as handle:
            handle.seek(-1, 2)
            prefix = "" if handle.read(1) == b"\n" else "\n"
    with jsonl.open("a", encoding="utf-8") as handle:
        handle.write(prefix + record.to_json() + "\n")


PARITY_ABS_TOL = {
    "pos_weeks_pct": 3.0,
    "zero_weeks_pct": 3.0,
    "max_dd_pct": 5.0,
    "max_dd_peak_pct": 5.0,
    "profit_factor": 0.2,
    "max_non_pos_streak": 3.0,
    "positive": 1.0,
}
PARITY_REL_TOL = {"net_usd": 0.15, "ending_equity": 0.25}


def parity_table(
    engine: Mapping[str, Mapping[str, float]], verified: Mapping[str, Mapping[str, float]]
) -> dict:
    out = {}
    for section, ref in verified.items():
        got = engine.get(section)
        if got is None:
            continue
        out[section] = {
            key: {
                "engine": got.get(key),
                "verified": value,
                "delta": None if got.get(key) is None else float(got[key]) - float(value),
            }
            for key, value in ref.items()
        }
    return out


def parity_warnings(name: str, parity: Mapping[str, Mapping[str, Mapping]]) -> list[str]:
    warnings = []
    for section, rows in parity.items():
        for key, row in rows.items():
            delta = row["delta"]
            if delta is None:
                continue
            if key in PARITY_ABS_TOL and abs(delta) > PARITY_ABS_TOL[key]:
                warnings.append(f"{name} {section} {key} off verified by {delta:+.3f}")
            elif key in PARITY_REL_TOL and row["verified"]:
                rel = delta / abs(float(row["verified"]))
                if abs(rel) > PARITY_REL_TOL[key]:
                    warnings.append(f"{name} {section} {key} off verified by {100 * rel:+.1f}%")
    return warnings
