"""Memoize fixed-lot H1 fills across R28 standalone portfolios on a frozen tape."""

from collections import Counter
from dataclasses import replace

import numpy as np

from .harvest_r21 import DAY, HOUR, week
from .harvest_r22 import fill
from .harvest_r26_risk import PACES, budget
from .weekly_challengers import MAX_RISK_PCT, START_EQUITY, ZERO_WEEK_EPS


class Replay:
    """One market and cost view. Every replay starts with fresh account state."""

    def __init__(self, tapes, costs, scenario):
        self._costs = dict(costs)
        self._scenario = scenario
        self._cache = {}
        self._tapes = {}
        for symbol, tape in tapes.items():
            times, bars = tape.times.copy(), tape.ohlc.copy()
            o, high, low, close = bars.T
            if (
                tape.step != HOUR
                or len(times) != len(bars)
                or (np.diff(times) <= 0).any()
                or not np.isfinite(bars).all()
                or (low <= 0).any()
                or (low > np.minimum(o, close)).any()
                or (high < np.maximum(o, close)).any()
            ):
                raise ValueError("expected ordered positive H1 OHLC")
            times.flags.writeable = bars.flags.writeable = False
            self._tapes[symbol] = replace(tape, times=times, ohlc=bars)

    def _fill(self, order, cash, limit):
        cached = self._cache.get(order)
        if cached is not None:
            threshold, result = cached
            if result != "cap":
                # Only pre-entry risk determines admission. No exit fields enter this test.
                return "cap" if threshold is not None and threshold > limit else result
            if limit <= threshold:
                return "cap"
        when, sym, side, sl, tp = order
        cost = self._costs[sym]
        if cost.verified is not True:
            raise ValueError("unverified symbol in portfolio")
        row = fill("A", when, side, sl, tp, self._tapes[sym], cost, self._scenario, cash, limit)
        if isinstance(row, str):
            # Session, missing-open and friction rejections precede the balance check.
            threshold = limit if row == "cap" else None
        else:
            # Before the 16 UTC deadline an unhit stop bounds each adverse mark
            # by SL risk. For JPY the loss-side conversion denominator is at least
            # min(entry, slipped stop). Admitted risk is <= 4% / 1.25 of cash,
            # so a 10% daily exit cannot intervene. Reprice exceptions in R22.
            if row.late_flat or row.reason == "DAILY" or not 0 < row.risk <= limit:
                return row
            threshold = row.risk
        if len(self._cache) >= 65536:
            self._cache.clear()
        self._cache[order] = (threshold, row)
        return row

    def replay(self, intraday, pace):
        """R26 standalone legs only. Reconsider admission after each settled exit."""
        if pace not in PACES:
            raise ValueError("unknown R26 pace")
        cash = peak = START_EQUITY
        limit = min(budget(cash, peak, cash, peak), MAX_RISK_PCT * cash)
        previous = pending = used = halted = None
        pnl, losses, skips = {}, {}, Counter()
        ledger = []
        for order in intraday:
            when, sym = order[:2]
            if previous is not None and (when, sym) < previous:
                raise ValueError("orders must be chronological")
            previous = (when, sym)
            if pending is not None:
                if when < pending.exit_ns + HOUR // 2:
                    skips["intraday/busy_cooldown"] += 1
                    continue
                cash += pending.net
                peak = max(peak, cash)
                limit = min(budget(cash, peak, cash, peak), MAX_RISK_PCT * cash)
                wk = week(pending.exit_ns)
                pnl[wk] = pnl.get(wk, 0) + pending.net
                if pending.net < 0:
                    losses[wk] = losses.get(wk, 0) + 1
                if pending.net < 0 or pending.reason == "DAILY":
                    halted = pending.exit_ns // DAY
                pending = None
            day = when // DAY
            wk = (day + 3) // 7
            settled = pnl.get(wk, 0)
            if day == halted or losses.get(wk, 0) >= 2 or settled >= 15:
                skips["intraday/brake"] += 1
                continue
            # Sorted events can never revisit an older pacing slot or halted day.
            slot = day if pace == "daily" else wk
            if slot == used or settled > ZERO_WEEK_EPS:
                skips["intraday/pace"] += 1
                continue
            row = self._fill(order, cash, limit)
            if isinstance(row, str):
                skips["intraday/" + row] += 1
                continue
            used = slot
            pending = row
            ledger.append(("intraday", row))
        return ledger, dict(skips)
