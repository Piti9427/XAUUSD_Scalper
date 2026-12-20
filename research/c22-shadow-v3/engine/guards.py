"""Unified multi-symbol pre-trade risk guards, staleness watchdog, and retry/catch-up executor (ISS-07, ISS-08)."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .calendar import PreCloseEvent, check_preclose_trigger_ms
from .config import (
    DAY_MS,
    EXNESS_SPECS,
    GuardConfig,
    GuardrailPluginConfig,
    HOUR_MS,
    MINUTE_MS,
)


def utc_day_key(ts_ms: int) -> str:
    return str(int(ts_ms) // DAY_MS)


def iso_week_key(ts_ms: int) -> str:
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    iso = dt.isocalendar()
    return f"{iso.year:04d}-W{iso.week:02d}"


def utc_hour(ts_ms: int) -> int:
    return int((int(ts_ms) // HOUR_MS) % 24)


@dataclass
class AlertRecord:
    ts_ms: int
    severity: str
    code: str
    symbol: Optional[str]
    message: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class AlertDispatcher:
    """Structured alert hub with pluggable Telegram/Slack callback hooks."""

    def __init__(self, hooks: Optional[List[Callable[[AlertRecord], None]]] = None):
        self.hooks: List[Callable[[AlertRecord], None]] = list(hooks or [])
        self.history: List[AlertRecord] = []

    def emit(
        self,
        ts_ms: int,
        severity: str,
        code: str,
        message: str,
        symbol: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AlertRecord:
        rec = AlertRecord(
            ts_ms=int(ts_ms),
            severity=severity,
            code=code,
            symbol=symbol,
            message=message,
            metadata=dict(metadata or {}),
        )
        self.history.append(rec)
        for hook in self.hooks:
            hook(rec)
        return rec


@dataclass(frozen=True)
class GuardCheckResult:
    allowed: bool
    reason_code: str
    detail: Dict[str, Any] = field(default_factory=dict)


class MultiSymbolRiskGuards:
    """Enforces rollover blackout, daily/weekly R halts, live spread ratio, margin level >= 500%, and tick/bar freshness."""

    def __init__(self, cfg: GuardConfig, alerts: Optional[AlertDispatcher] = None):
        self.cfg = cfg
        self.alerts = alerts or AlertDispatcher()

    @staticmethod
    def estimate_required_margin_usd(
        symbol: str, units: float, price: float, leverage: Optional[float] = None
    ) -> float:
        """Compute Exness Standard USD margin for units x 0.01 lot on XAUUSD, EURUSD, or USDJPY."""
        spec = EXNESS_SPECS[symbol]
        lots = units * 0.01
        lev = float(leverage if leverage is not None else spec.leverage)
        if symbol == "USDJPY":
            notional_usd = lots * spec.contract_size
        else:
            notional_usd = lots * spec.contract_size * float(price)
        return notional_usd / lev

    def check_rollover_blackout(self, ts_ms: int) -> GuardCheckResult:
        hr = utc_hour(ts_ms)
        if hr in self.cfg.rollover_blackout_utc_hours:
            return GuardCheckResult(False, "ROLLOVER_BLACKOUT", {"utc_hour": hr})
        return GuardCheckResult(True, "OK")

    def check_daily_weekly_halts(
        self,
        ts_ms: int,
        daily_r: Dict[str, float],
        weekly_r: Dict[str, float],
    ) -> GuardCheckResult:
        dk = utc_day_key(ts_ms)
        dr = float(daily_r.get(dk, 0.0))
        if dr <= -abs(self.cfg.daily_loss_cap_r):
            self.alerts.emit(
                ts_ms,
                "WARN",
                "DAILY_LOSS_HALT",
                f"Daily loss cap hit ({dr:.3f}R <= -{self.cfg.daily_loss_cap_r}R)",
                metadata={"day_key": dk, "daily_r": dr},
            )
            return GuardCheckResult(False, "DAILY_LOSS_HALT", {"day_key": dk, "daily_r": dr})

        wk = iso_week_key(ts_ms)
        wr = float(weekly_r.get(wk, 0.0))
        if wr <= -abs(self.cfg.weekly_loss_cap_r):
            self.alerts.emit(
                ts_ms,
                "WARN",
                "WEEKLY_LOSS_HALT",
                f"Weekly loss cap hit ({wr:.3f}R <= -{self.cfg.weekly_loss_cap_r}R)",
                metadata={"week_key": wk, "weekly_r": wr},
            )
            return GuardCheckResult(False, "WEEKLY_LOSS_HALT", {"week_key": wk, "weekly_r": wr})

        return GuardCheckResult(True, "OK", {"daily_r": dr, "weekly_r": wr})

    def check_live_spread(
        self, ts_ms: int, symbol: str, live_spread: float, sl_dist: float
    ) -> GuardCheckResult:
        if sl_dist <= 1e-12:
            return GuardCheckResult(
                False, "INVALID_SL_DIST", {"symbol": symbol, "sl_dist": sl_dist}
            )
        ratio = float(live_spread) / float(sl_dist)
        if ratio > self.cfg.max_spread_to_sl_ratio:
            self.alerts.emit(
                ts_ms,
                "WARN",
                "SPREAD_GUARD_TRIP",
                f"{symbol} spread/SL={ratio:.4f} > {self.cfg.max_spread_to_sl_ratio:.2f}",
                symbol=symbol,
                metadata={"spread": live_spread, "sl_dist": sl_dist, "ratio": ratio},
            )
            return GuardCheckResult(
                False,
                "SPREAD_GUARD_TRIP",
                {"symbol": symbol, "spread": live_spread, "sl_dist": sl_dist, "ratio": ratio},
            )
        return GuardCheckResult(True, "OK", {"ratio": ratio})

    def check_margin_level(
        self,
        ts_ms: int,
        equity_usd: float,
        open_positions: List[Dict[str, Any]],
        proposed_symbol: str,
        proposed_units: float,
        proposed_price: float,
        leverage: Optional[float] = None,
    ) -> GuardCheckResult:
        existing_margin = sum(float(p.get("required_margin_usd", 0.0)) for p in open_positions)
        proposed_margin = self.estimate_required_margin_usd(
            proposed_symbol, proposed_units, proposed_price, leverage=leverage
        )
        total_margin = existing_margin + proposed_margin
        if total_margin <= 1e-12:
            return GuardCheckResult(
                True, "OK", {"margin_level_pct": 99999.0, "total_margin_usd": 0.0}
            )

        margin_level_pct = (float(equity_usd) / total_margin) * 100.0
        if margin_level_pct < self.cfg.min_margin_level_pct:
            self.alerts.emit(
                ts_ms,
                "CRITICAL",
                "MARGIN_GUARD_TRIP",
                f"{proposed_symbol} projected margin level {margin_level_pct:.1f}% < {self.cfg.min_margin_level_pct:.1f}%",
                symbol=proposed_symbol,
                metadata={
                    "equity_usd": equity_usd,
                    "existing_margin_usd": existing_margin,
                    "proposed_margin_usd": proposed_margin,
                    "total_margin_usd": total_margin,
                    "margin_level_pct": margin_level_pct,
                },
            )
            return GuardCheckResult(
                False,
                "MARGIN_GUARD_TRIP",
                {
                    "equity_usd": equity_usd,
                    "total_margin_usd": total_margin,
                    "margin_level_pct": margin_level_pct,
                    "proposed_margin_usd": proposed_margin,
                },
            )
        return GuardCheckResult(
            True,
            "OK",
            {
                "margin_level_pct": margin_level_pct,
                "total_margin_usd": total_margin,
                "proposed_margin_usd": proposed_margin,
            },
        )

    def check_feed_staleness(
        self,
        now_ms: int,
        symbol: str,
        last_tick_ms: Optional[int],
        last_bar_ms: Optional[int] = None,
        broker_connected: bool = True,
    ) -> GuardCheckResult:
        if not broker_connected:
            self.alerts.emit(
                now_ms,
                "CRITICAL",
                "BROKER_DISCONNECTED",
                f"Broker disconnected while evaluating {symbol}",
                symbol=symbol,
            )
            return GuardCheckResult(False, "BROKER_DISCONNECTED", {"symbol": symbol})

        if last_tick_ms is None:
            self.alerts.emit(
                now_ms,
                "CRITICAL",
                "STALE_TICK_MISSING",
                f"No tick timestamp available for {symbol}",
                symbol=symbol,
            )
            return GuardCheckResult(False, "STALE_TICK_MISSING", {"symbol": symbol})

        tick_age_sec = (now_ms - int(last_tick_ms)) / 1000.0
        if tick_age_sec > self.cfg.max_tick_age_sec or tick_age_sec < -5.0:
            self.alerts.emit(
                now_ms,
                "CRITICAL",
                "STALE_TICK_FEED",
                f"{symbol} tick age {tick_age_sec:.1f}s > {self.cfg.max_tick_age_sec:.1f}s",
                symbol=symbol,
                metadata={"tick_age_sec": tick_age_sec},
            )
            return GuardCheckResult(
                False, "STALE_TICK_FEED", {"symbol": symbol, "tick_age_sec": tick_age_sec}
            )

        if last_bar_ms is not None:
            bar_age_sec = (now_ms - int(last_bar_ms)) / 1000.0
            if bar_age_sec > self.cfg.max_bar_age_sec:
                self.alerts.emit(
                    now_ms,
                    "WARN",
                    "STALE_BAR_FEED",
                    f"{symbol} bar age {bar_age_sec:.1f}s > {self.cfg.max_bar_age_sec:.1f}s",
                    symbol=symbol,
                    metadata={"bar_age_sec": bar_age_sec},
                )
                return GuardCheckResult(
                    False, "STALE_BAR_FEED", {"symbol": symbol, "bar_age_sec": bar_age_sec}
                )

        return GuardCheckResult(True, "OK", {"tick_age_sec": tick_age_sec})


@dataclass
class RetryCatchupResult:
    filled: bool
    status: str
    attempts: int
    total_backoff_sec: float
    delay_min: float
    drift_r: float
    fill_price: Optional[float] = None
    error: Optional[str] = None


class OrderRetryAndCatchupExecutor:
    """ISS-08: Exponential backoff order retry (<= 30s) + missed-bar catch-up window (<= 15m, drift <= 0.15R)."""

    def __init__(
        self,
        cfg: GuardConfig,
        alerts: Optional[AlertDispatcher] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ):
        self.cfg = cfg
        self.alerts = alerts or AlertDispatcher()
        self.sleep_fn = sleep_fn or (lambda _sec: None)

    def evaluate_catchup(
        self,
        signal_open_ms: int,
        now_ms: int,
        symbol: str,
        direction: int,
        signal_open_px: float,
        current_px: float,
        sl_dist: float,
    ) -> RetryCatchupResult:
        delay_min = max(0.0, (now_ms - signal_open_ms) / float(MINUTE_MS))
        drift_r = abs(current_px - signal_open_px) / sl_dist if sl_dist > 1e-12 else 999.0

        if delay_min > self.cfg.catchup_max_delay_min:
            self.alerts.emit(
                now_ms,
                "WARN",
                "CATCHUP_SKIP_DELAY",
                f"{symbol} missed-bar delay {delay_min:.1f}m > {self.cfg.catchup_max_delay_min:.1f}m",
                symbol=symbol,
                metadata={"delay_min": delay_min, "drift_r": drift_r},
            )
            return RetryCatchupResult(
                filled=False,
                status="SKIPPED_CATCHUP_DELAY",
                attempts=0,
                total_backoff_sec=0.0,
                delay_min=delay_min,
                drift_r=drift_r,
            )

        if drift_r > self.cfg.catchup_max_drift_r:
            self.alerts.emit(
                now_ms,
                "WARN",
                "CATCHUP_SKIP_DRIFT",
                f"{symbol} catch-up drift {drift_r:.3f}R > {self.cfg.catchup_max_drift_r:.2f}R",
                symbol=symbol,
                metadata={"delay_min": delay_min, "drift_r": drift_r},
            )
            return RetryCatchupResult(
                filled=False,
                status="SKIPPED_CATCHUP_DRIFT",
                attempts=0,
                total_backoff_sec=0.0,
                delay_min=delay_min,
                drift_r=drift_r,
            )

        return RetryCatchupResult(
            filled=True,
            status="FILLED_CATCHUP",
            attempts=1,
            total_backoff_sec=0.0,
            delay_min=delay_min,
            drift_r=drift_r,
            fill_price=current_px,
        )

    def execute_with_retry(
        self,
        ts_ms: int,
        symbol: str,
        submit_fn: Callable[[int], float],
    ) -> RetryCatchupResult:
        """Attempt order submission with exponential backoff capped at retry_max_total_sec (30s)."""
        total_backoff = 0.0
        last_err: Optional[str] = None
        schedule = self.cfg.retry_backoff_schedule_sec
        max_attempts = len(schedule) + 1

        for attempt in range(1, max_attempts + 1):
            try:
                px = float(submit_fn(attempt))
                status = "FILLED_PRIMARY" if attempt == 1 else "FILLED_AFTER_RETRY"
                if attempt > 1:
                    self.alerts.emit(
                        ts_ms,
                        "INFO",
                        "ORDER_RETRY_RECOVERED",
                        f"{symbol} order filled on retry attempt {attempt} (backoff {total_backoff:.1f}s)",
                        symbol=symbol,
                        metadata={"attempts": attempt, "total_backoff_sec": total_backoff},
                    )
                return RetryCatchupResult(
                    filled=True,
                    status=status,
                    attempts=attempt,
                    total_backoff_sec=total_backoff,
                    delay_min=total_backoff / 60.0,
                    drift_r=0.0,
                    fill_price=px,
                )
            except Exception as exc:
                last_err = str(exc)
                if attempt <= len(schedule):
                    wait = float(schedule[attempt - 1])
                    if total_backoff + wait > self.cfg.retry_max_total_sec:
                        break
                    self.sleep_fn(wait)
                    total_backoff += wait
                else:
                    break

        self.alerts.emit(
            ts_ms,
            "ERROR",
            "ORDER_RETRY_EXHAUSTED",
            f"{symbol} order failed after {max_attempts} attempts ({total_backoff:.1f}s): {last_err}",
            symbol=symbol,
            metadata={
                "attempts": max_attempts,
                "total_backoff_sec": total_backoff,
                "error": last_err,
            },
        )
        return RetryCatchupResult(
            filled=False,
            status="FAILED_RETRIES",
            attempts=max_attempts,
            total_backoff_sec=total_backoff,
            delay_min=total_backoff / 60.0,
            drift_r=0.0,
            error=last_err,
        )


# ============================================================================
# Loop 13B v2 Modular Toggleable Guardrail Plugins (default OFF)
# ============================================================================
_DEFAULT_H1_DIR = Path("/workspace/c22-weekly-loop-tune/mac_export/h1_all")


def _wilder_atr_ratio(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14
) -> np.ndarray:
    n = len(close)
    tr = np.empty(n, dtype=float)
    tr[0] = high[0] - low[0]
    prev_c = close[:-1]
    tr[1:] = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - prev_c), np.abs(low[1:] - prev_c)),
    )
    atr = np.full(n, np.nan, dtype=float)
    if n >= period:
        atr[period - 1] = np.mean(tr[:period])
        alpha = 1.0 / period
        for i in range(period, n):
            atr[i] = atr[i - 1] * (1.0 - alpha) + tr[i] * alpha
    return np.where((atr > 1e-12) & np.isfinite(atr), tr / atr, 1.0)


def build_causal_h1_spike_tables(
    h1_dir: Path = _DEFAULT_H1_DIR,
    truncate_ms: Optional[int] = None,
) -> Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Build strictly causal H1 completed-bar TR/ATR(14) & close tables.
    Bar with open timestamp t_open completes at close_ts = t_open + 1h.
    """
    sym_map = {"XAU": "XAUUSD", "EU": "EURUSD", "UJ": "USDJPY"}
    out: Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for slv, sym in sym_map.items():
        df = (
            pd.read_parquet(h1_dir / f"{sym}_2011_2026_H1.parquet")[
                ["open", "high", "low", "close"]
            ]
            .astype(float)
            .sort_index()
        )
        df = df[~df.index.duplicated(keep="first")]
        close_ts = df.index.as_unit("ms").view("int64").astype(np.int64) + HOUR_MS
        if truncate_ms is not None:
            mask = close_ts <= truncate_ms
            df = df.iloc[mask]
            close_ts = close_ts[mask]
        H = df["high"].to_numpy(dtype=float)
        L = df["low"].to_numpy(dtype=float)
        C = df["close"].to_numpy(dtype=float)
        ratio = _wilder_atr_ratio(H, L, C, period=14)
        out[slv] = (close_ts, C, ratio)
    return out


class R2DrawdownThrottlePlugin:
    """Loop 12D R2_DD6_REC3: Halve risk when settled DD > 6.0%, re-arm when DD recovers <= 3.0%."""

    def __init__(self, cfg: GuardrailPluginConfig):
        self.cfg = cfg

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enable_r2_dd_throttle)

    def update_state(self, currently_throttled: bool, dd_pct: float) -> Tuple[bool, Optional[str]]:
        """Update throttle state strictly causally after a trade settles.
        Returns (new_throttled, transition_event_or_None).
        """
        if not self.enabled:
            return False, None
        if (not currently_throttled) and dd_pct > self.cfg.r2_dd_trigger_pct:
            return True, "R2_THROTTLE_ENGAGED"
        if currently_throttled and dd_pct <= self.cfg.r2_dd_recover_pct + 1e-9:
            return False, "R2_THROTTLE_REARMED"
        return currently_throttled, None


class N4cNewsSpikeGuardPlugin:
    """Loop 12B N4c_Macro_Spk20_Sp06_Trim15:
    - Causal US Macro blackout (N1b: First-Fri 12-14 UTC, Tue/Wed/Thu 12-13 UTC, Wed 17-19 UTC)
    - Causal prior-bar H1 TR/ATR(14) spike gate (> 2.0 over last 2 closed bars -> block)
    - Causal spread-to-risk cap (spread_usd / r_usd_001 > 0.06 -> block)
    - Causal 0.5x risk trim when last closed H1 bar TR/ATR(14) > 1.5
    """

    def __init__(
        self,
        cfg: GuardrailPluginConfig,
        h1_tables: Optional[Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]] = None,
    ):
        self.cfg = cfg
        self._h1_tables = h1_tables

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enable_n4c_news_spike_guard)

    def _ensure_tables(self) -> Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]:
        if self._h1_tables is None:
            self._h1_tables = build_causal_h1_spike_tables()
        return self._h1_tables

    @staticmethod
    def is_macro_blackout(entry_ms: int, mode: str = "N1b") -> bool:
        dt = datetime.fromtimestamp(entry_ms / 1000.0, tz=timezone.utc)
        dow = dt.weekday()  # Mon=0 .. Fri=4
        day = dt.day
        hr = dt.hour
        if mode == "N1a":
            return (dow == 4) and (1 <= day <= 7) and (12 <= hr <= 14)
        if mode == "N1b":
            if (dow == 4) and (1 <= day <= 7) and (12 <= hr <= 14):
                return True
            if (dow in (1, 2, 3)) and (12 <= hr <= 13):
                return True
            if (dow == 2) and (17 <= hr <= 19):
                return True
            return False
        if mode == "N1c":
            if (dow in (2, 3, 4)) and (12 <= hr <= 14):
                return True
            if (dow == 2) and (18 <= hr <= 19):
                return True
            return False
        return False

    def lookup_h1_state(self, sleeve: str, entry_ms: int) -> Tuple[float, float, float, float]:
        """Returns (prev_close, tr_atr_last1, tr_atr_max2, tr_atr_max3) strictly from bars closed <= entry_ms."""
        tbl = self._ensure_tables()
        close_ts, C, ratio = tbl[sleeve]
        pos = int(np.searchsorted(close_ts, entry_ms, side="right")) - 1
        if pos < 0:
            return (1.0, 1.0, 1.0, 1.0)
        c0 = float(C[pos])
        r1 = float(ratio[pos])
        r2 = float(np.max(ratio[max(0, pos - 1) : pos + 1]))
        r3 = float(np.max(ratio[max(0, pos - 2) : pos + 1]))
        return (c0, r1, r2, r3)

    def evaluate_entry(
        self,
        entry_ms: int,
        sleeve: str,
        r_usd_001: float,
        spread_price: float,
        vkind: str,
        vval: float,
    ) -> Tuple[GuardCheckResult, float]:
        """Evaluate N4c entry gates and return (GuardCheckResult, risk_multiplier)."""
        if not self.enabled:
            return GuardCheckResult(True, "OK"), 1.0

        # 1. Causal US Macro blackout
        if self.cfg.n4c_macro_mode and self.is_macro_blackout(entry_ms, self.cfg.n4c_macro_mode):
            return GuardCheckResult(
                False, "N4C_MACRO_BLACKOUT", {"mode": self.cfg.n4c_macro_mode}
            ), 1.0

        prev_c, r1, r2, r3 = self.lookup_h1_state(sleeve, entry_ms)

        # 2. Causal prior-bar TR/ATR(14) spike gate
        cd = int(self.cfg.n4c_cooldown_bars)
        spike_val = r1 if cd == 1 else (r2 if cd == 2 else r3)
        if spike_val > self.cfg.n4c_spike_k:
            return GuardCheckResult(
                False,
                "N4C_SPIKE_BLOCK",
                {"tr_atr": round(spike_val, 4), "threshold": self.cfg.n4c_spike_k, "cooldown": cd},
            ), 1.0

        # 3. Causal spread-to-risk cap
        if r_usd_001 <= 1e-9:
            return GuardCheckResult(False, "N4C_SPREAD_CAP", {"ratio": 999.0}), 1.0
        sp_usd = (
            (spread_price * vval) if vkind == "const" else (spread_price * vval / max(prev_c, 1e-6))
        )
        sp_ratio = sp_usd / r_usd_001
        if sp_ratio > self.cfg.n4c_spread_cap:
            return GuardCheckResult(
                False,
                "N4C_SPREAD_CAP",
                {"sp_ratio": round(sp_ratio, 4), "cap": self.cfg.n4c_spread_cap},
            ), 1.0

        # 4. Causal 0.5x risk trim on elevated prior-bar volatility
        risk_mult = self.cfg.n4c_trim_mult if r1 > self.cfg.n4c_trim_k else 1.0
        return GuardCheckResult(
            True, "OK", {"tr_atr_1": round(r1, 4), "risk_mult": risk_mult}
        ), risk_mult


class G3WeekendDeriskPlugin:
    """Loop 12C G3_DERISK_50 + Holiday-Aware Pre-Close Calendar."""

    def __init__(self, cfg: GuardrailPluginConfig):
        self.cfg = cfg

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enable_g3_weekend_derisk)

    def check_preclose(self, ts_ms: int) -> Optional[PreCloseEvent]:
        if not self.enabled:
            return None
        return check_preclose_trigger_ms(
            ts_ms,
            default_friday_hour_utc=int(self.cfg.g3_preclose_hour_utc),
            holiday_aware=bool(self.cfg.g3_holiday_aware),
        )


class RR1Win365Plugin:
    """Loop 15A/16A RR1_WIN365: rolling-window HWM DD-brake.
    Re-evaluated on settlement (push + check) and on entry (check only).
    """

    def __init__(self, cfg: GuardrailPluginConfig):
        self.cfg = cfg
        self.win_ms = int(cfg.rr1_win_days) * DAY_MS

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enable_rr1_win365)

    def expire(self, dq: Deque[Tuple[int, float]], ts_ms: int) -> None:
        cutoff = int(ts_ms) - self.win_ms
        while dq and dq[0][0] < cutoff:
            dq.popleft()

    def get_win_peak(self, dq: Deque[Tuple[int, float]], cur_ts: int, cur_eq: float) -> float:
        self.expire(dq, cur_ts)
        return max(dq[0][1], float(cur_eq)) if dq else float(cur_eq)

    def push_win(self, dq: Deque[Tuple[int, float]], ts_ms: int, val: float) -> None:
        self.expire(dq, ts_ms)
        while dq and dq[-1][1] <= float(val):
            dq.pop()
        dq.append((int(ts_ms), float(val)))

    def window_dd_pct(self, dq: Deque[Tuple[int, float]], ts_ms: int, eq: float) -> float:
        wpk = self.get_win_peak(dq, ts_ms, eq)
        return (wpk - eq) / wpk * 100.0 if wpk > 0.0 else 100.0

    def update_state(self, currently_throttled: bool, wdd_pct: float) -> Tuple[bool, Optional[str]]:
        if not self.enabled:
            return False, None
        if (not currently_throttled) and wdd_pct > self.cfg.rr1_dd_trigger_pct:
            return True, "RR1_THROTTLE_ENGAGED"
        if currently_throttled and wdd_pct <= self.cfg.rr1_dd_recover_pct + 1e-9:
            return False, "RR1_THROTTLE_REARMED"
        return currently_throttled, None


class MTDSoftTrimPlugin:
    """Loop 17A Causal MTD_SOFT20: realized UTC MTD <= -trig% -> 0.50x; never hard-stops."""

    def __init__(self, cfg: GuardrailPluginConfig):
        self.cfg = cfg

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enable_mtd_soft_trim)

    @staticmethod
    def utc_ym(ts_ms: int) -> int:
        dt = datetime.fromtimestamp(int(ts_ms) / 1000.0, tz=timezone.utc)
        return dt.year * 12 + dt.month

    def on_settle_month(
        self, cur_ym: int, m_start_eq: float, ex_ms: int, eq_before_pnl: float
    ) -> Tuple[int, float]:
        if not self.enabled:
            return int(cur_ym), float(m_start_eq)
        ym_ex = self.utc_ym(ex_ms)
        if ym_ex != int(cur_ym):
            return ym_ex, float(eq_before_pnl)
        return int(cur_ym), float(m_start_eq)

    def entry_state(
        self,
        cur_ym: int,
        m_start_eq: float,
        entry_ms: int,
        eq: float,
    ) -> Tuple[int, float, float, bool]:
        """Return (cur_ym, m_start_eq, risk_mult, trimmed). Never blocks the entry."""
        if not self.enabled:
            return int(cur_ym), float(m_start_eq), 1.0, False
        ym_en = self.utc_ym(entry_ms)
        if ym_en != int(cur_ym):
            cur_ym = ym_en
            m_start_eq = float(eq)
        trimmed = False
        mult = 1.0
        if float(m_start_eq) > 0.0:
            mtd_ret_pct = (float(eq) - float(m_start_eq)) / float(m_start_eq) * 100.0
            if mtd_ret_pct <= -float(self.cfg.mtd_trigger_pct) + 1e-9:
                mult = float(self.cfg.mtd_risk_mult)
                trimmed = True
        return int(cur_ym), float(m_start_eq), mult, trimmed
