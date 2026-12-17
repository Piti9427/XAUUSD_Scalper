"""Pinned Exness XAUUSDm demo costs. A cheaper policy cannot be constructed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta


# Full ask-bid spread in price units. Stress is wider, never tighter.
SPREAD = 0.24
SPREAD_STRESS = 0.36
SLIPPAGE_ENTRY = 0.10
SLIPPAGE_STOP_OR_TIME = 0.10
SLIPPAGE_TP_LIMIT = 0.0
COMMISSION = 0.0
# MT5 swap points per lot. Both baselines are required. Drift is stress only.
BUY_SWAP_BASE_A = -467.9
BUY_SWAP_BASE_B = -476.0
BUY_SWAP_DRIFT = -602.4
SELL_SWAP_POINTS = 0.0
# Assumed XAUUSDm digits=3. Terminal SYMBOL_POINT is not confirmed here.
POINT_SIZE = 0.001
CONTRACT_OZ = 100.0
LOT_MIN = 0.01
LOT_STEP = 0.01
START_EQUITY = 400.0
RISK_CAP = 0.10
DAILY_STOP = 0.10
MAX_LOSSES_PER_UTC_DAY = 1
COOLDOWN = timedelta(minutes=30)
POST_LOSS_WAIT = timedelta(minutes=480)

_PINNED_FIELDS = {
    "start_equity": START_EQUITY,
    "risk_cap": RISK_CAP,
    "daily_stop": DAILY_STOP,
    "max_losses_per_utc_day": MAX_LOSSES_PER_UTC_DAY,
    "cooldown": COOLDOWN,
    "post_loss_wait": POST_LOSS_WAIT,
    "slippage_entry": SLIPPAGE_ENTRY,
    "slippage_stop_or_time": SLIPPAGE_STOP_OR_TIME,
    "slippage_tp_limit": SLIPPAGE_TP_LIMIT,
    "commission": COMMISSION,
    "point_size": POINT_SIZE,
    "contract_oz": CONTRACT_OZ,
    "lot_min": LOT_MIN,
    "lot_step": LOT_STEP,
    "sell_swap_points": SELL_SWAP_POINTS,
}


@dataclass(frozen=True)
class Policy:
    start_equity: float = START_EQUITY
    risk_cap: float = RISK_CAP
    daily_stop: float = DAILY_STOP
    max_losses_per_utc_day: int = MAX_LOSSES_PER_UTC_DAY
    cooldown: timedelta = COOLDOWN
    post_loss_wait: timedelta = POST_LOSS_WAIT
    slippage_entry: float = SLIPPAGE_ENTRY
    slippage_stop_or_time: float = SLIPPAGE_STOP_OR_TIME
    slippage_tp_limit: float = SLIPPAGE_TP_LIMIT
    commission: float = COMMISSION
    point_size: float = POINT_SIZE
    contract_oz: float = CONTRACT_OZ
    lot_min: float = LOT_MIN
    lot_step: float = LOT_STEP
    sell_swap_points: float = SELL_SWAP_POINTS

    def __post_init__(self):
        for name, expected in _PINNED_FIELDS.items():
            if getattr(self, name) != expected:
                raise ValueError(f"refusing unpinned cost policy field {name}")


COST_POLICY = Policy()

# Selection uses the worse long-swap baseline. Shorts stay at 0 in every scenario.
SELECTION_SCENARIO = "base_4760"
ALLOWED_SCENARIOS = {
    ("base_4679", SPREAD, BUY_SWAP_BASE_A),
    ("base_4760", SPREAD, BUY_SWAP_BASE_B),
    ("stress_spread_036", SPREAD_STRESS, BUY_SWAP_BASE_B),
    ("stress_swap_drift", SPREAD, BUY_SWAP_DRIFT),
    ("stress_joint", SPREAD_STRESS, BUY_SWAP_DRIFT),
}


@dataclass(frozen=True)
class CostScenario:
    name: str
    spread: float
    buy_swap_points: float

    def __post_init__(self):
        key = (self.name, self.spread, self.buy_swap_points)
        if key not in ALLOWED_SCENARIOS:
            raise ValueError(f"cost scenario outside pinned Exness policy: {key}")
        if self.spread < SPREAD:
            raise ValueError("spread tighter than the pinned baseline")
        if self.buy_swap_points > BUY_SWAP_BASE_A:
            raise ValueError("buy swap cheaper than the pinned baselines")

    @property
    def half_spread(self) -> float:
        return self.spread / 2.0


def scenario(name: str) -> CostScenario:
    for spec in ALLOWED_SCENARIOS:
        if spec[0] == name:
            return CostScenario(*spec)
    raise ValueError(f"unknown cost scenario {name}")


def scenarios() -> tuple[CostScenario, ...]:
    return tuple(scenario(name) for name, _, _ in ALLOWED_SCENARIOS)


def swap_usd(
    oz: float, nights: int, direction: int, spec: CostScenario, policy: Policy = COST_POLICY
) -> float:
    """Negative buy points are a cash cost. Sell swap is pinned at 0. No Wednesday triple."""
    if nights < 0 or oz < 0:
        raise ValueError("invalid swap inputs")
    if nights == 0 or direction == 0:
        return 0.0
    points = spec.buy_swap_points if direction == 1 else policy.sell_swap_points
    return oz * points * policy.point_size * nights


EXECUTION_REVIEW = {
    "live_promotion": "BLOCKED",
    "execution_review": "INCONCLUSIVE",
    "reasons": (
        "lot_step_0.01_unconfirmed_on_terminal",
        "point_size_0.001_unconfirmed_on_terminal",
        "contract_oz_100_unconfirmed_on_terminal",
        "swap_rollover_uses_utc_date_not_verified_server_midnight",
        "wednesday_triple_swap_not_in_pinned_policy",
        "constant_spread_around_pinned_mid_is_not_tick_replay",
        "slippage_0.10_is_scenario_not_measured_stratum_bound",
        "no_order_send",
        "research_harness_only",
    ),
}


def execution_review() -> dict:
    """Not parameterized. Nothing in this harness can mark execution review as passed."""
    return {
        "live_promotion": EXECUTION_REVIEW["live_promotion"],
        "execution_review": EXECUTION_REVIEW["execution_review"],
        "reasons": list(EXECUTION_REVIEW["reasons"]),
    }
