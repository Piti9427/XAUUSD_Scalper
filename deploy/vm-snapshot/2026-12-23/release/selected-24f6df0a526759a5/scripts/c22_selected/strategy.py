"""Frozen selected C22 adapter for research candidate 5751 (contract CANDIDATE_ID); no order mutation interface.

Signals/regime/exit policy live in scripts/c22_selected/s5751.py (parity-tested against the research trade list).
This adapter only binds sources, maintains the causal Bid M15 cache (+ closed broker D1 for the daily regime),
selects the first admissible candidate of the last closed bar (research order) and exposes geometry/management.
"""

from __future__ import annotations

from datetime import timedelta
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

from scripts.c22h4.runner import copy_m1_rates
from scripts.demo_runtime.market_data import completed_m15_from_m1
from scripts.pure_b1.decision import round_level
from scripts.strategy import pure_b1_bars
from scripts.c22_selected.history import load_seed, merge_history, save_manifest
from scripts.c22_selected import s5751

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = s5751.CONTRACT_5751
CANDIDATE_ID = "98d2a6ae846ae160"  # = s5751.CONTRACT_5751_ID (asserted below); research key 57511fc5eecd32d5
CONFIG_PATH = ROOT / "config/c22-selected-demo.json"
# Journal lineage label, kept from 26b8/ff17 on purpose: the live journal records strategy_snapshot and
# DemoRunner refuses a different one (journal_strategy_mismatch). Strategy identity is CANDIDATE_ID (98d2...,
# = s5751.CONTRACT_5751_ID), bound by the config contract, the source pins and the ExecutionReview.
SNAPSHOT = "RESEARCH-C22-SELECTED-20261025-26B8"
MAGIC = 22261025          # unchanged: F3 / cooldown / daily-loss history continues across the switch
ALLOWED_LOTS = (0.01, 0.02)
D1_FETCH = 600
SOURCE_PATHS = (
    "scripts/strategy.py",
    "scripts/pure_b1/broker_data.py",
    "scripts/pure_b1/decision.py",
    "scripts/smc/risk.py",
    "scripts/demo_runtime/market_data.py",
    "scripts/demo_runtime/diagnostics.py",
    "scripts/demo_runtime/admission.py",
    "scripts/demo_runtime/lifecycle.py",
    "scripts/demo_runtime/runner.py",
    "scripts/c22h4/runner.py",
    "scripts/c22_selected/__init__.py",
    "scripts/c22_selected/s5751.py",
    "scripts/c22_selected/strategy.py",
    "scripts/c22_selected/runner.py",
    "scripts/c22_selected/evidence.py",
    "scripts/c22_selected/cost_generations.py",
    "scripts/c22_selected/generations.py",
    "scripts/c22_selected/source_packets.py",
    "scripts/c22_selected/renewal_runtime.py",
    "scripts/c22_selected/history.py",
    "scripts/c22_selected/__main__.py",
    "scripts/c22_selected/execution.py",
    "scripts/c22_selected/trial_costs.py",
    "scripts/ops/mt5_wine_c22_selected.py",
)
if s5751.CONTRACT_5751_ID != CANDIDATE_ID:
    raise ImportError("selected_rules_drift")


def verify_sources(config: dict, *, root: Path = ROOT) -> None:
    """Bind exact selected recipe and adapter sources without rewriting archives."""
    if not isinstance(config, dict):
        raise ValueError("source_drift")
    if (
        config.get("snapshot") != SNAPSHOT
        or config.get("contract_id") != CANDIDATE_ID
        or config.get("contract") != CONTRACT
        or config.get("symbol") != "XAUUSDm"
        or config.get("volume") != 0.01
        or config.get("allowed_lots") != list(ALLOWED_LOTS)
        or config.get("real_money") != "PROHIBITED"
    ):
        raise ValueError("source_drift")
    hashes = config.get("source_hashes")
    if not isinstance(hashes, dict) or set(hashes) != set(SOURCE_PATHS):
        raise ValueError("source_drift")
    try:
        if any(hashlib.sha256((root / path).read_bytes()).hexdigest() != hashes[path] for path in SOURCE_PATHS):
            raise ValueError("source_drift")
    except OSError:
        raise ValueError("source_drift") from None


def closed_daily(rates, *, before):
    """Closed broker D1 bars (UTC day open) strictly before ``before`` (UTC day of the decision)."""
    raw = pd.DataFrame(rates)
    if raw.empty or not {"time", "open", "high", "low", "close"}.issubset(raw.columns):
        raise ValueError("selected_5751_daily_unavailable")
    idx = pd.to_datetime(raw.time, unit="s", utc=True)
    d1 = raw[["open", "high", "low", "close"]].astype(float)
    d1.index = idx
    d1 = d1[d1.index < before]
    if (d1.index.has_duplicates or not d1.index.is_monotonic_increasing
            or not d1.index.equals(d1.index.floor("1D"))
            or not np.isfinite(d1.to_numpy()).all() or (d1 <= 0).any().any()):
        raise ValueError("selected_5751_daily_invalid")
    return d1


class SelectedBarCache:
    """Causal Bid M15 prefix + closed D1; frozen old Demo cache remains untouched."""

    def __init__(self):
        self.bars = None
        self.frame = None
        self.row = None
        self.daily = None
        self.daily_day = None
        self.candidates = None
        self.regime = None
        self.h4_status = {}

    def append(self, bars, daily, selection):
        pure_b1_bars(bars)
        bars = bars[["open", "high", "low", "close"]].copy()
        if self.bars is not None:
            overlap = self.bars.index.intersection(bars.index)
            if (
                overlap.empty
                or not (self.bars.loc[overlap].to_numpy() == bars.loc[overlap].to_numpy()).all()
                or not bars.loc[bars.index <= self.bars.index[-1]].index.isin(self.bars.index).all()
                or not self.bars.loc[self.bars.index >= bars.index[0]].index.isin(bars.index).all()
            ):
                raise ValueError("bar_cache_divergence")
            tail = bars.loc[bars.index > self.bars.index[-1]]
            bars = pd.concat([self.bars, tail]) if not tail.empty else self.bars
        self.bars = bars
        counts = bars.close.resample("4h").count()
        complete_h4 = int((counts == 16).sum())
        self.h4_status = dict(complete_h4_bars=complete_h4, required_h4_bars=201,
                              daily_bars=len(daily), required_daily_bars=s5751.REQUIRED_DAILY_BARS)
        if complete_h4 < 201:
            raise ValueError("macro_warmup_insufficient")
        last_day = (bars.index[-1] + pd.Timedelta(minutes=15)).floor("1D")
        daily = daily[daily.index < last_day]
        cands, regime, feats = s5751.latest_candidates(bars, daily=daily)
        if not np.isfinite(feats.macro[-1]):
            raise ValueError("macro_latest_h4_incomplete")
        self.candidates = cands
        self.regime = int(regime[-1]) if hasattr(regime, "__len__") else int(regime)
        chosen, reasons = None, []
        for cand in cands.to_dict("records"):
            reason = s5751.admissible(cand, decision_ms=cand["decision_ms"], last_loss_ms=selection["last_loss_ms"],
                                      balance=selection["balance"], risk_cap=CONTRACT["risk_cap"],
                                      slip_model=CONTRACT["slip_model"])
            if reason is None:
                chosen = cand
                break
            reasons.append(cand["leg"] + ":" + reason)
        i = len(bars) - 1
        row = dict(direction=0, regime=self.regime, candidates=int(len(cands)),
                   wait_reason=("|".join(reasons) or "no_signal") if chosen is None else None,
                   leg=None, mult=None, volume=None, sl_atr=None, tp_rr=None, be_r=None, prr=None, trail=None,
                   tk=None, tst_ms=None, tsr=None, lsl_ms=None, macro_distance_atr=None,
                   atr_pct=float(feats.atr_pct[i]) if np.isfinite(feats.atr_pct[i]) else None)
        if chosen is not None:
            volume = round(0.01 * chosen["mult"], 2)
            if volume not in ALLOWED_LOTS:
                raise ValueError("selected_5751_volume_drift")
            row.update(direction=int(chosen["direction"]), leg=chosen["leg"], mult=float(chosen["mult"]),
                       volume=volume, sl_atr=chosen["sl_atr"], tp_rr=chosen["tp_rr"], be_r=chosen["be_r"],
                       prr=chosen["prr"], trail=int(chosen["trail"]), tk=chosen["tk"], tst_ms=int(chosen["tst_ms"]),
                       tsr=chosen["tsr"], lsl_ms=int(chosen["lsl_ms"]),
                       macro_distance_atr=chosen["macro_distance_atr"])
        frame = bars.copy()
        frame["atr"] = feats.atr
        frame["macro_ema"] = feats.macro
        frame["direction"] = 0
        last = pd.DataFrame([{k: v for k, v in row.items() if k != "direction"}], index=frame.index[-1:])
        frame = frame.join(last.astype(object))
        frame.iloc[-1, frame.columns.get_loc("direction")] = row["direction"]
        self.frame = frame
        self.row = frame.iloc[-1]
        return self.row


class SelectedStrategy:
    snapshot = SNAPSHOT
    magic = MAGIC
    prefix = "C22_"
    allowed_sides = (-1, 1)
    daily_loss_limit = 0.1
    risk_cap = 0.1
    max_daily_losses = CONTRACT["max_daily_losses"]
    cooldown_bars = 2
    no_signal_reason = "no_signal"
    allowed_lots = ALLOWED_LOTS

    def __init__(self, config, *, cache_path=None, fingerprint=None):
        self.config = config
        self.cache = SelectedBarCache()
        self.source_error = None
        self.cache_path = cache_path
        self.cache_fingerprint = fingerprint
        self.history_seed_status = "disabled" if cache_path is None else "not_loaded"
        self.selection_inputs = None
        self._last_bootstrap = None
        self._checkpoint = None
        self._checkpoint_seed_status = None
        try:
            verify_sources(config)
        except ValueError as exc:
            self.source_error = str(exc)

    def _daily(self, mt5, symbol, now):
        today = pd.Timestamp(now).tz_convert("UTC").floor("1D")
        if self.cache.daily is None or self.cache.daily_day != today:
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, D1_FETCH)
            if rates is None or len(rates) == 0:
                raise ValueError("selected_5751_daily_unavailable")
            self.cache.daily = closed_daily(rates, before=today)
            self.cache.daily_day = today
        if len(self.cache.daily) < s5751.REQUIRED_DAILY_BARS:
            raise ValueError("selected_5751_daily_history_insufficient")
        return self.cache.daily

    def frame(self, bars, mt5, symbol, now):
        if self.source_error:
            raise ValueError(self.source_error)
        verify_sources(self.config)
        selection = self.selection_inputs
        self.selection_inputs = None
        if not isinstance(selection, dict) or set(selection) != {"last_loss_ms", "balance"}:
            raise ValueError("selected_5751_selection_inputs_missing")
        complete = lambda b: int((b.close.resample("4h").count() == 16).sum()) if b is not None else 0
        retry = self.cache.bars is not None and complete(self.cache.bars) < 201 and (
            self._last_bootstrap is None or time.monotonic() - self._last_bootstrap >= 60)
        if self.cache.bars is None or retry:
            started = time.monotonic()
            seed = None
            if self.cache.bars is None and self.cache_path is not None:
                seed, self.history_seed_status = load_seed(
                    self.cache_path, recent=bars, fingerprint=self.cache_fingerprint,
                    config=self.config, now=now)
            if seed is None or complete(seed) < 201:
                self._last_bootstrap = started
                prior = self.cache.bars if retry else seed
                fresh = completed_m15_from_m1(copy_m1_rates(mt5, symbol), now=now)
                if time.monotonic() - started >= 60:
                    raise ValueError("history_bootstrap_timeout")
                try:
                    seed = merge_history(prior, fresh) if prior is not None else fresh
                except ValueError as exc:
                    if str(exc) == "bar_cache_divergence":
                        self.cache = SelectedBarCache()
                        self.history_seed_status = "broker_overlap_divergence"
                    raise
                if retry:
                    daily, day = self.cache.daily, self.cache.daily_day
                    self.cache = SelectedBarCache()
                    self.cache.daily, self.cache.daily_day = daily, day
            bars = seed
        daily = self._daily(mt5, symbol, now)
        try:
            self.cache.append(bars, daily, selection)
        except ValueError as exc:
            if str(exc) == "bar_cache_divergence":
                self.cache = SelectedBarCache()
            raise
        row = self.cache.row
        if row is None or self.cache.frame is None:
            raise ValueError("macro_warmup_insufficient")
        self.no_signal_reason = row.wait_reason or "no_signal"
        return self.cache.frame

    def checkpoint(self, *, now):
        """Return an optional write failure for the runner's durable diagnostics."""
        if self.cache_path is None or self.cache.bars is None:
            return
        def signature(item):
            value = item.stat()
            return value.st_size, value.st_mtime_ns, value.st_ctime_ns
        try:
            path = Path(self.cache_path)
            meta = path.with_suffix(path.suffix + ".meta.json")
            mark = (id(self.cache.bars), signature(path), signature(meta) if meta.exists() else None)
            if mark == self._checkpoint:
                return
            save_manifest(path, bars=self.cache.bars, fingerprint=self.cache_fingerprint,
                          config=self.config, now=now)
            self._checkpoint = (id(self.cache.bars), signature(path), signature(meta))
            if self.history_seed_status == "checkpoint_failed":
                self.history_seed_status = self._checkpoint_seed_status
                self._checkpoint_seed_status = None
        except Exception as error:
            if self.history_seed_status != "checkpoint_failed":
                self._checkpoint_seed_status = self.history_seed_status
            self.history_seed_status = "checkpoint_failed"
            return error

    # ---------------------------------------------------------------- entry geometry / size
    def entry_volume(self, row):
        volume = row.volume
        if volume not in ALLOWED_LOTS:
            raise ValueError("selected_5751_volume_drift")
        return float(volume)

    def levels(self, row, tick, info, costs, account):
        """SL = sl_atr x signal-bar ATR from the executable quote; TP = tp_rr x that distance (research geometry)."""
        direction = int(row.direction)
        if direction not in (-1, 1) or row.leg not in ("A", "B"):
            raise ValueError("no_signal")
        atr = float(row.atr)
        if not np.isfinite(atr) or atr <= 0:
            raise ValueError("atr_invalid")
        tick_size = float(info.trade_tick_size)
        entry = float(tick.ask if direction == 1 else tick.bid)
        stop = round_level(entry - direction * atr * float(row.sl_atr), tick_size, direction)
        target = round_level(entry + direction * abs(entry - stop) * float(row.tp_rr), tick_size, direction)
        executable = float(tick.bid if direction == 1 else tick.ask)
        if not np.isfinite(stop) or direction * (executable - stop) <= 0:
            raise ValueError("invalid_stop")
        return entry, stop, target

    def exit_plan(self, row):
        """Persisted with the active position; drives s5751.ExitState."""
        return dict(leg=row.leg, direction=int(row.direction), be_r=float(row.be_r), prr=float(row.prr),
                    trail=int(row.trail), tk=float(row.tk), tst_ms=int(row.tst_ms), tsr=float(row.tsr),
                    sl_atr=float(row.sl_atr), tp_rr=float(row.tp_rr), atr=float(row.atr), mult=float(row.mult),
                    regime=int(row.regime), candidate_id=CANDIDATE_ID)

    def protects(self, direction):
        return direction in self.allowed_sides

    manages_position = True

    def diagnostics(self):
        row = self.cache.row
        bars = self.cache.bars
        if bars is None:
            return {}
        return {
            "candidate_id": CANDIDATE_ID,
            "research_key": s5751.RESEARCH_KEY,
            "regime": self.cache.regime,
            "candidates": int(row.candidates) if row is not None else None,
            "selected_leg": row.leg if row is not None else None,
            "selected_volume": row.volume if row is not None else None,
            "wait_reason": row.wait_reason if row is not None else None,
            "macro_ema": float(row.macro_ema) if row is not None and pd.notna(row.macro_ema) else None,
            "cache_bars": len(bars),
            "daily_bars": None if self.cache.daily is None else len(self.cache.daily),
            "history_seed_status": self.history_seed_status,
            **self.cache.h4_status,
        }

    def entry_thesis(self):
        row = self.cache.row
        if row is None or int(row.direction) == 0:
            return None
        buy = int(row.direction) == 1
        why = {("A", True): "5751 A: Bollinger(20,2) upper breakout, high-vol trend regime, >=20 ATR above H4 EMA200; SL3.5ATR TP4R",
               ("A", False): "5751 A: MACD bear cross below zero, high-vol trend regime, >=20 ATR below H4 EMA200; SL3.5ATR TP3R",
               ("B", True): "5751 B: Keltner(EMA20+1ATR) breakout, H1/H4 trend up; SL3ATR TP4R BE0.75R trail1.5ATR after 2R, 24h time stop",
               ("B", False): "5751 B: break of 00-08 UTC range low (08-16 UTC), H1/H4 trend down; SL3ATR TP3R BE0.75R, 24h time stop"}
        return {"side": "BUY" if buy else "SELL", "close": float(row.close), "leg": row.leg, "volume": row.volume,
                "regime": int(row.regime), "macro_ema": float(row.macro_ema), "atr": float(row.atr),
                "why": why[(row.leg, buy)]}
