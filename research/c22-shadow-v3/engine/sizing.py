"""Strictly causal S4_House225 dynamic position sizing engine with Cent-lot granularity
and optional R2_DD6_REC3 / N4c risk multipliers."""

import math
from dataclasses import dataclass
from typing import List, Tuple

from .config import DAY_MS, S4SizingConfig


@dataclass(frozen=True)
class SizingDecision:
    risk_pct: float
    target_risk_usd: float
    units: (
        float  # in 0.01 standard lot units (e.g., 15.0 for 0.15 std lot; 0.57 for 0.0057 std lot)
    )
    lots: float  # standard lots (units * 0.01)
    actual_risk_usd: float
    realized_risk_pct: float
    dd_pct: float
    cushion_pct: float
    min_lot_clamped: bool
    max_lot_clamped: bool
    r2_throttled: bool
    extra_risk_mult: float


class S4House225Sizer:
    """Exact causal HWM + 90-day cushion + linear DD-floor sizing (Loop 10 S4_House225).
    Supports both standard lot_step_units=1.0 (0.01 std lot) and EXNESS_CENT lot_step_units=0.01 (0.0001 std lot).
    """

    def __init__(self, cfg: S4SizingConfig):
        self.cfg = cfg

    @staticmethod
    def get_eq_90d_ago(
        eq_history: List[Tuple[int, float]],
        now_ms: int,
        initial_equity: float,
        lookback_days: int = 90,
    ) -> float:
        target = now_ms - lookback_days * DAY_MS
        val = float(initial_equity)
        for ts_h, eq_h in eq_history:
            if ts_h <= target:
                val = float(eq_h)
            else:
                break
        return val

    def compute(
        self,
        settled_equity: float,
        hwm_equity: float,
        eq_history: List[Tuple[int, float]],
        initial_equity: float,
        entry_ms: int,
        r_usd_001: float,
        *,
        r2_throttled: bool = False,
        r2_risk_scale: float = 0.50,
        extra_risk_mult: float = 1.0,
    ) -> SizingDecision:
        cfg = self.cfg
        dd_pct = (hwm_equity - settled_equity) / hwm_equity * 100.0 if hwm_equity > 0.0 else 100.0
        cushion_pct = 0.0

        if dd_pct <= 1e-9:
            eq_90 = self.get_eq_90d_ago(
                eq_history, entry_ms, initial_equity, cfg.cushion_lookback_days
            )
            cushion_pct = max(0.0, (settled_equity - eq_90) / eq_90 * 100.0) if eq_90 > 0.0 else 0.0
            rp = min(cfg.cap_risk_pct, cfg.base_risk_pct + cfg.cushion_slope_per_pct * cushion_pct)
        else:
            slope = (cfg.base_risk_pct - cfg.floor_risk_pct) / cfg.dd_full_pct
            rp = max(cfg.floor_risk_pct, cfg.base_risk_pct - slope * dd_pct)

        rp_eff = rp * cfg.risk_scale
        if r2_throttled:
            rp_eff *= r2_risk_scale
        rp_eff *= extra_risk_mult

        target_risk_usd = settled_equity * (rp_eff / 100.0)
        step = float(cfg.lot_step_units)
        r_step_usd = r_usd_001 * step
        raw_steps = math.floor(target_risk_usd / r_step_usd) if r_step_usd > 1e-12 else 0

        min_steps = int(cfg.units_min)
        max_steps = int(round(cfg.units_max / step))

        min_clamped = False
        max_clamped = False
        if raw_steps < min_steps:
            n_steps = min_steps
            min_clamped = True
        elif raw_steps > max_steps:
            n_steps = max_steps
            max_clamped = True
        else:
            n_steps = int(raw_steps)

        units = float(n_steps) if step == 1.0 else round(n_steps * step, 6)
        actual_risk_usd = units * r_usd_001
        realized_risk_pct = (
            (actual_risk_usd / settled_equity * 100.0) if settled_equity > 0.0 else 0.0
        )

        return SizingDecision(
            risk_pct=rp_eff,
            target_risk_usd=target_risk_usd,
            units=units,
            lots=round(units * 0.01, 4),
            actual_risk_usd=actual_risk_usd,
            realized_risk_pct=realized_risk_pct,
            dd_pct=dd_pct,
            cushion_pct=cushion_pct,
            min_lot_clamped=min_clamped,
            max_lot_clamped=max_clamped,
            r2_throttled=r2_throttled,
            extra_risk_mult=extra_risk_mult,
        )
