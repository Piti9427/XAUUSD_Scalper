"""Frozen champion specifications, Broker Account Profiles (ISS-04/ISS-05),
modular guardrail plugin flags, and operational guard thresholds for Shadow Parity Engine v3."""

from dataclasses import dataclass, field, replace
from typing import Dict, Optional, Tuple

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
MINUTE_MS = 60_000

SLEEVE_PRIORITY: Dict[str, int] = {"XAU": 0, "EU": 1, "UJ": 2}
SLEEVE_TO_SYMBOL: Dict[str, str] = {"XAU": "XAUUSD", "EU": "EURUSD", "UJ": "USDJPY"}

# Loop 15C XAU calendar filters. Frozen v2 runner/blend50 keep X3_W1_FRI15.
XAU_FILTER_X0_B0_RAW = "X0_B0_RAW"
XAU_FILTER_X1_W1_ONLY = "X1_W1_ONLY"
XAU_FILTER_X3_W1_FRI15 = "X3_W1_FRI15"
VALID_XAU_FILTERS = (XAU_FILTER_X0_B0_RAW, XAU_FILTER_X1_W1_ONLY, XAU_FILTER_X3_W1_FRI15)

WEIGHT_W0_EQ: Dict[str, float] = {"XAU": 1.00, "EU": 1.00, "UJ": 1.00}
WEIGHT_W1_MOD: Dict[str, float] = {"XAU": 1.00, "EU": 0.75, "UJ": 0.60}


def xau_filter_flags(mode: str) -> Tuple[bool, bool]:
    """Return (skip_w1, skip_fri15) for a named XAU filter."""
    key = str(mode).upper()
    if key == XAU_FILTER_X0_B0_RAW:
        return False, False
    if key == XAU_FILTER_X1_W1_ONLY:
        return True, False
    if key == XAU_FILTER_X3_W1_FRI15:
        return True, True
    raise ValueError(f"Unknown XAU filter '{mode}'. Supported: {VALID_XAU_FILTERS}")


def xau_entry_allowed(mode: str, direction: int, dow: int, hour: int) -> bool:
    """Causal XAU entry gate. dow: Mon=0 .. Sun=6. hour is UTC."""
    skip_w1, skip_fri15 = xau_filter_flags(mode)
    is_w1 = int(direction) == 1 and int(dow) == 2 and (18 <= int(hour) <= 21)
    is_fri15 = int(dow) == 4 and int(hour) >= 15
    if skip_w1 and is_w1:
        return False
    if skip_fri15 and is_fri15:
        return False
    return True


def scaled_s4_sizing(
    *,
    global_scale: float = 1.0,
    base_risk_pct: float = 1.50,
    lot_min: float = 0.01,
    lot_max: float = 20.00,
    lot_step_units: float = 1.0,
) -> "S4SizingConfig":
    """Loop 17A: g scales base/cap/floor/cushion. cap = 1.5 * base, floor = 2/3 * base."""
    g = float(global_scale)
    base = float(base_risk_pct) * g
    return S4SizingConfig(
        base_risk_pct=base,
        cap_risk_pct=base * 1.5,
        floor_risk_pct=base * (2.0 / 3.0),
        cushion_slope_per_pct=0.05 * g,
        lot_min=lot_min,
        lot_max=lot_max,
        lot_step_units=lot_step_units,
    )


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str
    sleeve: str
    sp: float
    slip: float
    swl: float
    sws: float
    vkind: str
    vval: float
    triple_mod: int
    contract_size: float
    leverage: float = 200.0
    xau_l6_swap_buy: Optional[float] = None


@dataclass(frozen=True)
class BrokerAccountProfile:
    """First-class broker account profile (ISS-04 & ISS-05)."""

    broker_id: str
    swap_mode: str  # "NORMAL_SWAP" | "SWAP_FREE" | "FROZEN_L6"
    comm_001: float  # Round-trip USD commission per 0.01 standard lot
    lot_step_units: float  # 1.0 = 0.01 std lot; 0.01 = 0.0001 std lot (Exness Cent)
    min_lot_std: float  # 0.01 for std/pro/raw; 0.0001 for cent
    max_lot_std: float  # 20.00 std lots
    specs: Dict[str, SymbolSpec]


# Legacy Loop 6-11 / 12A frozen parity specs (exact $57,854.79 Runner / $45,016.04 Blend50)
EXNESS_SPECS: Dict[str, SymbolSpec] = {
    "XAUUSD": SymbolSpec(
        symbol="XAUUSD",
        sleeve="XAU",
        sp=0.24,
        slip=0.10,
        swl=-0.4725,
        sws=0.0,
        vkind="const",
        vval=1.0,
        triple_mod=2,
        contract_size=100.0,
        leverage=200.0,
        xau_l6_swap_buy=-0.4679,
    ),
    "EURUSD": SymbolSpec(
        symbol="EURUSD",
        sleeve="EU",
        sp=0.00006,
        slip=0.000025,
        swl=-0.058,
        sws=0.0,
        vkind="const",
        vval=1000.0,
        triple_mod=2,
        contract_size=100_000.0,
        leverage=200.0,
    ),
    "USDJPY": SymbolSpec(
        symbol="USDJPY",
        sleeve="UJ",
        sp=0.01,
        slip=0.01 * (0.10 / 0.24),
        swl=0.0,
        sws=-0.09873507330613462,
        vkind="self",
        vval=1000.0,
        triple_mod=2,
        contract_size=100_000.0,
        leverage=200.0,
    ),
}

# Loop 12D exact swap rate tables (USD per 0.01 standard lot per night, triple_mod=2)
NORMAL_SWAP_RATES: Dict[str, Tuple[float, float]] = {
    "XAUUSD": (-0.4760, 0.0),
    "EURUSD": (-0.0580, 0.0),
    "USDJPY": (0.0, -0.098735),
}

SWAP_FREE_RATES: Dict[str, Tuple[float, float]] = {
    "XAUUSD": (0.0, 0.0),
    "EURUSD": (0.0, 0.0),
    "USDJPY": (0.0, 0.0),
}

# Loop 12D exact broker spread / slippage / commission / lot-granularity table
_BROKER_TABLE: Dict[str, Dict] = {
    "STD_WIDE": {
        "comm_001": 0.00,
        "lot_step_units": 1.0,
        "min_lot_std": 0.01,
        "max_lot_std": 20.00,
        "XAUUSD": (0.25, 0.10),
        "EURUSD": (0.00011, 0.00003),
        "USDJPY": (0.012, 0.0045),
    },
    "STD_BASE": {
        "comm_001": 0.00,
        "lot_step_units": 1.0,
        "min_lot_std": 0.01,
        "max_lot_std": 20.00,
        "XAUUSD": (0.24, 0.10),
        "EURUSD": (0.00006, 0.000025),
        "USDJPY": (0.010, 0.004167),
    },
    "EXNESS_PRO": {
        "comm_001": 0.00,
        "lot_step_units": 1.0,
        "min_lot_std": 0.01,
        "max_lot_std": 20.00,
        "XAUUSD": (0.14, 0.08),
        "EURUSD": (0.00006, 0.00002),
        "USDJPY": (0.006, 0.003),
    },
    "EXNESS_RAW": {
        "comm_001": 0.07,  # $7/std lot round-trip = $0.07 per 0.01 std lot
        "lot_step_units": 1.0,
        "min_lot_std": 0.01,
        "max_lot_std": 20.00,
        "XAUUSD": (0.07, 0.06),
        "EURUSD": (0.000015, 0.000015),
        "USDJPY": (0.0015, 0.0015),
    },
    "EXNESS_CENT": {
        # Exness Standard Cent: STD_WIDE spreads with 0.0001 std-lot granularity (= 0.01 cent lot)
        "comm_001": 0.00,
        "lot_step_units": 0.01,
        "min_lot_std": 0.0001,
        "max_lot_std": 20.00,
        "XAUUSD": (0.25, 0.10),
        "EURUSD": (0.00011, 0.00003),
        "USDJPY": (0.012, 0.0045),
    },
}

VALID_BROKERS = ("FROZEN_PARITY", "STD_WIDE", "STD_BASE", "EXNESS_PRO", "EXNESS_RAW", "EXNESS_CENT")
VALID_SWAP_MODES = ("NORMAL_SWAP", "SWAP_FREE")


def get_broker_profile(
    broker_id: str = "FROZEN_PARITY", swap_mode: str = "NORMAL_SWAP"
) -> BrokerAccountProfile:
    """Construct a first-class BrokerAccountProfile for any supported Exness tier & swap mode."""
    bid = broker_id.upper()
    sm = swap_mode.upper()

    if bid == "FROZEN_PARITY":
        return BrokerAccountProfile(
            broker_id="FROZEN_PARITY",
            swap_mode="FROZEN_L6",
            comm_001=0.0,
            lot_step_units=1.0,
            min_lot_std=0.01,
            max_lot_std=20.00,
            specs=dict(EXNESS_SPECS),
        )

    if bid not in _BROKER_TABLE:
        raise ValueError(f"Unknown broker_id '{broker_id}'. Supported: {VALID_BROKERS}")
    if sm not in VALID_SWAP_MODES:
        raise ValueError(f"Unknown swap_mode '{swap_mode}'. Supported: {VALID_SWAP_MODES}")

    row = _BROKER_TABLE[bid]
    sw_tbl = SWAP_FREE_RATES if sm == "SWAP_FREE" else NORMAL_SWAP_RATES

    specs: Dict[str, SymbolSpec] = {}
    for sym, base in EXNESS_SPECS.items():
        sp, slip = row[sym]
        swl, sws = sw_tbl[sym]
        specs[sym] = SymbolSpec(
            symbol=sym,
            sleeve=base.sleeve,
            sp=float(sp),
            slip=float(slip),
            swl=float(swl),
            sws=float(sws),
            vkind=base.vkind,
            vval=base.vval,
            triple_mod=base.triple_mod,
            contract_size=base.contract_size,
            leverage=base.leverage,
            xau_l6_swap_buy=float(swl) if sym == "XAUUSD" else None,
        )

    return BrokerAccountProfile(
        broker_id=bid,
        swap_mode=sm,
        comm_001=float(row["comm_001"]),
        lot_step_units=float(row["lot_step_units"]),
        min_lot_std=float(row["min_lot_std"]),
        max_lot_std=float(row["max_lot_std"]),
        specs=specs,
    )


@dataclass(frozen=True)
class S4SizingConfig:
    base_risk_pct: float = 1.50
    cap_risk_pct: float = 2.25
    floor_risk_pct: float = 1.00
    dd_full_pct: float = 8.0
    cushion_lookback_days: int = 90
    cushion_slope_per_pct: float = 0.05
    lot_min: float = 0.01
    lot_max: float = 20.00
    units_min: int = 1  # in units of 0.01 std lot (scaled by lot_step_units)
    units_max: int = 2000  # 20.00 std lots
    lot_step_units: float = 1.0  # 1.0 = 0.01 std lot; 0.01 = 0.0001 std lot (EXNESS_CENT)
    risk_scale: float = 1.0


@dataclass(frozen=True)
class GuardConfig:
    rollover_blackout_utc_hours: Tuple[int, ...] = (21, 22)
    daily_loss_cap_r: float = 2.0
    weekly_loss_cap_r: float = 3.0
    max_spread_to_sl_ratio: float = 0.08
    min_margin_level_pct: float = 500.0
    max_tick_age_sec: float = 120.0
    max_bar_age_sec: float = 3720.0
    retry_max_total_sec: float = 30.0
    retry_backoff_schedule_sec: Tuple[float, ...] = (1.0, 2.0, 4.0, 8.0, 15.0)
    catchup_max_delay_min: float = 15.0
    catchup_max_drift_r: float = 0.15


@dataclass(frozen=True)
class GuardrailPluginConfig:
    """Modular, toggleable v2 guardrail plugins.
    ALL defaults are False to guarantee bit-for-bit frozen champion parity.
    """

    # Loop 12D R2_DD6_REC3: halve risk when DD > 6%, re-arm when DD recovers <= 3%
    enable_r2_dd_throttle: bool = False
    r2_dd_trigger_pct: float = 6.0
    r2_dd_recover_pct: float = 3.0
    r2_risk_scale: float = 0.50

    # Loop 12B N4c_Macro_Spk20_Sp06_Trim15: causal macro + prior-bar TR/ATR + spread 0.06 + 0.5x trim
    enable_n4c_news_spike_guard: bool = False
    n4c_macro_mode: str = "N1b"
    n4c_spike_k: float = 2.0
    n4c_cooldown_bars: int = 2
    n4c_spread_cap: float = 0.06
    n4c_trim_k: float = 1.5
    n4c_trim_mult: float = 0.50

    # Loop 12C G3_DERISK_50: 50% partial de-risk at Friday 19:00 UTC / holiday Thursday pre-close
    enable_g3_weekend_derisk: bool = False
    g3_derisk_frac: float = 0.50
    g3_preclose_hour_utc: int = 19
    g3_holiday_aware: bool = True

    # Loop 15A RR1_WIN365: rolling 365-day HWM DD-brake (mutually exclusive with all-time R2)
    enable_rr1_win365: bool = False
    rr1_dd_trigger_pct: float = 6.0
    rr1_dd_recover_pct: float = 3.0
    rr1_win_days: int = 365
    rr1_risk_scale: float = 0.50

    # Loop 17A Causal MTD_SOFT20: -2.0% realized MTD -> 0.50x for rest of UTC month; never hard-stops
    enable_mtd_soft_trim: bool = False
    mtd_trigger_pct: float = 2.0
    mtd_risk_mult: float = 0.50


@dataclass(frozen=True)
class SleeveExitConfig:
    p_frac: float = 0.0
    p_trig: float = 1.0
    sl_after: str = "ORIG"  # "ORIG", "HALF", "BE"
    fixed_tp_rr: Optional[float] = None


@dataclass(frozen=True)
class ChampionProfile:
    profile_id: str
    mode: str  # "runner" or "blend_50_50"
    w_runner: float
    w_highwr: float
    runner_exits: Dict[str, SleeveExitConfig] = field(default_factory=dict)
    highwr_exits: Dict[str, SleeveExitConfig] = field(default_factory=dict)
    sizing: S4SizingConfig = field(default_factory=S4SizingConfig)
    guards: GuardConfig = field(default_factory=GuardConfig)
    plugins: GuardrailPluginConfig = field(default_factory=GuardrailPluginConfig)
    broker: BrokerAccountProfile = field(
        default_factory=lambda: get_broker_profile("FROZEN_PARITY")
    )
    xau_filter: str = XAU_FILTER_X3_W1_FRI15
    sleeve_weights: Dict[str, float] = field(default_factory=lambda: dict(WEIGHT_W0_EQ))
    global_scale: float = 1.0


RUNNER_EXITS = {
    "XAU": SleeveExitConfig(p_frac=0.0, p_trig=1.0, sl_after="ORIG"),
    "EU": SleeveExitConfig(p_frac=0.0, p_trig=1.0, sl_after="ORIG"),
    "UJ": SleeveExitConfig(p_frac=0.0, p_trig=1.0, sl_after="ORIG", fixed_tp_rr=2.0),
}

HIGHWR_EXITS = {
    "XAU": SleeveExitConfig(p_frac=0.25, p_trig=1.0, sl_after="HALF"),
    "EU": SleeveExitConfig(p_frac=0.50, p_trig=1.0, sl_after="BE"),
    "UJ": SleeveExitConfig(p_frac=0.0, p_trig=1.0, sl_after="ORIG", fixed_tp_rr=2.0),
}


def _default_sizing(
    broker: BrokerAccountProfile, global_scale: float = 1.0, base_risk_pct: float = 1.50
) -> S4SizingConfig:
    return scaled_s4_sizing(
        global_scale=global_scale,
        base_risk_pct=base_risk_pct,
        lot_min=broker.min_lot_std,
        lot_max=broker.max_lot_std,
        lot_step_units=broker.lot_step_units,
    )


def build_champion_profile(
    champion: str = "runner",
    *,
    broker_id: str = "FROZEN_PARITY",
    swap_mode: str = "NORMAL_SWAP",
    plugins: Optional[GuardrailPluginConfig] = None,
    sizing_override: Optional[S4SizingConfig] = None,
    guards_override: Optional[GuardConfig] = None,
    xau_filter: Optional[str] = None,
    sleeve_weights: Optional[Dict[str, float]] = None,
    global_scale: Optional[float] = None,
) -> ChampionProfile:
    """Factory for frozen v2 champions and Loop 15-17 v3 named champions."""
    broker = get_broker_profile(broker_id, swap_mode)
    ch = champion.lower()

    named = {
        "tier1": "X1_W1_g85_RR52_MTD20",
        "x1_w1_g85_rr52_mtd20": "X1_W1_g85_RR52_MTD20",
        "tier2": "X1_RR1_WK20_W1_MOD",
        "x1_rr1_wk20_w1_mod": "X1_RR1_WK20_W1_MOD",
        "tier3": "X0_RR1_WK20_W0_EQ",
        "x0_rr1_wk20_w0_eq": "X0_RR1_WK20_W0_EQ",
        "tier4": "X0_N4c_RR1P_WK20_W1_MOD_S4_225",
        "x0_n4c_rr1p_wk20_w1_mod_s4_225": "X0_N4c_RR1P_WK20_W1_MOD_S4_225",
    }

    if ch in ("runner", "l78_runner_hygiene", "l78_runner_hygiene_s4_house225"):
        sizing = sizing_override or _default_sizing(
            broker, global_scale=(1.0 if global_scale is None else float(global_scale))
        )
        return ChampionProfile(
            profile_id="L78_Runner_Hygiene_S4_House225",
            mode="runner",
            w_runner=1.0,
            w_highwr=0.0,
            runner_exits=RUNNER_EXITS,
            highwr_exits=RUNNER_EXITS,
            sizing=sizing,
            guards=guards_override or GuardConfig(),
            plugins=plugins if plugins is not None else GuardrailPluginConfig(),
            broker=broker,
            xau_filter=xau_filter or XAU_FILTER_X3_W1_FRI15,
            sleeve_weights=dict(sleeve_weights or WEIGHT_W0_EQ),
            global_scale=(1.0 if global_scale is None else float(global_scale)),
        )
    if ch in ("blend50", "blend", "l11d_blend_50_50", "l11d_blend_50_50_s4_house225"):
        sizing = sizing_override or _default_sizing(
            broker, global_scale=(1.0 if global_scale is None else float(global_scale))
        )
        return ChampionProfile(
            profile_id="L11D_Blend_50_50_S4_House225",
            mode="blend_50_50",
            w_runner=0.5,
            w_highwr=0.5,
            runner_exits=RUNNER_EXITS,
            highwr_exits=HIGHWR_EXITS,
            sizing=sizing,
            guards=guards_override or GuardConfig(),
            plugins=plugins if plugins is not None else GuardrailPluginConfig(),
            broker=broker,
            xau_filter=xau_filter or XAU_FILTER_X3_W1_FRI15,
            sleeve_weights=dict(sleeve_weights or WEIGHT_W0_EQ),
            global_scale=(1.0 if global_scale is None else float(global_scale)),
        )

    canon = named.get(ch)
    if canon is None:
        raise ValueError(
            f"Unknown champion '{champion}'. Use runner, blend50, tier1, tier2, tier3, or tier4."
        )

    if canon == "X1_W1_g85_RR52_MTD20":
        g = 0.85 if global_scale is None else float(global_scale)
        plg = (
            plugins
            if plugins is not None
            else GuardrailPluginConfig(
                enable_rr1_win365=True,
                rr1_dd_trigger_pct=5.0,
                rr1_dd_recover_pct=2.0,
                enable_mtd_soft_trim=True,
                mtd_trigger_pct=2.0,
                mtd_risk_mult=0.50,
            )
        )
        return ChampionProfile(
            profile_id=canon,
            mode="runner",
            w_runner=1.0,
            w_highwr=0.0,
            runner_exits=RUNNER_EXITS,
            highwr_exits=RUNNER_EXITS,
            sizing=sizing_override or _default_sizing(broker, global_scale=g),
            guards=guards_override or GuardConfig(weekly_loss_cap_r=2.0),
            plugins=plg,
            broker=broker,
            xau_filter=xau_filter or XAU_FILTER_X1_W1_ONLY,
            sleeve_weights=dict(sleeve_weights or WEIGHT_W1_MOD),
            global_scale=g,
        )
    if canon == "X1_RR1_WK20_W1_MOD":
        g = 1.0 if global_scale is None else float(global_scale)
        plg = (
            plugins
            if plugins is not None
            else GuardrailPluginConfig(
                enable_rr1_win365=True,
                rr1_dd_trigger_pct=6.0,
                rr1_dd_recover_pct=3.0,
            )
        )
        return ChampionProfile(
            profile_id=canon,
            mode="runner",
            w_runner=1.0,
            w_highwr=0.0,
            runner_exits=RUNNER_EXITS,
            highwr_exits=RUNNER_EXITS,
            sizing=sizing_override or _default_sizing(broker, global_scale=g),
            guards=guards_override or GuardConfig(weekly_loss_cap_r=2.0),
            plugins=plg,
            broker=broker,
            xau_filter=xau_filter or XAU_FILTER_X1_W1_ONLY,
            sleeve_weights=dict(sleeve_weights or WEIGHT_W1_MOD),
            global_scale=g,
        )
    if canon == "X0_RR1_WK20_W0_EQ":
        g = 1.0 if global_scale is None else float(global_scale)
        plg = (
            plugins
            if plugins is not None
            else GuardrailPluginConfig(
                enable_rr1_win365=True,
                rr1_dd_trigger_pct=6.0,
                rr1_dd_recover_pct=3.0,
            )
        )
        return ChampionProfile(
            profile_id=canon,
            mode="runner",
            w_runner=1.0,
            w_highwr=0.0,
            runner_exits=RUNNER_EXITS,
            highwr_exits=RUNNER_EXITS,
            sizing=sizing_override or _default_sizing(broker, global_scale=g),
            guards=guards_override or GuardConfig(weekly_loss_cap_r=2.0),
            plugins=plg,
            broker=broker,
            xau_filter=xau_filter or XAU_FILTER_X0_B0_RAW,
            sleeve_weights=dict(sleeve_weights or WEIGHT_W0_EQ),
            global_scale=g,
        )

    # Tier 4: X0 + N4c + RR1P (4*base / 2*base at S4_225 -> 9%/4.5%) + WK20 + W1_MOD
    g = 1.0 if global_scale is None else float(global_scale)
    base_r = 2.25
    plg = (
        plugins
        if plugins is not None
        else GuardrailPluginConfig(
            enable_n4c_news_spike_guard=True,
            enable_rr1_win365=True,
            rr1_dd_trigger_pct=4.0 * base_r,
            rr1_dd_recover_pct=2.0 * base_r,
        )
    )
    return ChampionProfile(
        profile_id=canon,
        mode="runner",
        w_runner=1.0,
        w_highwr=0.0,
        runner_exits=RUNNER_EXITS,
        highwr_exits=RUNNER_EXITS,
        sizing=sizing_override or _default_sizing(broker, global_scale=g, base_risk_pct=base_r),
        guards=guards_override or GuardConfig(weekly_loss_cap_r=2.0),
        plugins=plg,
        broker=broker,
        xau_filter=xau_filter or XAU_FILTER_X0_B0_RAW,
        sleeve_weights=dict(sleeve_weights or WEIGHT_W1_MOD),
        global_scale=g,
    )


def merge_plugin_overrides(
    base: GuardrailPluginConfig,
    extra: Optional[GuardrailPluginConfig],
) -> GuardrailPluginConfig:
    """OR-merge CLI --guards onto a champion's default plugin set."""
    if extra is None:
        return base
    return replace(
        base,
        enable_r2_dd_throttle=base.enable_r2_dd_throttle or extra.enable_r2_dd_throttle,
        enable_n4c_news_spike_guard=base.enable_n4c_news_spike_guard
        or extra.enable_n4c_news_spike_guard,
        enable_g3_weekend_derisk=base.enable_g3_weekend_derisk or extra.enable_g3_weekend_derisk,
        enable_rr1_win365=base.enable_rr1_win365 or extra.enable_rr1_win365,
        enable_mtd_soft_trim=base.enable_mtd_soft_trim or extra.enable_mtd_soft_trim,
    )


CHAMPION_RUNNER = build_champion_profile("runner", broker_id="FROZEN_PARITY")
CHAMPION_BLEND50 = build_champion_profile("blend50", broker_id="FROZEN_PARITY")
CHAMPION_TIER1 = build_champion_profile("tier1", broker_id="FROZEN_PARITY")
CHAMPION_TIER2 = build_champion_profile("tier2", broker_id="FROZEN_PARITY")
CHAMPION_TIER3 = build_champion_profile("tier3", broker_id="FROZEN_PARITY")
