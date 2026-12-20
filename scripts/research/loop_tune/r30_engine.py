"""R30 IS account. Native priority and fixed-size FX with optional risk headroom."""

import numpy as np
from numba import njit
from numba.extending import register_jitable

from . import harvest_r29_fast as prior, harvest_r29_grid as grid
from .harvest_r29_replay import HOUR, DAY, YEAR, DTYPE
from .harvest_r29_scoring import allowance, adjustment, minimum, quality
from . import run_harvest_r29 as shared

ARMS = ("priority", "reserve")
FIELDS = prior.FIELDS + ("downshift", "gold_selected", "risk_reject_fx", "eligible_gold_contests")


def align(*levels):
    """A profile changes the tie digest. Align by economic identity before simulating."""
    if len(levels) != 3:
        raise ValueError("three tiers required")

    def order(a):
        return np.lexsort((a["session"], a["side"], a["decision"], a["sym"], a["t"]))

    base = levels[0]
    if base.dtype != DTYPE or (np.diff(base["t"]) < 0).any():
        raise ValueError("unordered events")
    out = np.empty((3, len(base)), dtype=DTYPE)
    out[0] = base
    keys = ["t", "sym", "decision", "side", "session"]
    idx = order(base)
    ids = base[keys][idx]
    if (ids[1:] == ids[:-1]).any():
        raise ValueError("ambiguous event")
    for rank, level in enumerate(levels[1:], 1):
        if level is base:
            out[rank] = base
            continue
        perm = order(level)
        if not np.array_equal(ids, level[keys][perm]):
            raise ValueError("unaligned FX profiles")
        out[rank, idx] = level[perm]
    return out


@register_jitable
def room(cash, peak, sleeve, high, D, adaptive):
    limit = allowance(cash, peak, sleeve, high, D)
    if adaptive:
        floor = (100 - D) / 100
        return min(limit, max(0.0, min(cash - floor * peak, sleeve - floor * high)) / 2.5)
    return limit


@njit(cache=True)
def decide(stack, shifts, mode, filt, policy, D, weekly, adaptive, why, tiers, picks):
    cash = peak = fx = high = 400.0
    profits = np.zeros(prior.N)
    losses = np.zeros(prior.N, np.int32)
    sums = np.zeros(4)
    counts = np.zeros(4, np.int64)
    fitted = cursor = 0
    pending = used = halted = busy = last_loss = -1
    i = n = cross = down = metals = cap = contests = 0
    size = stack.shape[1]
    events = stack.reshape(-1)
    span = min(D, 15) / 100.0
    while i < size:
        t = stack[0, i].t
        if pending >= 0 and events[pending].known < t:
            pos = events[pending]
            cash += pos.net
            peak = max(peak, cash)
            if pos.sym != 2:
                fx += pos.net
                high = max(high, fx)
            wk = (pos.ex // DAY + 3) // 7 - prior.FIRST
            profits[wk] += pos.net
            if pos.net < 0:
                losses[wk] += 1
                last_loss = pos.ex
                halted = pos.ex // DAY
            busy = pos.ex + HOUR // 2
            pending = -1
        day = t // DAY
        wk = (day + 3) // 7 - prior.FIRST
        slot = wk if weekly else day
        while fitted < 5 and t >= YEAR[fitted + 1]:
            fitted += 1
            if mode == 2 and fitted >= 2:
                while cursor < n:
                    prev = events[picks[cursor]]
                    if prev.known >= YEAR[fitted] or prev.ex >= YEAR[fitted]:
                        break
                    counts[prev.bucket] += 1
                    sums[prev.bucket] += prev.net / prev.risk
                    cursor += 1
        dd = 1.0 - cash / peak
        level = max(dd, 1.0 - fx / high)
        step = (int(level >= span / 3) + int(level >= 2 * span / 3)) if adaptive else 0
        j = i
        leader = -1
        top = -1.0
        fraction = 0.0
        tie = 0
        eligible_fx = False
        while j < size and stack[0, j].t == t:
            metal = stack[0, j].sym == 2
            rank = 0 if metal else step
            tiers[j] = rank
            r = stack[rank, j]
            if pending >= 0 or t < busy or r.decision < busy:
                code = 6
            elif day == halted or losses[wk] >= 2 or profits[wk] >= 15:
                code = 7
            elif (not metal and slot == used) or (
                profits[wk] > 0.005 and (not metal or policy == 0)
            ):
                code = 8
            elif metal and (
                r.decision // DAY == halted or (r.guard and r.decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r.invalid:
                code = r.invalid
            else:
                limit = room(
                    cash,
                    peak,
                    cash if metal else fx,
                    peak if metal else high,
                    D,
                    adaptive and not metal,
                )
                if limit <= 0 or r.risk > limit:
                    code = 5
                    cap += int(not metal)
                else:
                    shift = 0.0
                    if mode == 1:
                        shift = shifts[rank, fitted, r.bucket]
                    if mode == 2:
                        shift = adjustment(counts[r.bucket], sums[r.bucket])
                    q = 101.0 if metal else quality(r.stretch, r.load, r.est, limit, shift)
                    if not metal and q < minimum(filt, r.stretch, dd, profits[wk]):
                        code = 10
                    else:
                        eligible_fx = eligible_fx or not metal
                        code = 11
                        cross += int(leader >= 0)
                        ratio = r.risk / limit
                        if q > top or (
                            q == top and (ratio < fraction or (ratio == fraction and r.tie < tie))
                        ):
                            top = q
                            fraction = ratio
                            tie = r.tie
                            leader = j
            why[j] = code
            j += 1
        if leader >= 0:
            why[leader] = 0
            pending = leader + size * tiers[leader]
            picks[n] = pending
            n += 1
            if events[pending].sym == 2:
                metals += 1
                contests += int(eligible_fx)
            else:
                used = slot
                down += int(events[pending].risk < stack[0, leader].risk)
        i = j
    return n, cross, down, metals, cap, contests


def fitted(stack):
    return np.stack([prior.eligible(row) for row in stack])


def choose(stack, p, adaptive):
    n = stack.shape[1]
    codes = np.empty(n, np.int8)
    tiers = np.empty(n, np.int8)
    picks = np.empty(n, np.int32)
    count, *_ = decide(stack, fitted(stack), *p, adaptive, codes, tiers, picks)
    return picks[:count] % n, codes, tiers


@njit(cache=True)
def batch(stack, shifts, anchor, weekly, policies, adaptive, width):
    n = stack.shape[1]
    out = np.zeros((162 * policies, width))
    codes = np.empty(n, np.int8)
    tiers = np.empty(n, np.int8)
    picks = np.empty(n, np.int32)
    k = 0
    for mode in range(3):
        for filt in range(3):
            for policy in range(policies):
                for D in range(5, 23):
                    count, cross, down, metals, cap, contests = decide(
                        stack, shifts, mode, filt, policy, D, weekly, adaptive, codes, tiers, picks
                    )
                    prior.metrics(stack.reshape(-1), picks, count, codes, anchor, cross, out[k])
                    out[k, -4] = down
                    out[k, -3] = metals
                    out[k, -2] = cap
                    out[k, -1] = contests
                    k += 1
    return out


def ladder_ids(i):
    rank = ("tight", "standard", "wide").index(grid.GRID[i][3])
    return tuple(i - 2 * min(tier, rank) for tier in range(3))


def batches(i):
    streams = [shared.batches(k) for k in ladder_ids(i)]
    for levels in zip(*streams, strict=True):
        fx = align(*(x[0] for x in levels))
        gold, anchor = levels[0][1:]
        joint = align(*(shared.replay.merge(x[0], gold) for x in levels))
        yield fx, joint, anchor


def calculate(i, adaptive):
    out = np.empty((grid.FULL_ROWS, len(FIELDS)))
    for j, (fx, joint, anchor) in enumerate(batches(i)):
        for stack, start, end, policies in (
            (fx, 0, grid.FX_ROWS, 1),
            (joint, grid.FX_ROWS, grid.FULL_ROWS, 2),
        ):
            out[start + j : end : 10] = batch(
                stack,
                fitted(stack),
                anchor,
                grid.GRID[i][-1] == "weekly",
                policies,
                adaptive,
                len(FIELDS),
            )
    cols = {k: out[:, j] for j, k in enumerate(FIELDS)}
    if not np.allclose(
        cols["fx_net"] + cols["gold_net"], cols["net"], rtol=0, atol=1e-8
    ) or not np.allclose(cols["fx_net"], cols["early"] + cols["recent"], rtol=0, atol=1e-8):
        raise ValueError("reconciliation failure")
    if (cols["trades"] != cols["fx_trades"] + cols["gold_selected"]).any():
        raise ValueError("fill count discrepancy")
    return cols
