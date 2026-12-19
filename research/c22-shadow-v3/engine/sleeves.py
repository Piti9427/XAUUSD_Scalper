"""Exact verified 3-sleeve signal & bar-by-bar lifecycle engines (XAU_W1_FRI15, EURUSD_EngA_NOLDN, USDJPY_FX1_NOASIA_TP20).
Upgraded in Loop 13B (v2) with first-class BrokerAccountProfile (spreads, slippage, swap_mode, commission)
and optional Holiday-Aware G3_DERISK_50 pre-close partial de-risking.
"""

import contextlib
import importlib.util
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .config import (
    BrokerAccountProfile,
    DAY_MS,
    EXNESS_SPECS,
    HOUR_MS,
    SLEEVE_PRIORITY,
    SleeveExitConfig,
    SymbolSpec,
    XAU_FILTER_X3_W1_FRI15,
    get_broker_profile,
    xau_entry_allowed,
)
from .guards import G3WeekendDeriskPlugin


@contextlib.contextmanager
def _upstream_engine_ctx():
    """Temporarily expose /workspace/c22-daytrade-research/engine.py as sys.modules['engine']
    while importing legacy research signal generators, without clobbering our shadow engine package."""
    saved = sys.modules.get("engine")
    if "_legacy_5751_engine" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "engine", "/workspace/c22-daytrade-research/engine.py"
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["_legacy_5751_engine"] = mod
        sys.modules["engine"] = mod
        spec.loader.exec_module(mod)
    else:
        sys.modules["engine"] = sys.modules["_legacy_5751_engine"]
    try:
        yield sys.modules["_legacy_5751_engine"]
    finally:
        if saved is not None:
            sys.modules["engine"] = saved
        else:
            sys.modules.pop("engine", None)


# Upstream research paths (read-only) for exact verified causal feature & candidate generators
_UPSTREAM_PATHS = [
    "/workspace/c22-daytrade-research",
    "/workspace/c22-5751-tuning/scripts",
    "/workspace/c22-5751-loop3/scripts",
    "/workspace/c22-5751-loop4/scripts",
    "/workspace/c22-weekly-loop-tune/results/r17_r20",
    "/workspace/c22-beat-native-loop6/scripts",
]
for _p in _UPSTREAM_PATHS:
    if _p not in sys.path:
        sys.path.insert(0, _p)


def nights_exness(ts_ms: int, tx_ms: int, triple_mod: int = 2) -> int:
    """Exact Exness rollover night counter (21:00 UTC rollover, Wednesday triple swap)."""
    r0 = (ts_ms - 75_600_000) // DAY_MS
    r1 = (tx_ms - 75_600_000) // DAY_MS
    n = 0
    for x in range(r0 + 1, r1 + 1):
        n += 3 if (x + 3) % 7 == triple_mod else 1
    return n


@dataclass(frozen=True)
class SleeveTradeSignal:
    sleeve: str
    symbol: str
    entry_ms: int
    exit_ms: int
    direction: int
    entry_px: float
    sl_dist: float
    r_usd_001: float
    live_spread: float
    net_r: float
    reason: str
    runner_r: float
    highwr_r: float
    runner_exit_ms: int
    highwr_exit_ms: int
    spec_spread: float
    spec_slip: float
    partial_closes: Tuple[Dict[str, Any], ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class QuoteDeltaRecord:
    ts_ms: int
    symbol: str
    live_spread: float
    spec_spread: float
    spread_delta: float
    live_slip: float
    spec_slip: float
    slip_delta: float
    live_swap_usd: float
    spec_swap_usd: float
    swap_delta_usd: float


class QuoteDeltaLogger:
    """Logs real-time Exness bid/ask/spread/slippage/swap deltas vs active broker profile assumptions."""

    def __init__(self, specs: Optional[Dict[str, SymbolSpec]] = None):
        self.specs = specs or EXNESS_SPECS
        self.records: List[QuoteDeltaRecord] = []

    def log(
        self,
        ts_ms: int,
        symbol: str,
        live_spread: float,
        live_slip: float = 0.0,
        live_swap_usd: float = 0.0,
        spec_swap_usd: float = 0.0,
    ) -> QuoteDeltaRecord:
        spec = self.specs[symbol]
        rec = QuoteDeltaRecord(
            ts_ms=int(ts_ms),
            symbol=symbol,
            live_spread=float(live_spread),
            spec_spread=float(spec.sp),
            spread_delta=float(live_spread) - float(spec.sp),
            live_slip=float(live_slip),
            spec_slip=float(spec.slip),
            slip_delta=float(live_slip) - float(spec.slip),
            live_swap_usd=float(live_swap_usd),
            spec_swap_usd=float(spec_swap_usd),
            swap_delta_usd=float(live_swap_usd) - float(spec_swap_usd),
        )
        self.records.append(rec)
        return rec

    def summary(self) -> Dict[str, Dict[str, float]]:
        out: Dict[str, Dict[str, float]] = {}
        by_sym: Dict[str, List[QuoteDeltaRecord]] = {}
        for r in self.records:
            by_sym.setdefault(r.symbol, []).append(r)
        for sym, recs in by_sym.items():
            n = len(recs)
            out[sym] = {
                "count": n,
                "mean_spread_delta": sum(r.spread_delta for r in recs) / n,
                "mean_slip_delta": sum(r.slip_delta for r in recs) / n,
                "mean_swap_delta_usd": sum(r.swap_delta_usd for r in recs) / n,
            }
        return out


def _norm_cands(raw) -> List[tuple]:
    out = []
    for c in raw:
        if isinstance(c, tuple):
            out.append(c)
        else:
            out.append(
                (
                    c["i"],
                    c["d"],
                    c["sl_dist"],
                    c["tp_rr"],
                    c["be_r"],
                    c["trail_after_r"],
                    c["trail_atr_mult"],
                    c["atr_ref"],
                    c["max_hold_h"],
                    c["cool_h"],
                )
            )
    return out


def replay_xau_sleeve_bars(
    start_ms: int,
    end_ms: int,
    exit_cfg: SleeveExitConfig,
    *,
    broker: Optional[BrokerAccountProfile] = None,
    cost_mult: float = 1.0,
    g3_plugin: Optional[G3WeekendDeriskPlugin] = None,
    xau_filter: str = XAU_FILTER_X3_W1_FRI15,
) -> List[Tuple[int, int, int, float, float, str, float, float, Tuple[Dict[str, Any], ...]]]:
    """Exact bar-by-bar M1/M15 replay for XAU with selectable calendar filter.
    Default X3_W1_FRI15 preserves frozen v2 (Wed 18-21 BUY skip + Fri >=15 UTC skip).
    Returns list of (entry_ms, exit_ms, d, net_r, r_usd_001, reason, entry_px, sl_dist, partial_closes).
    """
    with _upstream_engine_ctx() as E:
        S = E.S
        import run_experiment as L1
        import run_loop6_tracks_abc as L6A

    bprof = broker or get_broker_profile("FROZEN_PARITY")
    spec = bprof.specs["XAUUSD"]
    sp = spec.sp * cost_mult
    slip = spec.slip * cost_mult
    swap_buy = (spec.xau_l6_swap_buy if spec.xau_l6_swap_buy is not None else spec.swl) * cost_mult
    comm_001 = float(bprof.comm_001)
    use_g3 = bool(g3_plugin is not None and g3_plugin.enabled)

    ds_main = L1.SimDataset("main")
    meta = L6A.precompute_cand_meta(ds_main)
    D = ds_main.D
    H, L, C_, t1 = D.H, D.L, D.C, D.t1
    n = len(t1)

    p_frac = exit_cfg.p_frac
    p_trig = exit_cfg.p_trig
    sl_after = exit_cfg.sl_after

    trades = []
    busy = 0
    for c, j0, tf, dow, hr, _ext_ema50, _cost_ratio in meta:
        if tf < start_ms or tf >= end_ms or tf < busy:
            continue
        d = int(c["direction"])
        if not xau_entry_allowed(xau_filter, d, int(dow), int(hr)):
            continue

        a = float(c["atr"])
        bid = float(D.O[j0])
        entry = (bid + sp if d == 1 else bid) + d * slip
        sl_atr = float(c["sl_atr"])
        stop = entry - d * a * sl_atr
        R = abs(entry - stop)
        target = entry + d * R * float(c["tp_rr"])

        contract = dict(S.CONTRACT_5751)
        contract["spread_model"] = sp
        contract["slip_model"] = slip
        st = S.ExitState(
            direction=d,
            entry=entry,
            stop=stop,
            target=target,
            R=R,
            fill_ms=tf,
            cand=c,
            contract=contract,
        )

        use_partial = p_frac > 0.0
        part1_done = False
        part1_tx = tf
        tp1_lvl = entry + d * p_trig * R

        rem_frac = 1.0
        closed_legs: List[Tuple[float, float, int]] = []
        pc_events: List[Dict[str, Any]] = []
        last_preclose_week = None

        exit_ms = tf
        rem_r = 0.0
        reason = "eod"
        for k in range(j0, n):
            cur_stop = st.stop
            if d == -1:
                if H[k] + sp >= cur_stop:
                    exit_ms = int(t1[k])
                    rem_r = (entry - (cur_stop + slip)) / R
                    reason = "sl"
                    break
                if use_partial and (not part1_done) and (L[k] + sp) <= tp1_lvl:
                    part1_done = True
                    part1_tx = int(t1[k])
                    if use_g3:
                        cf = p_frac * rem_frac
                        closed_legs.append((cf, p_trig, part1_tx))
                        rem_frac -= cf
                    if sl_after == "BE":
                        st.stop = min(st.stop, entry - 0.05 * R)
                    elif sl_after == "HALF":
                        st.stop = min(st.stop, entry + 0.50 * R)
                if L[k] + sp <= target:
                    exit_ms = int(t1[k])
                    rem_r = (entry - target) / R
                    reason = "tp"
                    break
            else:
                if L[k] <= cur_stop:
                    exit_ms = int(t1[k])
                    rem_r = ((cur_stop - slip) - entry) / R
                    reason = "sl"
                    break
                if use_partial and (not part1_done) and H[k] >= tp1_lvl:
                    part1_done = True
                    part1_tx = int(t1[k])
                    if use_g3:
                        cf = p_frac * rem_frac
                        closed_legs.append((cf, p_trig, part1_tx))
                        rem_frac -= cf
                    if sl_after == "BE":
                        st.stop = max(st.stop, entry + 0.05 * R)
                    elif sl_after == "HALF":
                        st.stop = max(st.stop, entry - 0.50 * R)
                if H[k] >= target:
                    exit_ms = int(t1[k])
                    rem_r = (target - entry) / R
                    reason = "tp"
                    break

            st.on_extreme(H[k], L[k])
            if D.last[k]:
                act, val = st.on_m15_close(
                    close_bid=C_[k], atr_bar=D.F.atr[D.bidx[k]], last_m1_ms=int(t1[k])
                )
                if act == "exit":
                    ex = C_[k] + sp if d == -1 else C_[k]
                    exit_ms = int(t1[k])
                    rem_r = d * ((ex - d * slip) - entry) / R
                    reason = val
                    break

            if use_g3:
                tk_ms = int(t1[k])
                ev = g3_plugin.check_preclose(tk_ms)
                if ev is not None and ev.trigger_date.isocalendar()[:2] != last_preclose_week:
                    last_preclose_week = ev.trigger_date.isocalendar()[:2]
                    mkt_ex = (C_[k] - slip) if d == 1 else (C_[k] + sp + slip)
                    unr_r = d * (mkt_ex - entry) / R
                    cf = float(g3_plugin.cfg.g3_derisk_frac) * rem_frac
                    closed_legs.append((cf, unr_r, tk_ms))
                    rem_frac -= cf
                    pc_events.append(
                        {
                            "ts_ms": tk_ms,
                            "frac": round(cf, 6),
                            "exit_r": float(unr_r),
                            "reason": "g3_holiday_preclose_50"
                            if ev.event_type != "REGULAR_FRIDAY"
                            else "g3_fri_derisk_50",
                            "event_type": ev.event_type,
                            "holiday_name": ev.holiday_name,
                        }
                    )
        else:
            exit_ms = int(t1[n - 1])
            ex = C_[n - 1] + sp if d == -1 else C_[n - 1]
            rem_r = d * (ex - entry) / R
            reason = "eod"

        sw_rate = swap_buy if d == 1 else 0.0
        if not use_g3:
            # Exact frozen arithmetic (0-diff vs Loop 6-12A)
            if part1_done:
                gross_r = p_frac * p_trig + (1.0 - p_frac) * rem_r
                sw_usd = (
                    p_frac * nights_exness(tf, part1_tx, spec.triple_mod)
                    + (1.0 - p_frac) * nights_exness(tf, exit_ms, spec.triple_mod)
                ) * sw_rate
            else:
                gross_r = rem_r
                sw_usd = nights_exness(tf, exit_ms, spec.triple_mod) * sw_rate
        else:
            closed_legs.append((rem_frac, rem_r, exit_ms))
            gross_r = sum(f * r for f, r, _ in closed_legs)
            sw_usd = sum(
                f * nights_exness(tf, tx, spec.triple_mod) * sw_rate for f, _, tx in closed_legs
            )

        net_r = gross_r + ((sw_usd - comm_001) / R if comm_001 > 0.0 else (sw_usd / R))
        busy = exit_ms + E.CMS
        trades.append((tf, exit_ms, d, net_r, R, reason, entry, R, tuple(pc_events)))
    return trades


def replay_h1_sleeve_bars(
    symbol: str,
    F: dict,
    cands: List[tuple],
    *,
    skip_hours: set,
    exit_cfg: SleeveExitConfig,
    start_ms: int,
    end_ms: int,
    broker: Optional[BrokerAccountProfile] = None,
    cost_mult: float = 1.0,
    g3_plugin: Optional[G3WeekendDeriskPlugin] = None,
) -> List[Tuple[int, int, int, float, float, str, float, float, Tuple[Dict[str, Any], ...]]]:
    """Exact bar-by-bar H1 replay for EURUSD_EngA_NOLDN and USDJPY_FX1_NOASIA_TP20."""
    bprof = broker or get_broker_profile("FROZEN_PARITY")
    spec = bprof.specs[symbol]
    sp = spec.sp * cost_mult
    slip = spec.slip * cost_mult
    swl = spec.swl * (cost_mult if spec.swl < 0 else 1.0)
    sws = spec.sws * (cost_mult if spec.sws < 0 else 1.0)
    comm_001 = float(bprof.comm_001)
    tmod = spec.triple_mod
    use_g3 = bool(g3_plugin is not None and g3_plugin.enabled)

    t_ms = F["t_ms"]
    opens = F["O"]
    H = F["H"]
    L = F["L"]
    C_ = F["C"]
    n = len(t_ms)

    p_frac = exit_cfg.p_frac
    p_trig = exit_cfg.p_trig
    sl_after = exit_cfg.sl_after
    fixed_tp_rr = exit_cfg.fixed_tp_rr

    trades = []
    busy = -1
    cool = -1

    for cand in cands:
        (
            i,
            d,
            sl_dist,
            orig_tp_rr,
            orig_be_r,
            orig_trail_r,
            orig_trail_mult,
            atr_ref,
            max_hold_h,
            cool_h,
        ) = cand
        j0 = i + 1
        if j0 >= n:
            continue
        ts = int(t_ms[j0])
        if ts < start_ms or ts >= end_ms:
            continue
        if ts < busy or ts < cool:
            continue

        hr = int((ts // HOUR_MS) % 24)
        if hr in skip_hours:
            continue

        bid = float(opens[j0])
        entry = (bid + sp + slip) if d == 1 else (bid - slip)
        R = float(sl_dist)
        stop = entry - d * R

        use_orig_trail = fixed_tp_rr is None
        tp_rr = float(fixed_tp_rr) if fixed_tp_rr is not None else float(orig_tp_rr)
        target = entry + d * tp_rr * R
        be_lvl = entry + d * orig_be_r * R
        trail_lvl = entry + d * orig_trail_r * R
        tp1_lvl = entry + d * p_trig * R
        max_tx = ts + int(max_hold_h) * HOUR_MS

        use_partial = p_frac > 0.0
        part1_done = False
        part1_tx = ts
        be_armed = False
        trail_armed = False
        ext = entry

        rem_frac = 1.0
        closed_legs: List[Tuple[float, float, int]] = []
        pc_events: List[Dict[str, Any]] = []
        last_preclose_week = None

        exit_ms = ts
        exit_px = entry
        rem_r = 0.0
        reason = "eod"

        for k in range(j0, n):
            if d == 1:
                if L[k] <= stop:
                    exit_ms = int(t_ms[k])
                    exit_px = stop - slip
                    rem_r = (exit_px - entry) / R
                    reason = "sl"
                    break
                if use_partial and (not part1_done) and H[k] >= tp1_lvl:
                    part1_done = True
                    part1_tx = int(t_ms[k])
                    if use_g3:
                        cf = p_frac * rem_frac
                        closed_legs.append((cf, p_trig, part1_tx))
                        rem_frac -= cf
                    if sl_after == "BE":
                        stop = max(stop, entry + 0.05 * R)
                    elif sl_after == "HALF":
                        stop = max(stop, entry - 0.50 * R)
                if H[k] >= target:
                    exit_ms = int(t_ms[k])
                    exit_px = target
                    rem_r = tp_rr
                    reason = "tp"
                    break
                if int(t_ms[k]) >= max_tx:
                    exit_ms = int(t_ms[k])
                    exit_px = C_[k] - slip
                    rem_r = (exit_px - entry) / R
                    reason = "time"
                    break
                hh = float(H[k])
                if hh > ext:
                    ext = hh
                if use_orig_trail:
                    if (not be_armed) and orig_be_r < 90 and H[k] >= be_lvl:
                        be_armed = True
                        stop = max(stop, entry)
                    if orig_trail_r < 90 and orig_trail_mult > 0 and H[k] >= trail_lvl:
                        trail_armed = True
                    if trail_armed:
                        cand_sl = ext - orig_trail_mult * atr_ref
                        if cand_sl > stop and cand_sl < C_[k]:
                            stop = cand_sl
            else:
                if (H[k] + sp) >= stop:
                    exit_ms = int(t_ms[k])
                    exit_px = stop + slip
                    rem_r = (entry - exit_px) / R
                    reason = "sl"
                    break
                if use_partial and (not part1_done) and (L[k] + sp) <= tp1_lvl:
                    part1_done = True
                    part1_tx = int(t_ms[k])
                    if use_g3:
                        cf = p_frac * rem_frac
                        closed_legs.append((cf, p_trig, part1_tx))
                        rem_frac -= cf
                    if sl_after == "BE":
                        stop = min(stop, entry - 0.05 * R)
                    elif sl_after == "HALF":
                        stop = min(stop, entry + 0.50 * R)
                if (L[k] + sp) <= target:
                    exit_ms = int(t_ms[k])
                    exit_px = target
                    rem_r = tp_rr
                    reason = "tp"
                    break
                if int(t_ms[k]) >= max_tx:
                    exit_ms = int(t_ms[k])
                    exit_px = C_[k] + sp + slip
                    rem_r = (entry - exit_px) / R
                    reason = "time"
                    break
                ll = float(L[k] + sp)
                if ll < ext:
                    ext = ll
                if use_orig_trail:
                    if (not be_armed) and orig_be_r < 90 and (L[k] + sp) <= be_lvl:
                        be_armed = True
                        stop = min(stop, entry)
                    if orig_trail_r < 90 and orig_trail_mult > 0 and (L[k] + sp) <= trail_lvl:
                        trail_armed = True
                    if trail_armed:
                        cand_sl = ext + orig_trail_mult * atr_ref
                        if cand_sl < stop and cand_sl > (C_[k] + sp):
                            stop = cand_sl

            if use_g3:
                tk_ms = int(t_ms[k])
                ev = g3_plugin.check_preclose(tk_ms)
                if ev is not None and ev.trigger_date.isocalendar()[:2] != last_preclose_week:
                    last_preclose_week = ev.trigger_date.isocalendar()[:2]
                    mkt_ex = (C_[k] - slip) if d == 1 else (C_[k] + sp + slip)
                    unr_r = d * (mkt_ex - entry) / R
                    cf = float(g3_plugin.cfg.g3_derisk_frac) * rem_frac
                    closed_legs.append((cf, unr_r, tk_ms))
                    rem_frac -= cf
                    pc_events.append(
                        {
                            "ts_ms": tk_ms,
                            "frac": round(cf, 6),
                            "exit_r": float(unr_r),
                            "reason": "g3_holiday_preclose_50"
                            if ev.event_type != "REGULAR_FRIDAY"
                            else "g3_fri_derisk_50",
                            "event_type": ev.event_type,
                            "holiday_name": ev.holiday_name,
                        }
                    )
        else:
            exit_ms = int(t_ms[n - 1])
            exit_px = (C_[n - 1] - slip) if d == 1 else (C_[n - 1] + sp + slip)
            rem_r = d * (exit_px - entry) / R
            reason = "eod"

        if spec.vkind == "const":
            r_usd_001 = R * spec.vval
        else:
            r_usd_001 = R * spec.vval / exit_px

        sw_rate = swl if d == 1 else sws
        if not use_g3:
            if part1_done:
                gross_r = p_frac * p_trig + (1.0 - p_frac) * rem_r
                sw_usd = (
                    p_frac * nights_exness(ts, part1_tx, tmod)
                    + (1.0 - p_frac) * nights_exness(ts, exit_ms, tmod)
                ) * sw_rate
            else:
                gross_r = rem_r
                sw_usd = nights_exness(ts, exit_ms, tmod) * sw_rate
        else:
            closed_legs.append((rem_frac, rem_r, exit_ms))
            gross_r = sum(f * r for f, r, _ in closed_legs)
            sw_usd = sum(f * nights_exness(ts, tx, tmod) * sw_rate for f, _, tx in closed_legs)

        net_r = gross_r + (sw_usd / r_usd_001)
        if comm_001 > 0.0 and r_usd_001 > 1e-9:
            net_r -= comm_001 / r_usd_001

        busy = exit_ms
        cool = exit_ms + int(cool_h) * HOUR_MS
        trades.append((ts, exit_ms, d, net_r, r_usd_001, reason, entry, R, tuple(pc_events)))
    return trades


def generate_all_sleeve_signals(
    start_ms: int,
    end_ms: int,
    w_runner: float,
    w_highwr: float,
    runner_exits: Dict[str, SleeveExitConfig],
    highwr_exits: Dict[str, SleeveExitConfig],
    *,
    broker: Optional[BrokerAccountProfile] = None,
    cost_mult: float = 1.0,
    g3_plugin: Optional[G3WeekendDeriskPlugin] = None,
    xau_filter: str = XAU_FILTER_X3_W1_FRI15,
) -> List[SleeveTradeSignal]:
    """Generate strictly chronological 3-sleeve signals for Runner (1.0/0.0) or Blend_50_50 (0.5/0.5)."""
    with _upstream_engine_ctx():
        import causal_catalog as C
        import run_loop3 as L3
        import run_loop4 as L4

    bprof = broker or get_broker_profile("FROZEN_PARITY")
    specs_base = C.build_specs()

    eu_F = L3.build_features(L3.load_h1("EURUSD"))
    eu_cands = _norm_cands(L3.generate_candidates("EURUSD", eu_F, specs_base["EURUSD"], "A", 1.0))

    raw_l4, conv_refs = L4.load_all_pairs()
    uj_F = L4.build_features(raw_l4["USDJPY"], conv_refs)
    uj_cands = _norm_cands(L4.generate_candidates(uj_F, specs_base["USDJPY"], "FX-1", 1.0))

    xau_run = replay_xau_sleeve_bars(
        start_ms,
        end_ms,
        runner_exits["XAU"],
        broker=bprof,
        cost_mult=cost_mult,
        g3_plugin=g3_plugin,
        xau_filter=xau_filter,
    )
    eu_run = replay_h1_sleeve_bars(
        "EURUSD",
        eu_F,
        eu_cands,
        skip_hours=set(range(7, 12)),
        exit_cfg=runner_exits["EU"],
        start_ms=start_ms,
        end_ms=end_ms,
        broker=bprof,
        cost_mult=cost_mult,
        g3_plugin=g3_plugin,
    )
    uj_run = replay_h1_sleeve_bars(
        "USDJPY",
        uj_F,
        uj_cands,
        skip_hours=set(range(0, 7)),
        exit_cfg=runner_exits["UJ"],
        start_ms=start_ms,
        end_ms=end_ms,
        broker=bprof,
        cost_mult=cost_mult,
        g3_plugin=g3_plugin,
    )

    if w_highwr > 0.0:
        xau_hwr = replay_xau_sleeve_bars(
            start_ms,
            end_ms,
            highwr_exits["XAU"],
            broker=bprof,
            cost_mult=cost_mult,
            g3_plugin=g3_plugin,
            xau_filter=xau_filter,
        )
        eu_hwr = replay_h1_sleeve_bars(
            "EURUSD",
            eu_F,
            eu_cands,
            skip_hours=set(range(7, 12)),
            exit_cfg=highwr_exits["EU"],
            start_ms=start_ms,
            end_ms=end_ms,
            broker=bprof,
            cost_mult=cost_mult,
            g3_plugin=g3_plugin,
        )
        uj_hwr = uj_run
    else:
        xau_hwr, eu_hwr, uj_hwr = xau_run, eu_run, uj_run

    pairs = [
        ("XAU", "XAUUSD", xau_run, xau_hwr),
        ("EU", "EURUSD", eu_run, eu_hwr),
        ("UJ", "USDJPY", uj_run, uj_hwr),
    ]

    signals: List[SleeveTradeSignal] = []
    for slv, sym, run_list, hwr_list in pairs:
        spec = bprof.specs[sym]
        hmap = {t[0]: t for t in hwr_list}
        for tr in run_list:
            entry_ms, r_exit_ms, d, r_net, r_usd, reason, entry_px, sl_dist, r_pcs = tr
            th = hmap.get(entry_ms, tr)
            h_exit_ms = th[1]
            h_net = th[3]
            if w_highwr > 0.0:
                eff_exit_ms = max(int(r_exit_ms), int(h_exit_ms))
                eff_r = w_runner * float(r_net) + w_highwr * float(h_net)
            else:
                eff_exit_ms = int(r_exit_ms)
                eff_r = float(r_net)

            signals.append(
                SleeveTradeSignal(
                    sleeve=slv,
                    symbol=sym,
                    entry_ms=int(entry_ms),
                    exit_ms=int(eff_exit_ms),
                    direction=int(d),
                    entry_px=float(entry_px),
                    sl_dist=float(sl_dist),
                    r_usd_001=float(r_usd),
                    live_spread=float(spec.sp * cost_mult),
                    net_r=float(eff_r),
                    reason=str(reason),
                    runner_r=float(r_net),
                    highwr_r=float(h_net),
                    runner_exit_ms=int(r_exit_ms),
                    highwr_exit_ms=int(h_exit_ms),
                    spec_spread=float(spec.sp),
                    spec_slip=float(spec.slip),
                    partial_closes=r_pcs,
                )
            )

    signals.sort(key=lambda s: (s.entry_ms, SLEEVE_PRIORITY.get(s.sleeve, 9)))
    return signals
