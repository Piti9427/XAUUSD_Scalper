"""Compiled R22 track-A fill for R32 screening.

Replicates `harvest_r22.fill("A", ...)` at a balance and allowance large enough that the
risk cap and the DAILY mark never bind (exactly how `harvest_r29_replay.fx_events` calls it).
Caps, brakes and balances are enforced later by the account engine. Scalar parity with the
original Python fill is asserted in tests/test_r32_research.py on every order of sampled configs.
"""

import numpy as np
from numba import njit

from .harvest_r21 import DAY, HOUR

OK, SESSION, NO_OPEN, FRICTION = 0, 1, 2, 3
SKIP_NAMES = {SESSION: "session", NO_OPEN: "no_open", FRICTION: "friction"}
REASONS = ("SL_GAP", "TP_GAP", "LATE_TIME", "SL", "TP", "TIME", "END_MARK")


@njit(cache=True)
def rollovers(entry, exit_ns, triple):
    first = (entry - 21 * HOUR) // DAY + 1
    stop = (exit_ns - 21 * HOUR) // DAY + 1
    n = 0
    for d in range(first, stop):
        n += 3 if (d + 3) % 7 == triple else 1
    return n


@njit(cache=True)
def _upp(px, contract, jpy):
    return contract / px if jpy else contract


@njit(cache=True)
def fill_one(when, side, sl, tp, times, ohlc, step, end, spread, slip, rate, lot, contract,
             jpy, triple):
    """Return (status, exit_ns, net, swap, reason, risk, late, entry)."""
    deadline = when // DAY * DAY + 16 * HOUR
    if (when // DAY + 3) % 7 >= 5 or when >= deadline:
        return SESSION, when, 0.0, 0.0, -1, 0.0, False, 0.0
    i = np.searchsorted(times, when)
    if i == len(times) or times[i] != when:
        return NO_OPEN, when, 0.0, 0.0, -1, 0.0, False, 0.0
    friction = spread + 2 * slip
    if friction > 0.15 * sl:
        return FRICTION, when, 0.0, 0.0, -1, 0.0, False, 0.0
    entry = ohlc[i, 0] + (spread if side == 1 else 0.0) + side * slip
    stop = entry - side * sl
    target = entry + side * tp
    risk = (sl + friction) * lot * _upp(min(entry, stop - side * slip), contract, jpy)
    offset = spread if side == -1 else 0.0
    t_out = end - 1
    px = ohlc[len(times) - 1, 3] + offset - side * slip
    reason = 6
    for j in range(i, len(times)):
        t = times[j]
        o = ohlc[j, 0] + offset
        h = ohlc[j, 1] + offset
        low = ohlc[j, 2] + offset
        c = ohlc[j, 3] + offset
        if side * (o - stop) <= 0:
            t_out, px, reason = t, o - side * slip, 0
            break
        if side * (o - target) >= 0:
            t_out, px, reason = t, target, 1
            break
        if t >= deadline:
            t_out, px, reason = t, o - side * slip, 2
            break
        closed = min(t + step, end - 1)
        if side == 1:
            adverse, favorable = low, h
        else:
            adverse, favorable = h, low
        if side * (adverse - stop) <= 0:
            t_out, px, reason = closed, stop - side * slip, 3
            break
        if side * (favorable - target) >= 0:
            t_out, px, reason = closed, target, 4
            break
        if t + step >= deadline:
            t_out, px, reason = closed, c - side * slip, 5
            break
    swap = rate * rollovers(when, t_out, triple)
    net = side * (px - entry) * lot * _upp(px, contract, jpy) + swap
    return OK, t_out, net, swap, reason, risk, t_out > deadline, entry


@njit(cache=True)
def fill_many(t, side, sl, tp, times, ohlc, step, end, spread, slip, rate_long, rate_short,
              lot, contract, jpy, triple):
    n = len(t)
    status = np.empty(n, np.int8)
    exit_ns = np.empty(n, np.int64)
    net = np.empty(n)
    swap = np.empty(n)
    reason = np.empty(n, np.int8)
    risk = np.empty(n)
    late = np.empty(n, np.bool_)
    entry = np.empty(n)
    for k in range(n):
        rate = rate_long if side[k] == 1 else rate_short
        r = fill_one(t[k], side[k], sl[k], tp[k], times, ohlc, step, end, spread, slip, rate,
                     lot, contract, jpy, triple)
        status[k], exit_ns[k], net[k], swap[k], reason[k], risk[k], late[k], entry[k] = r
    return status, exit_ns, net, swap, reason, risk, late, entry


def cost_args(cost, scenario):
    """Scenario-adjusted cost scalars in the exact form `harvest_r22.fill` uses."""
    return (
        cost.spread * scenario.spread_mult,
        cost.slippage * scenario.slip_mult,
        scenario.swap(cost.swap_per_night(1)),
        scenario.swap(cost.swap_per_night(-1)),
        cost.lot_min,
        cost.contract,
        cost.quote == "JPY",
        cost.triple_weekday,
    )


def fill_orders(orders, tape, cost, scenario):
    spread, slip, rl, rs, lot, contract, jpy, triple = cost_args(cost, scenario)
    return fill_many(
        orders["t"], orders["side"].astype(np.int64), orders["sl"], orders["tp"], tape.times,
        tape.ohlc, tape.step, tape.end, spread, slip, rl, rs, lot, contract, jpy, triple,
    )


@njit(cache=True)
def take_sequential(t, status, exit_ns, cooldown):
    """Single position per book: skip any order before the prior exit plus cooldown."""
    n = len(t)
    taken = np.zeros(n, np.bool_)
    free = np.int64(-(2**62))
    for k in range(n):
        if status[k] != OK:
            continue
        if t[k] < free:
            continue
        taken[k] = True
        free = exit_ns[k] + cooldown
    return taken
