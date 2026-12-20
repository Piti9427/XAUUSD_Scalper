"""Chronological R31 scalar account with shared safety brakes and optional separate locks."""

from collections import Counter, defaultdict
from itertools import groupby

import numpy as np
import pandas as pd

from .harvest_r21 import DAY, HOUR, week
from .harvest_r29_scoring import allowance, minimum, quality
from .r30_reference import _observations, _snapshot
from .weekly_challengers import ZERO_WEEK_EPS, split_bounds

# Detailed first-block reasons map back to the original R29/R30 summary codes.
REASONS = (
    "chosen",
    "warmup",
    "session",
    "no_open",
    "friction",
    "cap",
    "occupied",
    "cooldown",
    "daily_loss",
    "weekly_losses",
    "weekly_target",
    "fx_pace",
    "shared_lock",
    "gold_lock",
    "fx_lock",
    "native_day",
    "native_guard",
    "filter",
    "outranked",
)
CODES = (0, 1, 2, 3, 4, 5, 6, 6, 7, 7, 7, 8, 8, 8, 8, 9, 9, 10, 11)
_REASON = {name: i for i, name in enumerate(REASONS)}


def _executed(labels, row):
    # The USD 40 observation cap applies only to the all-eligible population.
    value = (
        int(row["ex"]),
        int(row["known"]),
        int(row["bucket"]),
        float(row["net"]),
        float(row["risk"]),
    )
    for records in labels:
        records.append(value)


def account(stack, p, split, adaptive, history=None):
    """Return choices, legacy codes, tiers, annual snapshots, labels and detailed reasons.

    Policies 0 and 1 lock on shared weekly profit. Policies 2 and 3 use
    each sleeve's own weekly result. Odd policies let gold continue.
    All four keep the same shared weekly and daily safety limits.
    """
    mode, filt, policy, limit, weekly = p
    lo, hi = split_bounds(split)
    if mode not in (0, 1, 2) or filt not in (0, 1, 2) or policy not in (0, 1, 2, 3):
        raise ValueError("unknown account policy")
    if (
        stack.ndim != 2
        or len(stack) != 3
        or np.any(np.diff(stack[0]["t"]) < 0)
        or np.any(stack["t"] < lo.value)
        or np.any(stack["ex"] >= hi.value)
        or (history and (split != "oos" or len(history) != 3))
        or any(x[0] >= lo.value for group in history or () for x in group)
    ):
        raise ValueError("invalid split history")
    labels = [list(group) for group in history] if history else [[], [], []]
    if mode == 1:
        for records, tier in zip(labels, stack, strict=True):
            records.extend(_observations(tier))
    if mode == 2 and not labels[0] == labels[1] == labels[2]:
        raise ValueError("executed history must share one path")

    balances = [400.0, 400.0]
    peaks = balances.copy()
    days, slots = set(), set()
    pnl = defaultdict(float)
    by_sleeve = defaultdict(float)
    losses = Counter()
    pending = None
    after = last_loss = -1
    entered = []
    reasons = np.zeros(stack.shape[1], np.int8)
    tiers = np.zeros_like(reasons)
    snapshots = {}
    span = min(limit, 15) / 100
    floor = (100 - limit) / 100
    times = stack[0]["t"]
    years = pd.to_datetime(times, utc=True, unit="ns").year.to_numpy()
    for t, items in groupby(range(len(times)), key=lambda i: int(times[i])):
        if pending is not None and pending["known"] < t:
            ex = int(pending["ex"])
            exited = week(ex)
            gold = pending["sym"] == 2
            amount = pending["net"]
            for leg in range(1 if gold else 2):
                balances[leg] += amount
                peaks[leg] = max(peaks[leg], balances[leg])
            pnl[exited] += amount
            by_sleeve[exited, gold] += amount
            if amount < 0:
                days.add(ex // DAY)
                losses[exited] += 1
                last_loss = ex
            if mode == 2:
                _executed(labels, pending)
            pending = None
            after = ex + HOUR // 2

        wk = week(t)
        slot = wk if weekly else t // DAY
        dd = 1 - balances[0] / peaks[0]
        level = max(dd, 1 - balances[1] / peaks[1])
        step = int(level >= span / 3) + int(level >= 2 * span / 3)
        options = []
        for i in items:
            year = int(years[i])
            if year not in snapshots:
                fit = mode != 0 and (split == "oos" or year >= lo.year + 2)
                snapshots[year] = _snapshot(labels, year, bool(fit))
            metal = stack[0, i]["sym"] == 2
            rank = step if adaptive and not metal else 0
            tiers[i] = rank
            r = stack[rank, i]
            decision = int(r["decision"])
            lockable = not metal or policy in (0, 2)
            if pending is not None:
                reason = "occupied"
            elif min(t, decision) < after:
                reason = "cooldown"
            elif t // DAY in days:
                reason = "daily_loss"
            elif losses[wk] >= 2:
                reason = "weekly_losses"
            elif pnl[wk] >= 15:
                reason = "weekly_target"
            elif not metal and slot in slots:
                reason = "fx_pace"
            elif lockable and policy < 2 and pnl[wk] > ZERO_WEEK_EPS:
                reason = "shared_lock"
            elif lockable and policy >= 2 and by_sleeve[wk, metal] > ZERO_WEEK_EPS:
                reason = "gold_lock" if metal else "fx_lock"
            elif metal and decision // DAY in days:
                reason = "native_day"
            elif metal and r["guard"] and decision - last_loss < 8 * HOUR:
                reason = "native_guard"
            elif r["invalid"]:
                reason = REASONS[int(r["invalid"])]
            else:
                leg = 0 if metal else 1
                room = allowance(balances[0], peaks[0], balances[leg], peaks[leg], limit)
                if adaptive and not metal:
                    left = min(b - floor * h for b, h in zip(balances, peaks, strict=True))
                    room = min(room, max(0.0, left) / 2.5)
                if not 0 < r["risk"] <= room:
                    reason = "cap"
                else:
                    score = (
                        101.0
                        if metal
                        else quality(
                            r["stretch"],
                            r["load"],
                            r["est"],
                            room,
                            snapshots[year]["adjustments"][rank][r["bucket"]],
                        )
                    )
                    if not metal and score < minimum(filt, r["stretch"], dd, pnl[wk]):
                        reason = "filter"
                    else:
                        options.append((-score, r["risk"] / room, r["tie"], i))
                        reason = "outranked"
            reasons[i] = _REASON[reason]
        if options:
            idx = min(options)[-1]
            reasons[idx] = _REASON["chosen"]
            entered.append(idx)
            pending = stack[tiers[idx], idx]
            if pending["sym"] != 2:
                slots.add(slot)
    if mode == 2 and pending is not None:
        _executed(labels, pending)
    codes = np.take(np.asarray(CODES, dtype=np.int8), reasons)
    return np.asarray(entered, dtype=np.int64), codes, tiers, snapshots, labels, reasons
