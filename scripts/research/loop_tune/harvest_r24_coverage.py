"""Optimistic R24 coverage bound for reporting only. Never feed this into admission."""

import numpy as np
import pandas as pd

from .harvest_r21 import DAY, HOUR, week
from .weekly_challengers import window_weeks


def coverage(candidates, anchors, tapes, costs, start, end):
    """Grant B every week from entry to its latest possible exit, regardless of conflicts.

    This deliberately counts impossible simultaneous positions and exits inside quote
    gaps. The remaining empty weeks cannot be filled by changing the risk policy.
    """
    mondays = {week(int(day) * DAY): int(day) * DAY for day in window_weeks(start, end)}
    if not mondays:
        raise ValueError("window has no R21 weekly bins")
    anchor_weeks = set()
    for trade in anchors:
        if not start.value <= trade.entry_ns <= trade.exit_ns < end.value:
            raise ValueError("split leakage")
        anchor_weeks.add(week(trade.exit_ns))
    if not anchor_weeks.issubset(mondays):
        raise ValueError("anchor exit outside weekly bins")

    possible = set()
    for when, symbol, side, _, _ in candidates:
        if not start.value <= when < end.value or side not in (-1, 1):
            raise ValueError("invalid coverage candidate")
        tape = tapes[symbol]
        if tape.step != HOUR or tape.end != end.value:
            raise ValueError("expected H1 tape for this split")
        times = tape.times
        i = np.searchsorted(times, when)
        if i == len(times) or times[i] != when or (when // DAY + 3) % 7 >= 5:
            continue
        if costs[symbol].swap_per_night(side) == 0:
            deadline = when + 168 * HOUR
        else:
            deadline = when // DAY * DAY + 16 * HOUR
            if when >= deadline:
                continue
        j = np.searchsorted(times, deadline)
        # A missing pre-deadline close leaves the trade open through the first later
        # quote, or the terminal mark if the split ends before the market reopens.
        if times[j - 1] + HOUR == deadline:
            latest = deadline
        elif j < len(times):
            latest = int(times[j])
        else:
            latest = end.value - 1
        possible.update(range(week(when), week(min(latest, end.value - 1)) + 1))

    reachable = possible.intersection(mondays)
    combined = reachable | anchor_weeks
    examples = [
        pd.Timestamp(t, tz="UTC").date().isoformat()
        for key, t in mondays.items()
        if key not in combined and start.value < t and t + 7 * DAY < end.value
    ]
    return dict(
        total=len(mondays),
        reachable_b=len(reachable),
        reachable_combined=len(combined),
        forced_empty=len(mondays) - len(combined),
        example_full_weeks=examples[:5],
    )
