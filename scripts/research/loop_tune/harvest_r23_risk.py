"""R23 B-only research admission from realized equity. All fills use the frozen R22 model."""

from __future__ import annotations

from collections import Counter
import math

from . import harvest_r22 as r22
from .harvest_r21 import DAY, HOUR, week
from .weekly_challengers import MAX_RISK_PCT, START_EQUITY

POLICIES = ("linear", "staged", "weekly")


def _reached(dd: float, threshold: float) -> bool:
    # Equal decimal thresholds can differ by a few ULPs after division and subtraction.
    return dd >= threshold or math.isclose(dd, threshold, rel_tol=0, abs_tol=1e-14)


def budget(policy: str, balance: float, peak: float) -> float:
    """Maximum planned loss in USD for one minimum lot. Gaps can exceed this reserve."""
    if policy not in POLICIES:
        raise ValueError("unknown R23 policy")
    if not math.isfinite(balance) or not math.isfinite(peak) or peak <= 0 or balance > peak:
        raise ValueError("invalid realized balance or peak")
    if balance <= 0:
        return 0.0
    dd = 1 - balance / peak
    if policy == "linear":
        fraction = max(0.01, 0.04 - 0.03 * dd / 0.12)
    elif _reached(dd, 0.15):
        fraction = 0.01
    elif _reached(dd, 0.10):
        fraction = 0.015
    elif _reached(dd, 0.05):
        fraction = 0.03
    else:
        fraction = 0.06
    room = max(0.0, balance - 0.78 * peak)
    return min(fraction * balance, room, MAX_RISK_PCT * balance)


def replay(candidates, tapes, costs, scenario, policy):
    """Keep R22 g6 brakes and cooldown. Only a completed B trade can change the budget."""
    if policy == "g6":
        return r22.replay("B", candidates, tapes, costs, scenario, policy)
    if policy not in POLICIES:
        raise ValueError("unknown R23 policy")
    balance = peak = START_EQUITY
    losses, pnl, skips = Counter(), Counter(), Counter()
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
        if when // DAY in halted or losses[wk] >= 2 or pnl[wk] >= 15:
            skips["brake"] += 1
            continue
        # Counter retains the key after a zero-net exit, including a carried position.
        if policy == "weekly" and wk in pnl and _reached(1 - balance / peak, 0.05):
            skips["weekly_dd"] += 1
            continue
        row = r22.fill(
            "B",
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
