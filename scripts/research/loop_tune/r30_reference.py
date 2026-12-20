"""Independent scalar R30 admission and annual training for aligned event tiers."""

from collections import Counter, defaultdict
from itertools import groupby

import numpy as np
import pandas as pd

from .harvest_r21 import DAY, HOUR, week
from .harvest_r29_scoring import allowance, minimum, quality, training
from .weekly_challengers import split_bounds


def _observations(rows):
    return [
        (int(r["ex"]), int(r["known"]), int(r["bucket"]), float(r["net"]), float(r["risk"]))
        for r in rows
        if not r["invalid"] and 0 < r["risk"] <= 40
    ]


def _snapshot(labels, year, fit):
    cut = pd.Timestamp(year, 1, 1, tz="UTC").value
    counts, adjustments = [], []
    for records in labels:
        prior = [r for r in records if max(r[:2]) < cut]
        freq = Counter(x[2] for x in prior)
        counts.append([freq[i] for i in range(4)])
        adjustments.append(training(prior, cut) if fit else (0.0,) * 4)
    return dict(fit=fit, counts=counts, adjustments=adjustments)


def account(stack, p, split, adaptive, history=None):
    """Return base indices, reasons, selected profile per event, annual fits and labels."""
    mode, filt, policy, limit, weekly = p
    lo, hi = split_bounds(split)
    if (
        stack.ndim != 2
        or len(stack) != 3
        or not stack.shape[1]
        or np.any(np.diff(stack[0]["t"]) < 0)
        or stack["t"].min() < lo.value
        or stack["ex"].max() >= hi.value
        or (history and (split != "oos" or len(history) != 3))
        or any(x[0] >= lo.value for group in history or () for x in group)
    ):
        raise ValueError("invalid split history")
    labels = [list(x) for x in history] if history else [[], [], []]
    if mode == 1:
        for records, tier in zip(labels, stack):
            records.extend(_observations(tier))
    if mode == 2 and not labels[0] == labels[1] == labels[2]:
        raise ValueError("executed history must share one path")
    peaks = [400.0, 400.0]
    balances = peaks.copy()
    days, slots = set(), set()
    pnl = defaultdict(float)
    losses = Counter()
    pending = None
    after = last_loss = -1
    entered = []
    codes = np.zeros(stack.shape[1], np.int8)
    tiers = np.zeros_like(codes)
    snapshots = {}
    span = min(limit, 15) / 100
    floor = (100 - limit) / 100
    for t, items in groupby(range(stack.shape[1]), key=lambda i: int(stack[0, i]["t"])):
        if pending is not None and pending["known"] < t:
            ex = int(pending["ex"])
            for leg in range(1 if pending["sym"] == 2 else 2):
                balances[leg] += pending["net"]
                peaks[leg] = max(peaks[leg], balances[leg])
            pnl[week(ex)] += pending["net"]
            if pending["net"] < 0:
                days.add(ex // DAY)
                losses[week(ex)] += 1
                last_loss = ex
            if mode == 2:
                for records in labels:
                    records.extend(_observations([pending]))
            pending = None
            after = ex + HOUR // 2
        year = pd.Timestamp(t, unit="ns", tz="UTC").year
        if year not in snapshots:
            fit = mode != 0 and (split == "oos" or year >= lo.year + 2)
            snapshots[year] = _snapshot(labels, year, bool(fit))
        wk = week(t)
        slot = wk if weekly else t // DAY
        dd = 1 - balances[0] / peaks[0]
        level = max(dd, 1 - balances[1] / peaks[1])
        step = int(level >= span / 3) + int(level >= 2 * span / 3)
        options = []
        for i in items:
            metal = stack[0, i]["sym"] == 2
            rank = step if adaptive and not metal else 0
            tiers[i] = rank
            r = stack[rank, i]
            decision = int(r["decision"])
            if pending is not None or min(t, decision) < after:
                code = 6
            elif t // DAY in days or losses[wk] >= 2 or pnl[wk] >= 15:
                code = 7
            elif (not metal and slot in slots) or (pnl[wk] > 0.005 and (not metal or not policy)):
                code = 8
            elif metal and (
                decision // DAY in days or (r["guard"] and decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r["invalid"]:
                code = int(r["invalid"])
            else:
                leg = 0 if metal else 1
                room = allowance(balances[0], peaks[0], balances[leg], peaks[leg], limit)
                if adaptive and not metal:
                    left = min(b - floor * h for b, h in zip(balances, peaks))
                    room = min(room, max(0.0, left) / 2.5)
                if room <= 0 or r["risk"] > room:
                    code = 5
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
                        code = 10
                    else:
                        options.append((-score, r["risk"] / room, r["tie"], i))
                        code = 11
            codes[i] = code
        if options:
            idx = min(options)[-1]
            codes[idx] = 0
            entered.append(idx)
            pending = stack[tiers[idx], idx]
            if pending["sym"] != 2:
                slots.add(slot)
    # A final trade may settle after the last decision. Annual cuts still gate availability.
    if mode == 2 and pending is not None:
        for records in labels:
            records.extend(_observations([pending]))
    return np.asarray(entered, dtype=np.int64), codes, tiers, snapshots, labels
