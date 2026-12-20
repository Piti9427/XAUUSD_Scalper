"""Single-position research router for native, H4 and H1 entries."""

import math
from collections import Counter
from dataclasses import replace
from heapq import merge

from .harvest_r21 import DAY, HOUR, week
from .harvest_r22 import fill
from .harvest_r24_risk import budget
from .weekly_challengers import START_EQUITY, ZERO_WEEK_EPS

POLICIES = ("gentle", "balanced")
PACES = ("daily", "weekly")


def events(h4, intraday, anchors):
    """Break exact-time ties by native first, then H4, then H1, then symbol."""
    native = ((t.entry_ns, 0, "5751", t) for t in anchors)
    swing = ((o[0], 1, o[1], o) for o in h4)
    day = ((o[0], 2, o[1], o) for o in intraday)
    previous = None
    for when, priority, sym, order in merge(native, swing, day, key=lambda x: x[:3]):
        key = (when, priority, sym)
        if previous is not None and key < previous:
            raise ValueError("orders must be chronological")
        previous = key
        yield when, ("native", "h4", "intraday")[priority], sym, order


def replay(
    h4, intraday, tapes, costs, scenario, policy, pace, anchors=(), risks=None, *, trace=None
):
    """Replay the supplied native opportunities without regenerating rejected orders.

    The exit and net of an accepted position affect sizing only after settlement
    and cooldown. The two new strategies share a second risk limit on their own
    closed equity, so profits of the native stream cannot bankroll their losses.
    """
    if policy not in POLICIES or pace not in PACES:
        raise ValueError("unknown portfolio policy")
    risks = {} if risks is None else risks
    balance = peak = sleeve = sleeve_peak = START_EQUITY
    halted, used = set(), set()
    losses, pnl, skips = Counter(), Counter(), Counter()
    ledger = []
    pending = None
    for when, leg, sym, order in events(h4, intraday, anchors):
        if pending is not None:
            old_leg, trade = pending
            if when < trade.exit_ns + HOUR // 2:
                skips[leg + "/busy_cooldown"] += 1
                continue
            balance += trade.net
            peak = max(peak, balance)
            if old_leg != "native":
                sleeve += trade.net
                sleeve_peak = max(sleeve_peak, sleeve)
            wk = week(trade.exit_ns)
            pnl[wk] += trade.net
            if trade.net < 0:
                losses[wk] += 1
            if trade.net < 0 or trade.reason == "DAILY":
                halted.add(trade.exit_ns // DAY)
            pending = None
        wk = week(when)
        if when // DAY in halted or losses[wk] >= 2 or pnl[wk] >= 15:
            skips[leg + "/brake"] += 1
            continue
        slot = when // DAY if pace == "daily" else wk
        if leg == "intraday" and (slot in used or pnl[wk] > ZERO_WEEK_EPS):
            skips[leg + "/pace"] += 1
            continue
        if leg == "native":
            allowance = budget(policy, balance, peak, balance, peak)
            planned = risks.get(when)
            if (
                sym != "5751"
                or order.symbol != "5751"
                or planned is None
                or not math.isfinite(planned)
                or planned <= 0
            ):
                row = "unknown_risk"
            elif planned > allowance:
                row = "cap"
            else:
                row = replace(order, risk=planned)
        else:
            if not costs[sym].verified:
                raise ValueError("unverified symbol in portfolio")
            allowance = budget(policy, sleeve, sleeve_peak, balance, peak)
            _, _, side, sl, tp = order
            row = fill(
                "B" if leg == "h4" else "A",
                when,
                side,
                sl,
                tp,
                tapes[sym],
                costs[sym],
                scenario,
                balance,
                allowance,
            )
        if trace is not None:
            trace.append(
                dict(
                    when=when,
                    leg=leg,
                    symbol=sym,
                    balance=balance,
                    peak=peak,
                    sleeve=sleeve,
                    sleeve_peak=sleeve_peak,
                    allowance=allowance,
                    decision=row if isinstance(row, str) else "filled",
                )
            )
        if isinstance(row, str):
            skips[leg + "/" + row] += 1
            continue
        if leg == "intraday":
            used.add(slot)
        pending = (leg, row)
        ledger.append(pending)
    return ledger, dict(skips)
