"""Compiled XAUUSD M1 path for R33.

`path_one` replicates `harvest_r29_native.price` branch for branch, including the native
break-even, trailing stop, leg-B 24 h loss stop, 14-day max hold and the `archived` gap
convention, so field-for-field parity on every native candidate can be asserted. The sleeve
uses the same function with break-even and trail disabled, its own hold, and a Friday cut.

Reasons: 0 sl, 1 tp, 2 time_stop_24h, 3 max_hold (also the sleeve time exit), 4 fri_flat,
5 late (still open at the last IS minute; marked at the last close, fails S1).
"""

import numpy as np
from numba import njit

from .harvest_r21 import DAY, HOUR

MINUTE = HOUR // 60
BAR = 15 * MINUTE
DELAY = 90_000_000_000
REASONS = ("sl", "tp", "time_stop_24h", "max_hold", "fri_flat", "late")
SPREAD, SLIP, SWAP_BUY = 0.24, 0.10, -0.4725


@njit(cache=True)
def rollovers(entry, exit_ns, triple):
    first = (entry - 21 * HOUR) // DAY + 1
    stop = (exit_ns - 21 * HOUR) // DAY + 1
    n = 0
    for d in range(first, stop):
        n += 3 if (d + 3) % 7 == triple else 1
    return n


@njit(cache=True)
def friday_cut(ts):
    """Next Friday 20:00 UTC strictly after `ts` (epoch day 0 was a Thursday)."""
    day = ts // DAY
    ahead = (1 - (day % 7)) % 7  # day % 7 == 1 is Friday
    cut = (day + ahead) * DAY + 20 * HOUR
    if cut <= ts:
        cut += 7 * DAY
    return cut


@njit(cache=True)
def quote(times, decision):
    i = np.searchsorted(times, decision)
    if i < len(times) and times[i] - decision <= DELAY:
        return i
    return -1


@njit(cache=True)
def path_one(start, side, sl, tp_mult, be, act, trail, legstop, hold, fri, archived,
             times, px, bucket_t, bucket_atr, spread, slip):
    """Return (exit_ns, known_ns, reason, entry, exit_price)."""
    n = len(times)
    ts = times[start]
    offset = spread if side == -1 else 0.0
    entry = px[start, 0] + (spread if side == 1 else 0.0) + side * slip
    stop = entry - side * sl
    risk = abs(entry - stop)
    target = entry + side * risk * tp_mult
    extreme = entry
    protected = False
    activated = False
    cut = friday_cut(ts) if fri else np.int64(2**62)
    for k in range(start, n):
        now = times[k]
        o = px[k, 0] + offset
        h = px[k, 1] + offset
        low = px[k, 2] + offset
        c = px[k, 3] + offset
        known = now + MINUTE
        if not archived and k > start and side * (o - stop) <= 0:
            return now, now, 0, entry, o - side * slip
        if not archived and k > start and side * (o - target) >= 0:
            return now, now, 1, entry, o
        if side == 1:
            worst, best = low, h
        else:
            worst, best = h, low
        if side * (worst - stop) <= 0:
            return now, known, 0, entry, stop - side * slip
        if side * (best - target) >= 0:
            return now, known, 1, entry, target
        if side * (best - extreme) > 0:
            extreme = best
        bucket = now - now % BAR
        if k + 1 < n and times[k + 1] < bucket + BAR:
            continue
        known = bucket + BAR
        profit = side * (c - entry)
        if not protected and profit - slip >= be * risk:
            protected = True
            stop = entry + side * slip
        if protected and profit >= act * risk:
            activated = True
        if trail and activated:
            j = np.searchsorted(bucket_t, bucket)
            candidate = extreme - side * 1.5 * bucket_atr[j]
            if side * (candidate - stop) > 0 and side * (c - candidate) > 0:
                stop = candidate
        if legstop and now - ts >= DAY and profit < 0:
            return now, known, 2, entry, c - side * slip
        # Sleeve (fri=True): registered rule on the bucket close. Native parity keeps now - ts.
        if (known - ts >= hold) if fri else (now - ts >= hold):
            return now, known, 3, entry, c - side * slip
        if fri and known >= cut:
            return now, known, 4, entry, c - side * slip
    last = times[n - 1]
    return last, last + MINUTE, 5, entry, px[n - 1, 3] + offset - side * slip


@njit(cache=True)
def path_many(decision, side, sl, tp_mult, be, act, trail, legstop, hold, fri, archived,
              times, px, bucket_t, bucket_atr, spread, slip, swap_buy, swap_sell=0.0):
    """Vectorized paths for one mult-1 order list. Missing quote gives reason -1."""
    m = len(decision)
    entry_ns = np.full(m, -1, np.int64)
    exit_ns = np.full(m, -1, np.int64)
    known_ns = np.full(m, -1, np.int64)
    reason = np.full(m, -1, np.int8)
    pnl = np.zeros(m)
    swap = np.zeros(m)
    for i in range(m):
        j = quote(times, decision[i])
        if j < 0:
            continue
        ex, kn, why, en, xp = path_one(j, side[i], sl[i], tp_mult[i], be[i], act[i], trail[i],
                                       legstop[i], hold[i], fri[i], archived, times, px,
                                       bucket_t, bucket_atr, spread, slip)
        entry_ns[i] = times[j]
        exit_ns[i] = ex
        known_ns[i] = kn
        reason[i] = why
        pnl[i] = side[i] * (xp - en)
        swap[i] = rollovers(times[j], ex, 2) * (swap_buy if side[i] == 1 else swap_sell)
    return entry_ns, exit_ns, known_ns, reason, pnl, swap


@njit(cache=True)
def allowance(balance, peak, limit):
    """`harvest_r29_scoring.allowance` with sleeve = balance and high = peak."""
    d = 1 - balance / peak
    rate = max(0.01, 0.04 - 0.03 * d / 0.12)
    floor = (100 - limit) / 100
    return max(0.0, min(min(0.10, rate) * balance, balance - floor * peak)) / 1.25


@njit(cache=True)
def book(decision, entry_ns, exit_ns, known_ns, reason, sl, pnl, swap, mult, stress,
         engine_cap=True):
    """Standalone sequential sleeve on $400.

    engine_cap (registered primary): admit only if (sl + f) * mult <= the frozen engine's
    allowance at D = 15 (f = 0.44 Base, 0.66 Stress). engine_cap=False is the looser native
    cap, reported as a diagnostic.

    One position; the slot frees when the exit is known before the decision; 30-minute
    cooldown after every exit; daily stop at 10% of the UTC day's start; native risk cap
    (sl + 0.10) * mult <= 10% of cash. Stress net = Base net - 0.22 - 0.30*|swap|.
    Returns (taken mask, net per order).
    """
    m = len(decision)
    taken = np.zeros(m, np.bool_)
    net = np.zeros(m)
    cash = 400.0
    peak = 400.0
    f = 0.66 if stress else 0.44
    pend = -1
    busy = np.int64(-(2**62))
    day0 = np.int64(-1)
    start = cash
    for i in range(m):
        t = decision[i]
        if reason[i] < 0:
            continue
        if pend >= 0:
            if known_ns[pend] >= t:
                continue
            cash += net[pend]
            peak = max(peak, cash)
            busy = exit_ns[pend] + HOUR // 2
            pend = -1
        if t < busy:
            continue
        d = t // DAY
        if d != day0:
            day0 = d
            start = cash
        if start - cash >= 0.10 * start or (sl[i] + 0.10) * mult > 0.10 * cash:
            continue
        if engine_cap and (sl[i] + f) * mult > allowance(cash, peak, 15):
            continue
        x = (pnl[i] + swap[i]) * mult
        if stress:
            x -= 0.22 + 0.30 * abs(swap[i] * mult)
        net[i] = x
        taken[i] = True
        pend = i
    return taken, net
