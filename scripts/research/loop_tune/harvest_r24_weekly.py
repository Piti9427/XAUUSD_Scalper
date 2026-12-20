"""Weekly exit evidence for R24 research on the original R21 UTC calendar."""

from collections import Counter
import math

import pandas as pd

from .harvest_r21 import DAY, Trade, week
from .weekly_challengers import ZERO_WEEK_EPS, window_weeks


def weekly(trades: list[Trade], start: pd.Timestamp, end: pd.Timestamp) -> tuple[dict, list[dict]]:
    """Keep partial weeks. Flat means an exit occurred, empty means no exits."""
    mondays = window_weeks(start, end)
    if not len(mondays):
        raise ValueError("window has no R21 weekly bins")
    bins = {
        week(int(day) * DAY): {
            "monday_utc": pd.Timestamp(int(day), unit="D", tz="UTC").isoformat(),
            "net": 0.0,
            "trades": 0,
        }
        for day in mondays
    }
    for trade in sorted(trades, key=lambda t: (t.exit_ns, t.symbol)):
        if not start.value <= trade.entry_ns <= trade.exit_ns < end.value:
            raise ValueError("split leakage")
        row = bins.get(week(trade.exit_ns))
        if row is None:
            raise ValueError("exit outside weekly bins")
        row["net"] += float(trade.net)
        if not math.isfinite(row["net"]):
            raise ValueError("non-finite weekly net")
        row["trades"] += 1

    rows = list(bins.values())
    counts = Counter()
    for row in rows:
        if row["trades"] == 0:
            status = "empty"
        elif row["net"] > ZERO_WEEK_EPS:
            status = "win"
        elif row["net"] < -ZERO_WEEK_EPS:
            status = "loss"
        else:
            status = "flat"
        row["status"] = status
        counts[status] += 1
    return {
        "wins": counts["win"],
        "losses": counts["loss"],
        "flat": counts["flat"],
        "empty": counts["empty"],
        "total": len(rows),
        "worst_usd": min(r["net"] for r in rows),
        "perfect": counts["win"] == len(rows),
    }, rows
