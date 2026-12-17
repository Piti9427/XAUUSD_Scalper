"""Measured summaries. Null PF/WR stay null. Zeros are not invented for a skipped run."""

from __future__ import annotations

from .cost_policy import COST_POLICY
from .simulate import SimResult


def _profit_factor(nets: list[float]):
    losses = -sum(value for value in nets if value < 0)
    if not nets or losses == 0:
        return None
    return sum(value for value in nets if value > 0) / losses


def summarize(result: SimResult) -> dict:
    nets = [float(trade["net"]) for trade in result.trades]
    wins = sum(value > 0 for value in nets)
    trades = len(nets)
    return {
        "trades": trades,
        "win_rate": (wins / trades) if trades else None,
        "pf": _profit_factor(nets),
        "net_usd": float(sum(nets)),
        "max_dd_usd": float(result.max_dd_usd),
        "max_dd_pct_start": float(result.max_dd_pct_start),
        "longest_flat_days": float(result.longest_flat_days),
        "ending_equity": float(result.ending_equity),
        "start_equity": COST_POLICY.start_equity,
    }


def year_nets(result: SimResult) -> dict[int, float]:
    totals: dict[int, float] = {}
    for trade in result.trades:
        year = int(trade["entry_time"].year)
        totals[year] = totals.get(year, 0.0) + float(trade["net"])
    return totals


def concentration(nets_by_year: dict[int, float]) -> float:
    positive = [value for value in nets_by_year.values() if value > 0]
    if not positive:
        return 1.0
    return max(positive) / sum(positive)


COMPARISON_COLUMNS = (
    "iteration",
    "family",
    "spec",
    "role",
    "cost_scenario",
    "trades",
    "win_rate",
    "pf",
    "net_usd",
    "max_dd_usd",
    "max_dd_pct_start",
    "longest_flat_days",
    "profit_concentration",
    "measured",
)
