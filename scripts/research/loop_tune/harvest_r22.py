"""Weekly Harvest R22 research. No connection to order submission or account state."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

from .harvest_r21 import DAY, HOUR, Trade, rollovers, week
from .weekly_challengers import MAX_RISK_PCT, NS_PER_MIN, START_EQUITY, CostScenario, SymbolCost

POLICIES = ("g6", "tight")


@dataclass(frozen=True)
class Tape:
    times: np.ndarray
    ohlc: np.ndarray
    step: int
    end: int


def make_tape(frame, start, end, *, minutes=False):
    bounded = frame.loc[(frame.index >= start) & (frame.index < end)]
    if bounded.empty or bounded.index.tz is None or not bounded.index.is_monotonic_increasing:
        raise ValueError("invalid execution window")
    return Tape(
        bounded.index.as_unit("ns").asi8,
        bounded[["open", "high", "low", "close"]].to_numpy(float),
        NS_PER_MIN if minutes else HOUR,
        end.value,
    )


def orders(tables, rule, start, end):
    """Chronological orders. A delayed signal retains its own original ATR distances."""
    result = []
    prefix = "delayed_" if rule in ("hold", "retest") else ""
    for sym, f in tables.items():
        keep = (f.index >= start) & (f.index < end) & (f[rule] != 0)
        rows = f.loc[keep, [rule, prefix + "sl", prefix + "tp"]]
        for t, direction, sl, tp in rows.itertuples(name=None):
            if direction not in (-1, 1) or not (0 < sl < np.inf and 0 < tp < np.inf):
                raise ValueError("invalid R22 order")
            result.append((t.value, sym, int(direction), float(sl), float(tp)))
    return sorted(result)


def budget(policy, balance, peak):
    if policy == "g6":
        return MAX_RISK_PCT * balance
    if policy != "tight":
        raise ValueError("unknown policy")
    return min(MAX_RISK_PCT, 0.01 if balance <= 0.95 * peak else 0.02) * balance


def fill(
    track: str,
    when: int,
    side: int,
    sl: float,
    tp: float,
    tape: Tape,
    cost: SymbolCost,
    scenario: CostScenario,
    balance: float,
    allowance: float,
) -> Trade | str:
    """Score observed bid bars only. Unknown liquidity never justifies an earlier exit."""
    if (
        track not in ("A", "B")
        or side not in (-1, 1)
        or not np.isfinite([sl, tp]).all()
        or min(sl, tp) <= 0
    ):
        raise ValueError("invalid signal")
    rate = scenario.swap(cost.swap_per_night(side))
    intraday = track == "A" or rate != 0
    deadline = when // DAY * DAY + 16 * HOUR if intraday else when + 168 * HOUR
    if (when // DAY + 3) % 7 >= 5 or when >= deadline:
        return "session"
    i = int(np.searchsorted(tape.times, when))
    if i == len(tape.times) or tape.times[i] != when:
        return "no_open"
    spread, slip = cost.spread * scenario.spread_mult, cost.slippage * scenario.slip_mult
    friction = spread + 2 * slip
    if friction > 0.15 * sl:
        return "friction"
    entry = float(tape.ohlc[i, 0]) + (spread if side == 1 else 0) + side * slip
    stop, target = entry - side * sl, entry + side * tp
    risk = (sl + friction) * cost.lot_min * cost.usd_per_price(min(entry, stop - side * slip))
    if risk > min(allowance, MAX_RISK_PCT * balance):
        return "cap"
    offset = spread if side == -1 else 0.0

    def settle(t, px, reason):
        swap = rate * rollovers(when, t, cost.triple_weekday)
        net = side * (px - entry) * cost.lot_min * cost.usd_per_price(px) + swap
        return Trade(
            when, t, cost.symbol, side, float(net), swap, reason, risk, intraday and t > deadline
        )

    day, reference, marked = when // DAY, balance, balance
    arm_at = None
    for j in range(i, len(tape.times)):
        t = int(tape.times[j])
        if t // DAY != day:
            day, reference = t // DAY, marked
        if arm_at is not None and t >= arm_at:
            stop = entry
        o, h, low, c = tape.ohlc[j] + offset
        if side * (o - stop) <= 0:
            return settle(t, o - side * slip, "SL_GAP")
        if side * (o - target) >= 0:
            return settle(t, target, "TP_GAP")
        if t >= deadline:
            return settle(t, o - side * slip, "LATE_TIME")
        closed = min(t + tape.step, tape.end - 1)
        adverse, favorable = (low, h) if side == 1 else (h, low)
        if side * (adverse - stop) <= 0:
            return settle(closed, stop - side * slip, "BE" if stop == entry else "SL")
        if side * (favorable - target) >= 0:
            return settle(closed, target, "TP")
        if t + tape.step >= deadline:
            return settle(closed, c - side * slip, "TIME")
        marked = balance + side * (c - entry) * cost.lot_min * cost.usd_per_price(c)
        if marked <= 0.90 * reference:
            return settle(closed, c - side * slip, "DAILY")
        if track == "B" and arm_at is None and side * (favorable - entry) >= 1.5 * sl:
            arm_at = (t // HOUR + 1) * HOUR
    return settle(tape.end - 1, tape.ohlc[-1, 3] + offset - side * slip, "END_MARK")


def replay(track, candidates, tapes, costs, scenario, policy):
    """Block concurrent orders until the prior close plus cooldown, then realize cash."""
    balance = peak = START_EQUITY
    losses, pnl, skips = Counter(), Counter(), Counter()
    max_losses = 1 if policy == "tight" else 2
    halted = set()
    ledger = []
    pending = None
    for when, sym, side, sl, tp in candidates:
        if pending is not None:
            if when < pending.exit_ns + HOUR // 2:
                skips["busy_cooldown"] += 1
                continue
            balance += pending.net
            peak = max(peak, balance)
            exit_week = week(pending.exit_ns)
            pnl[exit_week] += pending.net
            if pending.net < 0:
                losses[exit_week] += 1
            if pending.net < 0 or pending.reason == "DAILY":
                halted.add(pending.exit_ns // DAY)
            pending = None
        wk = week(when)
        if when // DAY in halted or losses[wk] >= max_losses or pnl[wk] >= 15:
            skips["brake"] += 1
            continue
        row = fill(
            track,
            when,
            side,
            sl,
            tp,
            tapes[sym],
            costs[sym],
            scenario,
            balance,
            budget(policy, balance, peak),
        )
        if isinstance(row, str):
            skips[row] += 1
        else:
            ledger.append(row)
            pending = row
    return ledger, dict(skips)
