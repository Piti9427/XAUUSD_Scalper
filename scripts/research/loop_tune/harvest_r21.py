"""Local R21 research only. Bid H1 fills and realized-ledger comparisons, no order API."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import heapq

import numpy as np
import pandas as pd

from .weekly_challengers import (
    BASE,
    MAX_RISK_PCT,
    NS_PER_DAY as DAY,
    NS_PER_HOUR as HOUR,
    START_EQUITY,
    STRESS,
    CostScenario,
    SymbolCost,
    weekly_metrics,
    window_weeks,
)
from .weekly_harvest import COMP_STEP500_CAP8_DD12, peak_drawdown_pct


@dataclass(frozen=True)
class Trade:
    entry_ns: int
    exit_ns: int
    symbol: str
    side: int
    net: float
    swap: float
    reason: str
    risk: float = 0.0
    late_flat: bool = False


def anchor_trades(frame: pd.DataFrame, scenario: CostScenario) -> list[Trade]:
    """Replay the supplied R8 ledger. R20 stress is a surcharge per record, not a refit."""
    if scenario not in (BASE, STRESS):
        raise ValueError("unsupported anchor cost scenario")
    return [
        Trade(
            r.entry_time.value,
            r.exit_time.value,
            "5751",
            {"BUY": 1, "SELL": -1}[r.direction],
            r.net_usd - (0.22 + 0.30 * abs(r.swap) if scenario == STRESS else 0.0),
            r.swap * scenario.swap_mult,
            r.why,
        )
        for r in frame.itertuples()
    ]


def rollovers(entry: int, exit_ns: int, triple: int) -> int:
    """R20 calendar, 21:00 UTC in (entry, exit], including calendar weekends."""
    first = (entry - 21 * HOUR) // DAY + 1
    stop = (exit_ns - 21 * HOUR) // DAY + 1
    return sum(3 if (d + 3) % 7 == triple else 1 for d in range(first, stop))


def week(t: int) -> int:
    return (t // DAY + 3) // 7


def simulate(
    track: str,
    cost: SymbolCost,
    scenario: CostScenario,
    times: np.ndarray,
    bars: np.ndarray,
    i: int,
    side: int,
    sl: float,
    tp: float,
    balance: float,
    end: int,
) -> Trade | str:
    """One exact-open order. Inputs are bounded before the split end by the caller."""
    if (
        track not in ("A", "B")
        or side not in (-1, 1)
        or not (np.isfinite([sl, tp]).all() and min(sl, tp) > 0)
    ):
        raise ValueError("invalid signal")
    start = int(times[i])
    rate = scenario.swap(cost.swap_per_night(side))
    intraday = track == "A" or rate != 0.0
    deadline = start // DAY * DAY + 20 * HOUR if intraday else start + 168 * HOUR
    if start >= deadline or (start // DAY + 3) % 7 >= 5:
        return "session"
    spread = cost.spread * scenario.spread_mult
    slip = cost.slippage * scenario.slip_mult
    friction = spread + 2 * slip
    if friction > 0.15 * sl:
        return "friction"
    entry = float(bars[i, 0]) + (spread if side == 1 else 0) + side * slip
    stop, target = entry - side * sl, entry + side * tp
    # Conservative admission reserve, including both market fills. Never increase size.
    value = cost.lot_min * cost.usd_per_price(min(entry, stop - side * slip))
    risk = (sl + friction) * value
    if risk > MAX_RISK_PCT * balance:
        return "cap"
    offset = spread if side == -1 else 0.0
    day, day_start = start // DAY, balance

    def settle(t, price, reason):
        carry = rate * rollovers(start, t, cost.triple_weekday)
        net = side * (price - entry) * cost.lot_min * cost.usd_per_price(price) + carry
        return Trade(
            start, t, cost.symbol, side, float(net), carry, reason, risk, intraday and t > deadline
        )

    marked = balance
    for j in range(i, len(times)):
        t = int(times[j])
        if t // DAY != day:
            day, day_start = t // DAY, marked
        o, h, low, c = bars[j] + offset
        if side * (o - stop) <= 0:
            return settle(t, o - side * slip, "SL_GAP")
        if side * (o - target) >= 0:
            return settle(t, target, "TP_GAP")
        if t >= deadline:
            return settle(t, o - side * slip, "LATE_TIME")
        closed = min(t + HOUR, end - 1)
        adverse, favorable = (low, h) if side == 1 else (h, low)
        if side * (adverse - stop) <= 0:
            return settle(closed, stop - side * slip, "BE" if stop == entry else "SL")
        if side * (favorable - target) >= 0:
            return settle(closed, target, "TP")
        if t + HOUR >= deadline:
            return settle(closed, c - side * slip, "TIME")
        marked = balance + side * (c - entry) * cost.lot_min * cost.usd_per_price(c)
        if marked <= 0.90 * day_start:
            return settle(closed, c - side * slip, "DAILY")
        if track == "B" and side * (favorable - entry) >= 1.5 * sl:
            stop = entry
    # No executable quote at the boundary. Book the final observed mark only at expiry.
    return settle(end - 1, bars[-1, 3] + offset - side * slip, "END_MARK")


def replay(track, signals, markets, costs, scenario, start, end):
    """One research position. Only closed trades affect later decisions."""
    tape = {}
    orders = []
    for sym, frame in markets.items():
        bounded = frame.loc[(frame.index >= start) & (frame.index < end)]
        tape[sym] = (
            bounded.index.as_unit("ns").asi8,
            bounded[["open", "high", "low", "close"]].to_numpy(float),
        )
        table = signals[sym]
        valid = (table.side != 0) & (table.index >= start) & (table.index < end)
        for t, side, sl, tp in table.loc[valid, ["side", "sl", "tp"]].itertuples(name=None):
            orders.append((t.value, sym, int(side), float(sl), float(tp)))
    ledger = []
    skipped = Counter()
    losses = Counter()
    profit = Counter()
    halted = set()
    balance = START_EQUITY
    available = 0
    for when, sym, side, sl, tp in sorted(orders):
        wk = week(when)
        if when < available:
            skipped["busy_cooldown"] += 1
            continue
        if when // DAY in halted or losses[wk] >= 2 or profit[wk] >= 15:
            skipped["brake"] += 1
            continue
        times, bars = tape[sym]
        i = int(np.searchsorted(times, when))
        if i == len(times) or times[i] != when:
            skipped["no_open"] += 1
            continue
        result = simulate(
            track, costs[sym], scenario, times, bars, i, side, sl, tp, balance, end.value
        )
        if isinstance(result, str):
            skipped[result] += 1
            continue
        ledger.append(result)
        # No other order can observe this PnL until the position and cooldown have ended.
        available = result.exit_ns + HOUR // 2
        balance += result.net
        profit[week(result.exit_ns)] += result.net
        if result.net < 0:
            losses[week(result.exit_ns)] += 1
        if result.net < 0 or result.reason == "DAILY":
            halted.add(result.exit_ns // DAY)
    return ledger, dict(skipped)


def score(trades: list[Trade], start, end):
    ordered = sorted(trades, key=lambda x: (x.exit_ns, x.symbol))
    nets = [r.net for r in ordered]
    keys = (window_weeks(start, end) + 3) // 7
    pnl = defaultdict(float)
    for trade in ordered:
        if not start.value <= trade.entry_ns <= trade.exit_ns < end.value:
            raise ValueError("split leakage")
        pnl[week(trade.exit_ns)] += trade.net
    if not set(pnl).issubset(keys):
        raise ValueError("exit outside weekly bins")
    series = pd.Series([pnl.get(w, 0.0) for w in keys], index=keys)
    m = weekly_metrics(series, nets)
    curve = START_EQUITY + np.cumsum(nets)
    return dict(
        net=m.net_usd,
        pf=m.profit_factor,
        pos_pct=m.pos_weeks_pct,
        zero_pct=m.zero_weeks_pct,
        empty_weeks=len(keys) - len(pnl),
        dry=m.max_non_pos_streak,
        dd_pct=peak_drawdown_pct(curve, START_EQUITY),
        weeks=m.weeks,
        trades=m.trades,
        swap=sum(t.swap for t in ordered),
        late=sum(t.late_flat for t in ordered),
        charged=sum(t.swap != 0 and t.symbol != "5751" for t in ordered),
    )


def compound(trades: list[Trade]):
    """R19 sensitivity. Only exits already observable can change the next multiplier."""
    heap = []
    eq = peak = START_EQUITY
    scaled = []
    for seq, trade in enumerate(sorted(trades, key=lambda t: (t.entry_ns, t.symbol))):
        while heap and heap[0][0] <= trade.entry_ns:
            eq += heapq.heappop(heap)[2]
            peak = max(peak, eq)
        if eq <= 0:
            break
        mult = max(1, int(COMP_STEP500_CAP8_DD12.multiplier(eq, peak)))
        if mult * trade.risk > MAX_RISK_PCT * eq:
            continue
        row = replace(trade, net=trade.net * mult, swap=trade.swap * mult, risk=trade.risk * mult)
        heapq.heappush(heap, (trade.exit_ns, seq, row.net))
        scaled.append(row)
    ordered = sorted(scaled, key=lambda t: t.exit_ns)
    curve = START_EQUITY + np.cumsum([r.net for r in ordered])
    return dict(
        end=float(curve[-1]) if len(curve) else START_EQUITY,
        dd_pct=peak_drawdown_pct(curve, START_EQUITY),
        trades=len(scaled),
    )
