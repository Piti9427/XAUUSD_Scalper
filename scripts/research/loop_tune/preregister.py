"""Iteration 0 grid. Edit only by adding a new iteration that pins this hash."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

from .cost_policy import COST_POLICY, SELECTION_SCENARIO
from .windows import WINDOWS

ITERATION_ID = "iter0-2026-12-17"

EXTERNAL_CONTEXT = {
    "live_strategy": "C22-5751",
    "selected": "24f6df0a526759a5",
    "candidate": "98d2a6ae846ae160",
    "research_key": "57511fc5eecd32d5",
    "measured_by_this_harness": False,
    "note": (
        "Operator-reported dead end. This harness does not recompute it and "
        "does not treat those figures as a results row."
    ),
}


@dataclass(frozen=True)
class Spec:
    name: str
    family: str
    kind: str
    timeframe: int
    params: dict
    neighbors: tuple[str, ...]
    selectable: bool = True

    def to_json(self) -> dict:
        payload = asdict(self)
        payload["neighbors"] = list(self.neighbors)
        return payload


def _trend() -> list[Spec]:
    return [
        Spec(
            "trend_h4_donchian55",
            "trend",
            "donchian",
            240,
            {"lookback": 55, "atr_mult": 3.0, "rr": 3.0, "efficiency_min": None},
            ("trend_h4_donchian55_eff35",),
        ),
        Spec(
            "trend_h4_donchian55_eff35",
            "trend",
            "donchian",
            240,
            {"lookback": 55, "atr_mult": 3.0, "rr": 3.0, "efficiency_min": 0.35},
            ("trend_h4_donchian55", "trend_h4_donchian55_eff30"),
        ),
        Spec(
            "trend_h4_donchian55_eff30",
            "trend",
            "donchian",
            240,
            {"lookback": 55, "atr_mult": 3.0, "rr": 3.0, "efficiency_min": 0.30},
            ("trend_h4_donchian55_eff35",),
            selectable=False,
        ),
        Spec(
            "trend_h4_donchian20_eff35",
            "trend",
            "donchian",
            240,
            {"lookback": 20, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": 0.35},
            ("trend_h4_donchian20_eff30",),
        ),
        Spec(
            "trend_h4_donchian20_eff30",
            "trend",
            "donchian",
            240,
            {"lookback": 20, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": 0.30},
            ("trend_h4_donchian20_eff35",),
            selectable=False,
        ),
        Spec(
            "trend_h1_ema20_50_eff35",
            "trend",
            "ema",
            60,
            {"fast": 20, "slow": 50, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": 0.35},
            ("trend_h1_ema10_30_eff35",),
        ),
        Spec(
            "trend_h1_ema10_30_eff35",
            "trend",
            "ema",
            60,
            {"fast": 10, "slow": 30, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": 0.35},
            ("trend_h1_ema20_50_eff35",),
            selectable=False,
        ),
    ]


def _range() -> list[Spec]:
    return [
        Spec(
            "range_h1_sma20_ext15",
            "range",
            "sma_fade",
            60,
            {
                "period": 20,
                "extension": 1.5,
                "atr_mult": 1.0,
                "rr": 1.0,
                "efficiency_max": 0.25,
            },
            ("range_h1_sma20_ext20",),
        ),
        Spec(
            "range_h1_sma20_ext20",
            "range",
            "sma_fade",
            60,
            {
                "period": 20,
                "extension": 2.0,
                "atr_mult": 1.0,
                "rr": 1.0,
                "efficiency_max": 0.25,
            },
            ("range_h1_sma20_ext15",),
            selectable=False,
        ),
        Spec(
            "range_h1_rsi14",
            "range",
            "rsi_fade",
            60,
            {
                "period": 14,
                "buy_level": 30.0,
                "sell_level": 70.0,
                "atr_mult": 1.5,
                "rr": 1.0,
                "efficiency_max": 0.25,
            },
            ("range_h1_rsi14_25_75",),
        ),
        Spec(
            "range_h1_rsi14_25_75",
            "range",
            "rsi_fade",
            60,
            {
                "period": 14,
                "buy_level": 25.0,
                "sell_level": 75.0,
                "atr_mult": 1.5,
                "rr": 1.0,
                "efficiency_max": 0.25,
            },
            ("range_h1_rsi14",),
            selectable=False,
        ),
    ]


def _compression() -> list[Spec]:
    return [
        Spec(
            "squeeze_h1_r07_n20",
            "compression",
            "squeeze_break",
            60,
            {
                "ratio": 0.7,
                "squeeze_lookback": 14,
                "break_lookback": 20,
                "atr_mult": 1.5,
                "rr": 2.0,
            },
            ("squeeze_h1_r06_n20",),
        ),
        Spec(
            "squeeze_h1_r06_n20",
            "compression",
            "squeeze_break",
            60,
            {
                "ratio": 0.6,
                "squeeze_lookback": 14,
                "break_lookback": 20,
                "atr_mult": 1.5,
                "rr": 2.0,
            },
            ("squeeze_h1_r07_n20",),
            selectable=False,
        ),
        Spec(
            "squeeze_h1_r07_n12",
            "compression",
            "squeeze_break",
            60,
            {
                "ratio": 0.7,
                "squeeze_lookback": 14,
                "break_lookback": 12,
                "atr_mult": 1.5,
                "rr": 2.0,
            },
            ("squeeze_h1_r07_n20",),
        ),
    ]


SPECS: tuple[Spec, ...] = tuple(_trend() + _range() + _compression())
SPEC_BY_NAME = {spec.name: spec for spec in SPECS}

ROUTER = {
    "name": "router_v1",
    "timeframe": 60,
    "trend_efficiency_min": 0.35,
    "range_efficiency_max": 0.25,
    "priority": ("trend", "compression", "range"),
    "rule": (
        "At each H1 close, use the latest closed H4 efficiency. "
        "If efficiency >= 0.35, take only an H4 trend signal that closes on this timestamp. "
        "Else if the H1 squeeze-break signal is active, take it. "
        "Else if efficiency < 0.25, take the H1 range signal. "
        "Else stay flat. One position. Components are the IS train winners, not re-picked."
    ),
}

OBJECTIVE = {
    "selection_scenario": SELECTION_SCENARIO,
    "selection_years": list(WINDOWS["train"]),
    "rank": (
        "median_year_net",
        "net_usd",
        "pf",
        "trades",
        "lower_max_dd_usd",
        "name_ascending",
    ),
    "walk_forward_positive_years_required": 2,
    "neighbor_rule": "more than half of preregistered neighbors have IS-train net > 0 and PF > 1",
    "oos_min_trades": 100,
    "oos_min_pf": 1.25,
    "oos_max_dd_usd": 100.0,
    "oos_max_profit_concentration": 0.70,
    "account_reset_each_window": True,
    "size_at_risk_cap": True,
}


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def grid_payload() -> dict:
    return {
        "iteration_id": ITERATION_ID,
        "specs": [spec.to_json() for spec in SPECS],
        "router": ROUTER,
        "objective": OBJECTIVE,
        "windows": {key: list(value) for key, value in WINDOWS.items()},
        "policy": {
            "start_equity": COST_POLICY.start_equity,
            "risk_cap": COST_POLICY.risk_cap,
            "daily_stop": COST_POLICY.daily_stop,
            "max_losses_per_utc_day": COST_POLICY.max_losses_per_utc_day,
            "cooldown_minutes": int(COST_POLICY.cooldown.total_seconds() // 60),
            "post_loss_wait_minutes": int(COST_POLICY.post_loss_wait.total_seconds() // 60),
            "slippage_entry": COST_POLICY.slippage_entry,
            "slippage_stop_or_time": COST_POLICY.slippage_stop_or_time,
            "slippage_tp_limit": COST_POLICY.slippage_tp_limit,
            "commission": COST_POLICY.commission,
            "point_size": COST_POLICY.point_size,
            "contract_oz": COST_POLICY.contract_oz,
            "lot_min": COST_POLICY.lot_min,
            "lot_step": COST_POLICY.lot_step,
            "sell_swap_points": COST_POLICY.sell_swap_points,
        },
    }


def sha256_payload(payload: dict) -> str:
    return hashlib.sha256(_canonical(payload).encode()).hexdigest()


GRID_HASH = sha256_payload(grid_payload())
COST_HASH = sha256_payload(grid_payload()["policy"])


def validate_grid() -> None:
    names = [spec.name for spec in SPECS]
    if len(names) != len(set(names)):
        raise ValueError("duplicate spec name")
    families = {"trend", "range", "compression"}
    if {spec.family for spec in SPECS} != families:
        raise ValueError("iteration 0 families changed")
    for spec in SPECS:
        if spec.timeframe not in (60, 240):
            raise ValueError(f"{spec.name} timeframe is not H1 or H4")
        for neighbor in spec.neighbors:
            if neighbor not in SPEC_BY_NAME:
                raise ValueError(f"{spec.name} neighbor missing: {neighbor}")
        if spec.kind not in ("donchian", "ema", "sma_fade", "rsi_fade", "squeeze_break"):
            raise ValueError(f"unknown kind {spec.kind}")
    for family in families:
        if not any(spec.selectable and spec.family == family for spec in SPECS):
            raise ValueError(f"{family} has no selectable spec")
    if OBJECTIVE["selection_scenario"] != "base_4760":
        raise ValueError("selection scenario drifted")
    if GRID_HASH != sha256_payload(grid_payload()):
        raise ValueError("grid hash is not stable")


def selectable(family: str) -> tuple[Spec, ...]:
    return tuple(spec for spec in SPECS if spec.family == family and spec.selectable)


def assert_valid_extension(
    *, child_id: str, parent_hash: str, cost_hash: str, windows: dict
) -> None:
    """A later iteration may add specs. It may not edit iter0, costs, or sample windows."""
    if child_id == ITERATION_ID:
        raise ValueError("cannot mutate an existing iteration")
    if parent_hash != GRID_HASH:
        raise ValueError("extension must pin the parent grid hash")
    if cost_hash != COST_HASH:
        raise ValueError("extension cannot bypass cost policy")
    expected = {key: list(value) for key, value in WINDOWS.items()}
    if windows != expected:
        raise ValueError("extension cannot move IS, OOS, or holdout")


validate_grid()
