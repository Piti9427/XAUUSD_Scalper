"""R26 single-position H1 and native admission. Realized cash only, no resizing."""

from collections import Counter
from dataclasses import replace
import math

from .harvest_r21 import DAY, HOUR, week
from .harvest_r22 import fill
from .harvest_r25_portfolio import PACES, events
from .weekly_challengers import MAX_RISK_PCT, START_EQUITY, ZERO_WEEK_EPS


def budget(balance, peak, sleeve, sleeve_peak):
    """Maximum unscaled risk after reserving an additional 25% for adverse fills."""
    for cash, high in ((balance, peak), (sleeve, sleeve_peak)):
        if not math.isfinite(cash) or not math.isfinite(high) or high <= 0 or cash > high:
            raise ValueError("invalid realized balance or peak")
    dd = 1 - balance / peak
    rate = max(0.01, 0.04 - 0.03 * dd / 0.12)
    planned = min(
        min(MAX_RISK_PCT, rate) * min(balance, sleeve),
        balance - 0.85 * peak,
        sleeve - 0.85 * sleeve_peak,
    )
    return max(0.0, planned) / 1.25


def replay(intraday, tapes, costs, scenario, pace, anchors=(), risks=None, *, trace=None):
    """Share portfolio brakes between native and H1. Only H1 consumes a pacing slot."""
    if pace not in PACES:
        raise ValueError("unknown R26 pace")
    risks = {} if risks is None else risks
    balance = peak = sleeve = sleeve_peak = START_EQUITY
    halted, used = set(), set()
    losses, pnl, skips = Counter(), Counter(), Counter()
    ledger = []
    pending = None
    for when, leg, sym, order in events((), intraday, anchors):
        if pending is not None:
            old_leg, trade = pending
            if when < trade.exit_ns + HOUR // 2:
                skips[leg + "/busy_cooldown"] += 1
                continue
            balance += trade.net
            peak = max(peak, balance)
            if old_leg == "intraday":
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
            allowance = budget(balance, peak, balance, peak)
            planned = risks.get(when)
            if (
                order.symbol != "5751"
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
            if costs[sym].verified is not True:
                raise ValueError("unverified symbol in portfolio")
            allowance = budget(balance, peak, sleeve, sleeve_peak)
            _, _, side, sl, tp = order
            row = fill(
                "A", when, side, sl, tp, tapes[sym], costs[sym], scenario, balance, allowance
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
