"""Research admission based on earlier realized exits. Never modify 5751 orders."""

import math
from collections import Counter

from . import harvest_r22 as engine
from .harvest_r21 import DAY, HOUR, week
from .weekly_challengers import MAX_RISK_PCT, START_EQUITY

# (minimum fraction of smaller account, portfolio drawdown where it is reached)
POLICIES = {"gentle": (0.025, 0.22), "balanced": (0.015, 0.18), "early": (0.01, 0.14)}


def budget(policy, balance, peak, combined, combined_peak):
    """Reduce planned risk continuously. Neither account can subsidize the other."""
    if policy not in POLICIES:
        raise ValueError("unknown R24 policy")
    for cash, high in ((balance, peak), (combined, combined_peak)):
        if not math.isfinite(cash) or not math.isfinite(high) or high <= 0 or cash > high:
            raise ValueError("invalid realized balance or peak")
        if cash <= 0:
            return 0.0
    floor, limit = POLICIES[policy]
    progress = min(1.0, (1.0 - combined / combined_peak) / limit)
    rate = 0.06 + (floor - 0.06) * progress
    return max(
        0.0,
        min(
            min(rate, MAX_RISK_PCT) * min(balance, combined),
            balance - 0.78 * peak,
            combined - 0.78 * combined_peak,
        ),
    )


def replay(candidates, tapes, costs, scenario, policy, anchors=(), *, trace=None):
    """Use an empty anchor stream for a genuinely independent B replay.

    The simulated B position is single and blocks entries through its cooldown.
    At the next eligible decision, merge its exit with the anchor exits since
    the prior decision in the same order as the R21 closed-equity score.
    """
    if policy not in POLICIES:
        raise ValueError("unknown R24 policy")
    stream = sorted(anchors, key=lambda t: t.exit_ns)
    if any(t.symbol != "5751" or t.exit_ns < t.entry_ns for t in stream):
        raise ValueError("invalid anchor stream")
    balance = peak = combined = combined_peak = START_EQUITY
    cursor = 0
    losses, pnl, skips = Counter(), Counter(), Counter()
    halted = set()
    ledger = []
    pending = None
    previous = None
    for when, sym, side, sl, tp in candidates:
        if previous is not None and when < previous:
            raise ValueError("nonchronological order")
        previous = when
        if pending is not None and when < pending.exit_ns + HOUR // 2:
            skips["busy_cooldown"] += 1
            continue
        settled = []
        # A same-time anchor exit cannot be assumed to precede this decision.
        while cursor < len(stream) and stream[cursor].exit_ns < when:
            settled.append(stream[cursor])
            cursor += 1
        if pending is not None:
            settled.append(pending)
            balance += pending.net
            peak = max(peak, balance)
            exit_week = week(pending.exit_ns)
            pnl[exit_week] += pending.net
            if pending.net < 0:
                losses[exit_week] += 1
            if pending.net < 0 or pending.reason == "DAILY":
                halted.add(pending.exit_ns // DAY)
            pending = None
        for trade in sorted(settled, key=lambda t: (t.exit_ns, t.symbol)):
            combined += trade.net
            combined_peak = max(combined_peak, combined)
        wk = week(when)
        if when // DAY in halted or losses[wk] >= 2 or pnl[wk] >= 15:
            skips["brake"] += 1
            continue
        allowance = budget(policy, balance, peak, combined, combined_peak)
        if trace is not None:
            trace.append(
                dict(
                    when=when,
                    symbol=sym,
                    balance=balance,
                    peak=peak,
                    combined=combined,
                    combined_peak=combined_peak,
                    allowance=allowance,
                )
            )
        row = engine.fill(
            "B", when, side, sl, tp, tapes[sym], costs[sym], scenario, balance, allowance
        )
        if isinstance(row, str):
            skips[row] += 1
        else:
            ledger.append(row)
            pending = row
    return ledger, dict(skips)
