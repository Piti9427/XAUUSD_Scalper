"""Chronological bar-by-bar Shadow-Parity Engine v3 with Broker Profiles, Holiday-Aware Pre-Close,
Modular Toggleable Guardrail Plugins (R2_DD6_REC3, N4c, G3_DERISK_50, RR1_WIN365, MTD_SOFT20),
Loop 15-17 champion controls, and Crash-Safe Atomic Persistence."""

from collections import deque
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .config import ChampionProfile, DAY_MS, HOUR_MS, SLEEVE_PRIORITY, xau_entry_allowed
from .guards import (
    AlertDispatcher,
    G3WeekendDeriskPlugin,
    MTDSoftTrimPlugin,
    MultiSymbolRiskGuards,
    N4cNewsSpikeGuardPlugin,
    OrderRetryAndCatchupExecutor,
    R2DrawdownThrottlePlugin,
    RR1Win365Plugin,
    iso_week_key,
    utc_day_key,
)
from .sizing import S4House225Sizer
from .sleeves import QuoteDeltaLogger, SleeveTradeSignal
from .state_store import AtomicStateStore, EngineState, OpenPosition


class ShadowParityEngine:
    """Production-grade standalone shadow engine v3 with 0-diff backtest parity and crash-safe state persistence."""

    def __init__(
        self,
        profile: ChampionProfile,
        store: AtomicStateStore,
        *,
        initial_equity: float = 5000.0,
        start_ms: int = 0,
        alerts: Optional[AlertDispatcher] = None,
        retry_executor: Optional[OrderRetryAndCatchupExecutor] = None,
        h1_spike_tables: Optional[Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]] = None,
        enable_margin_guard: bool = True,
        enable_staleness_guard: bool = True,
        enable_spread_guard: bool = True,
        resume: bool = True,
    ):
        self.profile = profile
        self.store = store
        self.alerts = alerts or AlertDispatcher()
        self.guards = MultiSymbolRiskGuards(profile.guards, alerts=self.alerts)
        self.retry_executor = retry_executor or OrderRetryAndCatchupExecutor(
            profile.guards, alerts=self.alerts
        )
        self.sizer = S4House225Sizer(profile.sizing)
        self.quote_logger = QuoteDeltaLogger(specs=profile.broker.specs)

        # Modular guardrail plugins (all default OFF unless toggled in profile.plugins)
        self.r2_plugin = R2DrawdownThrottlePlugin(profile.plugins)
        self.n4c_plugin = N4cNewsSpikeGuardPlugin(profile.plugins, h1_tables=h1_spike_tables)
        self.g3_plugin = G3WeekendDeriskPlugin(profile.plugins)
        self.rr1_plugin = RR1Win365Plugin(profile.plugins)
        self.mtd_plugin = MTDSoftTrimPlugin(profile.plugins)

        self.enable_margin_guard = enable_margin_guard
        self.enable_staleness_guard = enable_staleness_guard
        self.enable_spread_guard = enable_spread_guard

        loaded = store.load() if resume else None
        if loaded is not None:
            if loaded.profile_id != profile.profile_id:
                raise ValueError(
                    f"State profile mismatch: {loaded.profile_id} != {profile.profile_id}"
                )
            self.state = loaded
            self.state.telemetry["crash_recoveries"] = (
                self.state.telemetry.get("crash_recoveries", 0) + 1
            )
            self.store.record_event(
                self.state.last_processed_ms,
                "CRASH_RECOVERY",
                None,
                {
                    "settled_equity": self.state.settled_equity,
                    "hwm_equity": self.state.hwm_equity,
                    "r2_throttled": self.state.r2_throttled,
                    "open_positions": len(self.state.open_positions),
                    "partial_close_ledger_len": len(self.state.partial_close_ledger),
                    "processed_signals": len(self.state.processed_signal_keys),
                },
            )
        else:
            self.state = EngineState(
                profile_id=profile.profile_id,
                broker_id=profile.broker.broker_id,
                swap_mode=profile.broker.swap_mode,
                start_ms=int(start_ms),
                initial_equity=float(initial_equity),
                settled_equity=float(initial_equity),
                hwm_equity=float(initial_equity),
                eq_history=[[int(start_ms), float(initial_equity)]],
                rr1_window=[[int(start_ms), float(initial_equity)]],
                mtd_ym=MTDSoftTrimPlugin.utc_ym(int(start_ms) if start_ms else 0),
                mtd_start_eq=float(initial_equity),
            )
            self.store.save_atomic(self.state)

        if not self.state.rr1_window:
            self.state.rr1_window = [[int(self.state.start_ms), float(self.state.initial_equity)]]
        if int(self.state.mtd_ym) <= 0:
            self.state.mtd_ym = MTDSoftTrimPlugin.utc_ym(
                int(self.state.start_ms) if self.state.start_ms else 0
            )
            self.state.mtd_start_eq = float(self.state.initial_equity)
        self._rr1_dq = deque((int(x[0]), float(x[1])) for x in self.state.rr1_window)

        self._processed_set = set(self.state.processed_signal_keys)
        self._recorded_pc_ids = {str(x["pc_id"]) for x in self.state.partial_close_ledger}

    def _sync_rr1_window(self) -> None:
        self.state.rr1_window = [[int(ts), float(eq)] for ts, eq in self._rr1_dq]

    def _sleeve_weight(self, sleeve: str) -> float:
        weights = self.profile.sleeve_weights or {}
        return float(weights.get(sleeve, 1.0))

    def _apply_rr1_transition(self, ts_ms: int, symbol: Optional[str], wdd_pct: float) -> None:
        if not self.rr1_plugin.enabled:
            self.state.rr1_throttled = False
            return
        new_th, ev = self.rr1_plugin.update_state(self.state.rr1_throttled, wdd_pct)
        self.state.rr1_throttled = new_th
        if ev == "RR1_THROTTLE_ENGAGED":
            self.state.telemetry["rr1_throttle_entries"] = (
                self.state.telemetry.get("rr1_throttle_entries", 0) + 1
            )
            self.store.record_event(ts_ms, ev, symbol, {"wdd_pct": round(wdd_pct, 4)})
        elif ev == "RR1_THROTTLE_REARMED":
            self.state.telemetry["rr1_throttle_recoveries"] = (
                self.state.telemetry.get("rr1_throttle_recoveries", 0) + 1
            )
            self.store.record_event(ts_ms, ev, symbol, {"wdd_pct": round(wdd_pct, 4)})

    def _record_partial_closes_for_pos(self, pos: Dict[str, Any], up_to_ms: int) -> None:
        """Persist any G3 weekend/holiday partial-close legs with ts_ms <= up_to_ms idempotently."""
        pcs = pos.get("partial_closes") or []
        if not pcs:
            return
        for idx, pc in enumerate(pcs):
            ts_ms = int(pc["ts_ms"])
            if ts_ms > up_to_ms:
                continue
            pc_id = f"{pos['pos_id']}:pc:{idx}:{ts_ms}"
            if pc_id in self._recorded_pc_ids:
                continue
            frac = float(pc["frac"])
            exit_r = float(pc["exit_r"])
            units_closed = round(float(pos["units"]) * frac, 6)
            pnl_est = units_closed * float(pos["r_usd_001"]) * exit_r
            entry = {
                "pc_id": pc_id,
                "pos_id": str(pos["pos_id"]),
                "sleeve": str(pos["sleeve"]),
                "symbol": str(pos["symbol"]),
                "ts_ms": ts_ms,
                "frac": frac,
                "exit_r": exit_r,
                "units_closed": units_closed,
                "pnl_usd_est": round(pnl_est, 6),
                "reason": str(pc["reason"]),
                "event_type": str(pc["event_type"]),
                "holiday_name": str(pc["holiday_name"]),
            }
            self.state.partial_close_ledger.append(entry)
            self._recorded_pc_ids.add(pc_id)
            self.state.telemetry["g3_partial_closes"] = (
                self.state.telemetry.get("g3_partial_closes", 0) + 1
            )
            if entry["event_type"] != "REGULAR_FRIDAY":
                self.state.telemetry["g3_holiday_precloses"] = (
                    self.state.telemetry.get("g3_holiday_precloses", 0) + 1
                )
            self.store.record_partial_close(entry, self.profile.profile_id)

    def _settle_until(self, now_ms: int) -> int:
        """Settle all open positions with exit_ms <= now_ms in strict chronological order."""
        if not self.state.open_positions:
            return 0

        # Record any intermediate G3 partial-close legs on still-open positions up to now_ms
        for pos in self.state.open_positions:
            self._record_partial_closes_for_pos(pos, now_ms)

        closing = [p for p in self.state.open_positions if int(p["exit_ms"]) <= now_ms]
        if not closing:
            return 0

        self.state.open_positions = [
            p for p in self.state.open_positions if int(p["exit_ms"]) > now_ms
        ]
        closing.sort(key=lambda p: (int(p["exit_ms"]), SLEEVE_PRIORITY.get(p["sleeve"], 9)))

        for pos in closing:
            ex_ms = int(pos["exit_ms"])
            self._record_partial_closes_for_pos(pos, ex_ms)

            units = float(pos["units"])
            r_usd_001 = float(pos["r_usd_001"])
            raw_r = float(pos["raw_r"])
            weighted_r = float(pos["weighted_r"])

            pnl_usd = units * r_usd_001 * raw_r
            if self.mtd_plugin.enabled:
                new_ym, new_mstart = self.mtd_plugin.on_settle_month(
                    self.state.mtd_ym, self.state.mtd_start_eq, ex_ms, self.state.settled_equity
                )
                self.state.mtd_ym = new_ym
                self.state.mtd_start_eq = new_mstart
            self.state.settled_equity += pnl_usd
            if self.state.settled_equity < 0.0:
                self.state.settled_equity = 0.0
            if self.state.settled_equity > self.state.hwm_equity:
                self.state.hwm_equity = self.state.settled_equity

            dd_pct = (
                (self.state.hwm_equity - self.state.settled_equity) / self.state.hwm_equity * 100.0
                if self.state.hwm_equity > 0.0
                else 100.0
            )
            if dd_pct > self.state.max_dd_pct:
                self.state.max_dd_pct = dd_pct

            # Update R2_DD6_REC3 drawdown throttle strictly causally upon trade settlement
            if self.r2_plugin.enabled:
                new_th, ev = self.r2_plugin.update_state(self.state.r2_throttled, dd_pct)
                self.state.r2_throttled = new_th
                if ev == "R2_THROTTLE_ENGAGED":
                    self.state.telemetry["r2_throttle_entries"] = (
                        self.state.telemetry.get("r2_throttle_entries", 0) + 1
                    )
                    self.store.record_event(ex_ms, ev, pos["symbol"], {"dd_pct": round(dd_pct, 4)})
                elif ev == "R2_THROTTLE_REARMED":
                    self.state.telemetry["r2_throttle_recoveries"] = (
                        self.state.telemetry.get("r2_throttle_recoveries", 0) + 1
                    )
                    self.store.record_event(ex_ms, ev, pos["symbol"], {"dd_pct": round(dd_pct, 4)})

            if self.rr1_plugin.enabled:
                self.rr1_plugin.push_win(self._rr1_dq, ex_ms, self.state.settled_equity)
                wdd_pct = self.rr1_plugin.window_dd_pct(
                    self._rr1_dq, ex_ms, self.state.settled_equity
                )
                self._apply_rr1_transition(ex_ms, pos["symbol"], wdd_pct)
                self._sync_rr1_window()

            dk = utc_day_key(ex_ms)
            self.state.daily_r[dk] = float(self.state.daily_r.get(dk, 0.0)) + weighted_r
            wk = iso_week_key(ex_ms)
            self.state.weekly_r[wk] = float(self.state.weekly_r.get(wk, 0.0)) + weighted_r

            self.state.eq_history.append([ex_ms, self.state.settled_equity])
            self.state.total_settled_trades += 1

            self.store.record_settled_trade(
                pos=pos,
                profile_id=self.profile.profile_id,
                pnl_usd=pnl_usd,
                settled_eq_after=self.state.settled_equity,
                hwm_eq_after=self.state.hwm_equity,
            )

        return len(closing)

    def process_signal(
        self,
        sig: SleeveTradeSignal,
        *,
        now_ms: Optional[int] = None,
        last_tick_ms: Optional[int] = None,
        broker_connected: bool = True,
        submit_fn: Optional[Callable[[int], float]] = None,
        checkpoint: bool = True,
    ) -> Tuple[bool, str]:
        """Process one chronological sleeve entry signal with full guards, v2 plugins, sizing, and atomic persistence."""
        eval_ms = int(now_ms if now_ms is not None else sig.entry_ms)
        sig_key = f"{sig.entry_ms}:{sig.sleeve}"

        # Idempotent restart guard: never double-process a signal already persisted before crash
        if sig_key in self._processed_set:
            return False, "ALREADY_PROCESSED"

        # 1. Settle any closed positions up to entry_ms
        self._settle_until(sig.entry_ms)

        # 1b. Causal XAU calendar filter (X0 keep / X1 skip W1 / X3 skip W1+FRI15)
        if sig.sleeve == "XAU":
            dt = datetime.fromtimestamp(sig.entry_ms / 1000.0, tz=timezone.utc)
            if not xau_entry_allowed(self.profile.xau_filter, sig.direction, dt.weekday(), dt.hour):
                self.state.telemetry["xau_filter_blocks"] = (
                    self.state.telemetry.get("xau_filter_blocks", 0) + 1
                )
                self.store.record_event(
                    sig.entry_ms,
                    "XAU_FILTER_SKIP",
                    sig.symbol,
                    {
                        "xau_filter": self.profile.xau_filter,
                        "direction": sig.direction,
                        "dow": dt.weekday(),
                        "hour": dt.hour,
                    },
                )
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, "XAU_FILTER_SKIP"

        # Record quote delta telemetry for live/shadow parity tracking
        self.quote_logger.log(sig.entry_ms, sig.symbol, live_spread=sig.live_spread)

        # 2. Rollover blackout (21:00-22:59 UTC)
        g_roll = self.guards.check_rollover_blackout(sig.entry_ms)
        if not g_roll.allowed:
            self.state.telemetry["rollover_blocks"] += 1
            self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
            return False, g_roll.reason_code

        # 3. Daily (-2R) & Weekly (-3R) loss halts
        g_dw = self.guards.check_daily_weekly_halts(
            sig.entry_ms, self.state.daily_r, self.state.weekly_r
        )
        if not g_dw.allowed:
            if g_dw.reason_code == "DAILY_LOSS_HALT":
                self.state.telemetry["daily_halt_blocks"] += 1
            else:
                self.state.telemetry["weekly_halt_blocks"] += 1
            self.store.record_event(sig.entry_ms, g_dw.reason_code, sig.symbol, g_dw.detail)
            self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
            return False, g_dw.reason_code

        # 4. Feed staleness & broker healthcheck watchdog (ISS-07)
        if self.enable_staleness_guard:
            tick_ts = int(last_tick_ms if last_tick_ms is not None else sig.entry_ms)
            self.state.last_symbol_tick_ms[sig.symbol] = tick_ts
            g_stale = self.guards.check_feed_staleness(
                now_ms=eval_ms,
                symbol=sig.symbol,
                last_tick_ms=tick_ts,
                broker_connected=broker_connected,
            )
            if not g_stale.allowed:
                self.state.telemetry["staleness_blocks"] += 1
                self.store.record_event(eval_ms, g_stale.reason_code, sig.symbol, g_stale.detail)
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, g_stale.reason_code

        # 5. Live Spread Guard (spread / sl_dist <= 0.08)
        if self.enable_spread_guard:
            g_sp = self.guards.check_live_spread(
                sig.entry_ms, sig.symbol, sig.live_spread, sig.sl_dist
            )
            if not g_sp.allowed:
                self.state.telemetry["spread_guard_blocks"] += 1
                self.store.record_event(sig.entry_ms, g_sp.reason_code, sig.symbol, g_sp.detail)
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, g_sp.reason_code

        # 5b. Modular Plugin: N4c News/Volatility Spike Guard (default OFF)
        n4c_risk_mult = 1.0
        if self.n4c_plugin.enabled:
            spec = self.profile.broker.specs[sig.symbol]
            g_n4c, n4c_risk_mult = self.n4c_plugin.evaluate_entry(
                entry_ms=sig.entry_ms,
                sleeve=sig.sleeve,
                r_usd_001=sig.r_usd_001,
                spread_price=sig.live_spread,
                vkind=spec.vkind,
                vval=spec.vval,
            )
            if not g_n4c.allowed:
                if g_n4c.reason_code == "N4C_MACRO_BLACKOUT":
                    self.state.telemetry["n4c_macro_blocks"] = (
                        self.state.telemetry.get("n4c_macro_blocks", 0) + 1
                    )
                elif g_n4c.reason_code == "N4C_SPIKE_BLOCK":
                    self.state.telemetry["n4c_spike_blocks"] = (
                        self.state.telemetry.get("n4c_spike_blocks", 0) + 1
                    )
                else:
                    self.state.telemetry["n4c_spread_blocks"] = (
                        self.state.telemetry.get("n4c_spread_blocks", 0) + 1
                    )
                self.store.record_event(sig.entry_ms, g_n4c.reason_code, sig.symbol, g_n4c.detail)
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, g_n4c.reason_code
            if n4c_risk_mult < 1.0:
                self.state.telemetry["n4c_trim_trades"] = (
                    self.state.telemetry.get("n4c_trim_trades", 0) + 1
                )

        if sig.r_usd_001 <= 1e-9 or self.state.settled_equity <= 0.0:
            self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
            return False, "INVALID_RISK_OR_EQUITY"

        # 5c. RR1_WIN365 re-eval on entry (window peak may expire without a new settlement)
        if self.rr1_plugin.enabled:
            wdd_pct = self.rr1_plugin.window_dd_pct(
                self._rr1_dq, sig.entry_ms, self.state.settled_equity
            )
            self._apply_rr1_transition(sig.entry_ms, sig.symbol, wdd_pct)
            self._sync_rr1_window()

        # 5d. Causal MTD_SOFT20 month reset + 0.50x trim (never hard-stops)
        mtd_mult = 1.0
        if self.mtd_plugin.enabled:
            new_ym, new_mstart, mtd_mult, trimmed = self.mtd_plugin.entry_state(
                self.state.mtd_ym, self.state.mtd_start_eq, sig.entry_ms, self.state.settled_equity
            )
            self.state.mtd_ym = new_ym
            self.state.mtd_start_eq = new_mstart
            if trimmed:
                self.state.telemetry["mtd_soft_trim_trades"] = (
                    self.state.telemetry.get("mtd_soft_trim_trades", 0) + 1
                )

        # 6. Strictly causal S4_House225 sizing (Cent-lot + R2/RR1 throttle + N4c/MTD/weight)
        eq_hist_tuples = [(int(x[0]), float(x[1])) for x in self.state.eq_history]
        r2_active = bool(self.r2_plugin.enabled and self.state.r2_throttled)
        rr1_active = bool(self.rr1_plugin.enabled and self.state.rr1_throttled)
        sleeve_w = self._sleeve_weight(sig.sleeve)
        extra_mult = float(n4c_risk_mult) * float(sleeve_w) * float(mtd_mult)
        if rr1_active:
            extra_mult *= float(self.profile.plugins.rr1_risk_scale)
            self.state.telemetry["rr1_throttled_trades"] = (
                self.state.telemetry.get("rr1_throttled_trades", 0) + 1
            )
        sz = self.sizer.compute(
            settled_equity=self.state.settled_equity,
            hwm_equity=self.state.hwm_equity,
            eq_history=eq_hist_tuples,
            initial_equity=self.state.initial_equity,
            entry_ms=sig.entry_ms,
            r_usd_001=sig.r_usd_001,
            r2_throttled=r2_active,
            r2_risk_scale=self.profile.plugins.r2_risk_scale,
            extra_risk_mult=extra_mult,
        )
        if r2_active:
            self.state.telemetry["r2_throttled_trades"] = (
                self.state.telemetry.get("r2_throttled_trades", 0) + 1
            )

        # 7. Multi-symbol Margin Guard (margin_level >= 500%) (ISS-07)
        proposed_margin = self.guards.estimate_required_margin_usd(
            sig.symbol, sz.units, sig.entry_px
        )
        if self.enable_margin_guard:
            g_mrg = self.guards.check_margin_level(
                ts_ms=sig.entry_ms,
                equity_usd=self.state.settled_equity,
                open_positions=self.state.open_positions,
                proposed_symbol=sig.symbol,
                proposed_units=sz.units,
                proposed_price=sig.entry_px,
            )
            if not g_mrg.allowed:
                self.state.telemetry["margin_guard_blocks"] += 1
                self.store.record_event(sig.entry_ms, g_mrg.reason_code, sig.symbol, g_mrg.detail)
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, g_mrg.reason_code

        # 8. Order submission with exponential backoff retry (ISS-08)
        if submit_fn is not None:
            res = self.retry_executor.execute_with_retry(eval_ms, sig.symbol, submit_fn)
            if res.attempts > 1:
                self.state.telemetry["order_retries"] += res.attempts - 1
            if not res.filled:
                self.state.telemetry["order_retry_failures"] += 1
                self.store.record_event(eval_ms, res.status, sig.symbol, asdict(res))
                self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
                return False, res.status
            if res.status == "FILLED_AFTER_RETRY":
                self.state.telemetry["order_retry_recoveries"] += 1

        if sz.min_lot_clamped:
            self.state.min_lot_hits += 1
        if sz.realized_risk_pct > self.state.max_realized_risk_pct:
            self.state.max_realized_risk_pct = float(sz.realized_risk_pct)

        pos = OpenPosition(
            pos_id=sig_key,
            sleeve=sig.sleeve,
            symbol=sig.symbol,
            direction=sig.direction,
            entry_ms=sig.entry_ms,
            exit_ms=sig.exit_ms,
            units=sz.units,
            r_usd_001=sig.r_usd_001,
            raw_r=sig.net_r,
            weighted_r=float(sig.net_r) * float(sleeve_w),
            reason=sig.reason,
            entry_px=sig.entry_px,
            sl_dist=sig.sl_dist,
            required_margin_usd=proposed_margin,
            risk_pct=sz.risk_pct,
            settled_eq_at_entry=self.state.settled_equity,
            runner_r=sig.runner_r,
            highwr_r=sig.highwr_r,
            partial_closes=[dict(pc) for pc in sig.partial_closes],
        )
        self.state.open_positions.append(asdict(pos))
        self.state.total_accepted_trades += 1
        self._mark_processed(sig_key, sig.entry_ms, checkpoint=checkpoint)
        return True, "ACCEPTED"

    def _mark_processed(self, sig_key: str, ts_ms: int, checkpoint: bool = True) -> None:
        self._processed_set.add(sig_key)
        self.state.processed_signal_keys.append(sig_key)
        if ts_ms > self.state.last_processed_ms:
            self.state.last_processed_ms = int(ts_ms)
        self._sync_rr1_window()
        if checkpoint:
            self.store.save_atomic(self.state)

    def run_replay(
        self,
        signals: List[SleeveTradeSignal],
        end_ms: int,
        *,
        checkpoint_every: int = 1,
    ) -> Dict[str, Any]:
        """Run full chronological replay over signals and settle all remaining positions at end_ms."""
        for idx, sig in enumerate(signals):
            do_ckpt = (checkpoint_every <= 1) or ((idx + 1) % checkpoint_every == 0)
            self.process_signal(sig, checkpoint=do_ckpt)
        self.finalize(end_ms)
        return self.compute_summary(end_ms)

    def finalize(self, end_ms: int) -> None:
        self._settle_until(end_ms + 365 * DAY_MS)
        self._sync_rr1_window()
        self.store.save_atomic(self.state)

    def build_heartbeat(self, end_ms: int) -> Dict[str, Any]:
        """Structured JSON heartbeat + telemetry payload for shadow burn-in monitoring."""
        summary = self.compute_summary(end_ms)
        return {
            "schema_version": self.state.schema_version,
            "mode": "OFFLINE_REPLAY_DRY_RUN",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "profile_id": self.profile.profile_id,
            "broker_id": self.profile.broker.broker_id,
            "swap_mode": self.profile.broker.swap_mode,
            "lot_step_std": round(self.profile.broker.lot_step_units * 0.01, 4),
            "comm_per_std_lot_usd": round(self.profile.broker.comm_001 * 100.0, 2),
            "xau_filter": self.profile.xau_filter,
            "sleeve_weights": dict(self.profile.sleeve_weights),
            "global_scale": self.profile.global_scale,
            "weekly_loss_cap_r": self.profile.guards.weekly_loss_cap_r,
            "plugins": {
                "enable_r2_dd_throttle": self.profile.plugins.enable_r2_dd_throttle,
                "enable_n4c_news_spike_guard": self.profile.plugins.enable_n4c_news_spike_guard,
                "enable_g3_weekend_derisk": self.profile.plugins.enable_g3_weekend_derisk,
                "g3_preclose_hour_utc": self.profile.plugins.g3_preclose_hour_utc,
                "g3_holiday_aware": self.profile.plugins.g3_holiday_aware,
                "enable_rr1_win365": self.profile.plugins.enable_rr1_win365,
                "rr1_dd_trigger_pct": self.profile.plugins.rr1_dd_trigger_pct,
                "rr1_dd_recover_pct": self.profile.plugins.rr1_dd_recover_pct,
                "enable_mtd_soft_trim": self.profile.plugins.enable_mtd_soft_trim,
                "mtd_trigger_pct": self.profile.plugins.mtd_trigger_pct,
                "mtd_risk_mult": self.profile.plugins.mtd_risk_mult,
            },
            "heartbeat": {
                "status": "OK",
                "settled_equity_usd": summary["end_eq"],
                "hwm_equity_usd": summary["hwm_eq"],
                "current_dd_pct": round(
                    (self.state.hwm_equity - self.state.settled_equity)
                    / self.state.hwm_equity
                    * 100.0
                    if self.state.hwm_equity > 0
                    else 0.0,
                    4,
                ),
                "r2_throttled": self.state.r2_throttled,
                "rr1_throttled": self.state.rr1_throttled,
                "mtd_ym": self.state.mtd_ym,
                "mtd_start_eq": self.state.mtd_start_eq,
                "open_positions": len(self.state.open_positions),
                "partial_close_ledger_count": len(self.state.partial_close_ledger),
                "last_processed_ms": self.state.last_processed_ms,
            },
            "summary": summary,
            "quote_delta_summary": self.quote_logger.summary(),
        }

    def compute_summary(self, end_ms: int) -> Dict[str, Any]:
        start_ms = self.state.start_ms
        cap0 = self.state.initial_equity
        eq = self.state.settled_equity
        max_dd_pct = self.state.max_dd_pct
        n = self.state.total_accepted_trades

        idx = pd.date_range(
            pd.Timestamp(start_ms, unit="ms", tz="UTC"),
            pd.Timestamp(end_ms, unit="ms", tz="UTC"),
            freq="W-SUN",
            tz="UTC",
        )
        eq_df = pd.DataFrame(self.state.eq_history, columns=["ts", "eq"])
        eq_df["dt"] = pd.to_datetime(eq_df["ts"], unit="ms", utc=True)
        eq_df = eq_df.groupby("dt")["eq"].last()
        wk_eq = eq_df.reindex(idx, method="ffill").fillna(float(cap0))
        wk_peak = wk_eq.cummax()
        wk_dd_pct = (wk_peak - wk_eq) / wk_peak * 100.0
        ulcer = float(np.sqrt(np.mean(wk_dd_pct.to_numpy() ** 2)))

        yrs = max((end_ms - start_ms) / (365.25 * 24 * HOUR_MS), 0.1)
        cagr = ((eq / cap0) ** (1.0 / yrs) - 1.0) * 100.0 if eq > 0 else -100.0
        cagr_dd = cagr / max_dd_pct if max_dd_pct > 1e-6 else (99.0 if cagr > 0 else 0.0)

        return {
            "profile_id": self.profile.profile_id,
            "broker_id": self.profile.broker.broker_id,
            "swap_mode": self.profile.broker.swap_mode,
            "cap0": cap0,
            "end_eq": round(eq, 2),
            "end_eq_exact": eq,
            "hwm_eq": round(self.state.hwm_equity, 2),
            "hwm_eq_exact": self.state.hwm_equity,
            "cagr_pct": round(cagr, 2),
            "max_dd_pct": round(max_dd_pct, 2),
            "cagr_dd": round(cagr_dd, 2),
            "ulcer": round(ulcer, 2),
            "min_lot_pct": round(self.state.min_lot_hits / n * 100.0, 1) if n else 0.0,
            "max_realized_risk_pct": round(self.state.max_realized_risk_pct, 2),
            "r2_throttled": self.state.r2_throttled,
            "rr1_throttled": self.state.rr1_throttled,
            "n_accepted": n,
            "n_settled": self.state.total_settled_trades,
            "n_partial_closes": len(self.state.partial_close_ledger),
            "telemetry": dict(self.state.telemetry),
        }
