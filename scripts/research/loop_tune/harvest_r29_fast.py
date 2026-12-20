"""Compiled IS replay. The selector has no access to a candidate's future PnL."""

import numpy as np
from numba import njit

from .harvest_r21 import DAY, HOUR
from .harvest_r29_replay import YEAR, SKIPS, reference, oracle_metrics
from .harvest_r29_scoring import allowance, minimum, quality, adjustment

FIRST = (YEAR[0] // DAY + 3) // 7
N = 314
FIELDS = (
    "net",
    "dd_pct",
    "wins",
    "losses",
    "trades",
    "late",
    "charged",
    "early",
    "recent",
    "fx_net",
    "fx_late",
    "fx_charged",
    "add_net",
    "add_dd",
    "add_wins",
    "swap",
    "dry",
    "empty",
    "fx_trades",
    "gold_net",
    "eur",
    "jpy",
    "collisions",
    "gross_pos",
    "gross_neg",
    "max_loss",
)
FIELDS += tuple("skip_" + s for s in SKIPS[1:])
BASE_FIELDS = len(FIELDS) - len(SKIPS) + 1


@njit(cache=True)
def eligible(rows):
    snapshots = np.zeros((6, 4))
    for y in range(2, 6):
        n = np.zeros(4, np.int64)
        v = np.zeros(4)
        for x in rows:
            if x.t >= YEAR[y]:
                break
            if not x.invalid and x.risk <= 40 and x.ex < YEAR[y] and x.known < YEAR[y]:
                n[x.bucket] += 1
                v[x.bucket] += x.net / x.risk
        for b in range(4):
            snapshots[y, b] = adjustment(n[b], v[b])
    return snapshots


@njit(cache=True)
def decide(rows, all_shifts, mode, filt, policy, D, weekly, reasons, picks):
    # Only settled cash can affect a following order.
    cash = peak = fx = high = 400.0
    profits = np.zeros(N)
    losses = np.zeros(N, np.int32)
    counts = np.zeros(4, np.int64)
    totals = np.zeros(4)
    shift = np.zeros(4)
    halted = used = last_loss = busy = -1
    pending = -1
    i = count = collisions = fitted = 0
    while i < len(rows):
        t = rows[i].t
        day = t // DAY
        wk = (day + 3) // 7 - FIRST
        slot = wk if weekly else day
        # A fill at T has no access to a settlement first known at T.
        if pending >= 0 and rows[pending].known < t:
            p = rows[pending]
            cash += p.net
            peak = max(peak, cash)
            if p.sym != 2:
                fx += p.net
                high = max(high, fx)
            exit_wk = (p.ex // DAY + 3) // 7 - FIRST
            profits[exit_wk] += p.net
            if p.net < 0:
                losses[exit_wk] += 1
                last_loss = p.ex
                halted = p.ex // DAY
            busy = p.ex + HOUR // 2
            pending = -1
        while fitted < 5 and t >= YEAR[fitted + 1]:
            fitted += 1
            if fitted >= 2:
                if mode == 1:
                    shift[:] = all_shifts[fitted]
                if mode == 2:
                    # Ordered non-overlapping exits are read in chronological order.
                    for b in range(4):
                        counts[b] = 0
                        totals[b] = 0.0
                    for h in range(count):
                        prior = rows[picks[h]]
                        if prior.known < YEAR[fitted] and prior.ex < YEAR[fitted]:
                            counts[prior.bucket] += 1
                            totals[prior.bucket] += prior.net / prior.risk
                    for b in range(4):
                        shift[b] = adjustment(counts[b], totals[b])
        pnl = profits[wk]
        best = -1
        top = -1.0
        fraction = 0.0
        tie = 0
        j = i
        while j < len(rows) and rows[j].t == t:
            r = rows[j]
            gold = r.sym == 2
            if pending >= 0 or t < busy or r.decision < busy:
                code = 6
            elif day == halted or losses[wk] >= 2 or pnl >= 15:
                code = 7
            elif (not gold and used == slot) or (pnl > 0.005 and (not gold or policy == 0)):
                code = 8
            elif gold and (
                r.decision // DAY == halted or (r.guard and r.decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r.invalid:
                code = r.invalid
            else:
                room = allowance(cash, peak, cash if gold else fx, peak if gold else high, D)
                if r.risk > room or room <= 0:
                    code = 5
                else:
                    q = quality(r.stretch, r.load, r.est, room, shift[r.bucket])
                    if q < minimum(filt, r.stretch, 1.0 - cash / peak, pnl):
                        code = 10
                    else:
                        code = 11
                        if best >= 0:
                            collisions += 1
                        ratio = r.risk / room
                        if q > top or (
                            q == top and (ratio < fraction or (ratio == fraction and r.tie < tie))
                        ):
                            top = q
                            fraction = ratio
                            tie = r.tie
                            best = j
            reasons[j] = code
            j += 1
        if best >= 0:
            reasons[best] = 0
            pending = best
            picks[count] = best
            count += 1
            if rows[best].sym != 2:
                used = slot
        i = j
    return count, collisions


@njit(cache=True)
def metrics(rows, picks, n, reasons, anchor, collisions, result):
    week = np.zeros(N)
    adds = np.zeros(N)
    seen = np.zeros(N, np.int8)
    peak = add_peak = 400.0
    net = dd = add = add_dd = 0.0
    a = 0
    for i in range(n):
        r = rows[picks[i]]
        w = (r.ex // DAY + 3) // 7 - FIRST
        week[w] += r.net
        seen[w] = 1
        net += r.net
        peak = max(peak, 400.0 + net)
        dd = max(dd, 1.0 - (400.0 + net) / peak)
        result[15] += r.swap
        result[23] += max(0.0, r.net)
        result[24] += min(0.0, r.net)
        result[25] = min(result[25], r.net)
        if r.sym == 2:
            result[19] += r.net
            continue
        result[18] += 1
        result[20 + r.sym] += r.net
        result[5] += r.late
        result[6] += r.swap != 0.0
        result[7 if r.ex < YEAR[4] else 8] += r.net
        result[9] += r.net
        while a < len(anchor) and anchor[a].ex <= r.ex:
            z = anchor[a]
            adds[(z.ex // DAY + 3) // 7 - FIRST] += z.net
            add += z.net
            add_peak = max(add_peak, 400.0 + add)
            add_dd = max(add_dd, 1.0 - (400.0 + add) / add_peak)
            a += 1
        adds[w] += r.net
        add += r.net
        add_peak = max(add_peak, 400.0 + add)
        add_dd = max(add_dd, 1.0 - (400.0 + add) / add_peak)
    for k in range(a, len(anchor)):
        z = anchor[k]
        adds[(z.ex // DAY + 3) // 7 - FIRST] += z.net
        add += z.net
        add_peak = max(add_peak, 400.0 + add)
        add_dd = max(add_dd, 1.0 - (400.0 + add) / add_peak)
    result[0] = net
    result[1] = 100.0 * dd
    result[4] = n
    result[10] = result[5]
    result[11] = result[6]
    result[12] = add
    result[13] = 100.0 * add_dd
    result[22] = collisions
    dry = 0
    for w in range(N):
        result[2] += week[w] > 0.005
        result[3] += week[w] < -0.005
        result[14] += adds[w] > 0.005
        dry = 0 if week[w] > 0.005 else dry + 1
        result[16] = max(result[16], dry)
        result[17] += seen[w] == 0
    for code in reasons:
        if code:
            result[BASE_FIELDS + code - 1] += 1


@njit(cache=True)
def batch(rows, anchor, weekly, policies, width):
    out = np.zeros((3 * 3 * policies * 18, width))
    reasons = np.empty(len(rows), np.int8)
    picks = np.empty(len(rows), np.int32)
    shifts = eligible(rows)
    k = 0
    for mode in range(3):
        for filt in range(3):
            for policy in range(policies):
                for D in range(5, 23):
                    count, cross = decide(
                        rows, shifts, mode, filt, policy, D, weekly, reasons, picks
                    )
                    metrics(rows, picks, count, reasons, anchor, cross, out[k])
                    k += 1
    return out


def compare(rows, *params):
    chosen, skip = reference(rows, *params)
    reasons = np.empty(len(rows), np.int8)
    picks = np.empty(len(rows), np.int32)
    n, cross = decide(rows, eligible(rows), *params, reasons, picks)
    if chosen != picks[:n].tolist() or not np.array_equal(skip, reasons):
        raise ValueError(f"replay discrepancy at {np.flatnonzero(skip != reasons)[:1]}")
    output = np.zeros(len(FIELDS))
    metrics(rows, picks, n, reasons, rows[:0], cross, output)
    for key, value in oracle_metrics(rows[chosen]).items():
        if abs(output[FIELDS.index(key)] - value) > 1e-8:
            raise ValueError(f"metric discrepancy {key}")
    return chosen, reasons
