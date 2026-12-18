"""Round-15 weekly-harvest suite. Synthetic M1 fixtures only; no market data download."""

from __future__ import annotations

import io
import json
import pickle
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from scripts.research.loop_tune import run_weekly_challengers as wc_runner
from scripts.research.loop_tune import run_weekly_harvest as runner
from scripts.research.loop_tune.weekly_challengers import (
    BASE,
    H4_NS,
    NS_PER_DAY,
    NS_PER_HOUR,
    ROOT_CAUSE_HEADER,
    STRESS,
    adx,
)
from scripts.research.loop_tune.weekly_harvest import (
    COMP_STEP500_CAP8_DD12,
    F01_PLAN,
    F01_RULE,
    F15_PLAN,
    F15_RULE,
    FIXED_MIN_LOT,
    G0,
    G2,
    G3_SCALED,
    HARVEST_COSTS,
    HARVEST_ROOT_CAUSES,
    INFO_CAUSES,
    ISPOS7,
    LDN_RULE,
    LIVE4,
    V1_GATE,
    V4_XS,
    VERDICTS,
    VERIFIED_HARVEST,
    ControlEvidence,
    HarvestGuard,
    HarvestMarket,
    HarvestMetrics,
    HarvestRootCause,
    HarvestSleeve,
    HarvestVariant,
    LotPolicy,
    SessionDriftRule,
    TsmomRule,
    VolRegimeGate,
    XsConfirm,
    _d1_ema,
    _signal_frame,
    append_harvest_root_cause,
    apply_xs,
    atr_percentile,
    build_harvest_variants,
    build_xs_panel,
    canonical_symbol,
    catalog_fingerprint,
    cost_row_from_spec,
    harvest_metrics,
    harvest_verdict,
    last_closed,
    load_harvest_costs,
    parity_table,
    parity_warnings,
    peak_drawdown_pct,
    prepare_harvest_market,
    run_harvest,
    session_signals,
    sleeve_signals,
    tsmom_signals,
    xs_score,
    yearly_table,
    years_positive,
)


def ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def ns(text: str) -> int:
    return int(ts(text).as_unit("ns").value)


def utc_index(values) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(np.asarray(values, dtype=np.int64), utc=True))


def synthetic_m1(start, days, price, vol, seed, weekdays_only=True) -> pd.DataFrame:
    """Deterministic regime-switching random walk: up, flat, down, flat every 12 days."""
    rng = np.random.default_rng(seed)
    index = pd.date_range(start, periods=days * 1440, freq="min", tz="UTC")
    if weekdays_only:
        index = index[index.day_of_week < 5]
    n = len(index)
    day = ((index - index[0]) // pd.Timedelta(days=1)).to_numpy()
    regime = (day // 12) % 4
    drift = np.select([regime == 0, regime == 2], [vol * 0.12, -vol * 0.12], 0.0)
    close = price * np.exp(np.cumsum(drift + rng.standard_normal(n) * vol))
    open_ = np.concatenate([[price], close[:-1]])
    wick = np.abs(rng.standard_normal(n)) * vol * close * 0.5
    high = np.maximum(open_, close) + wick
    low = np.minimum(open_, close) - wick
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close}, index=index)


def trend_m1(start, days, price, slope) -> pd.DataFrame:
    """Weekday-only exponential trend with tiny wicks: every H1 bar moves with the trend."""
    index = pd.date_range(start, periods=days * 1440, freq="min", tz="UTC")
    index = index[index.day_of_week < 5]
    close = price * np.exp(slope * np.arange(len(index)))
    open_ = np.concatenate([[close[0]], close[:-1]])
    wick = close * 1e-5
    return pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) + wick,
            "low": np.minimum(open_, close) - wick,
            "close": close,
        },
        index=index,
    )


def flat_market(symbol="XAUUSD", start="2024-01-01", days=28, price=2000.0) -> HarvestMarket:
    return prepare_harvest_market(symbol, synthetic_m1(start, days, price, 0.0, 0, False))


def inject(hm: HarvestMarket, rule, rows, atr=1.0) -> None:
    """Hand-placed signals: rows of (time, direction, flat time or None)."""
    hm._signals[(rule, None)] = _signal_frame(
        [ns(t) for t, _, _ in rows],
        [d for _, d, _ in rows],
        [atr] * len(rows),
        list(range(len(rows))),
        [ns(f) if f else -1 for _, _, f in rows],
    )


def anchor_trades(rows) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "entry_ns": [ns(a) for a, _, _ in rows],
            "exit_ns": [ns(b) for _, b, _ in rows],
            "net_usd": [float(v) for _, _, v in rows],
            "direction": [1] * len(rows),
            "lots": [np.nan] * len(rows),
        }
    )


ANCHOR = HarvestSleeve("XAUUSD_5751", "XAUUSD", "ANCHOR", None, None, priority=0)
XAU_F15 = HarvestSleeve("XAUUSD_F15", "XAUUSD", "F15", F15_RULE, F15_PLAN)
XAU_F01 = HarvestSleeve("XAUUSD_F01", "XAUUSD", "F01", F01_RULE, F01_PLAN, priority=1)


def variant(sleeves, guard=G0, name="T") -> HarvestVariant:
    return HarvestVariant(name, "T", "primary", "Live4", tuple(sleeves), guard)


def replay(v, markets, *, external=None, scen=BASE, start="2024-01-01", end="2024-01-27", **kw):
    return run_harvest(v, markets, HARVEST_COSTS, scen, ts(start), ts(end), external=external, **kw)


# --------------------------------------------------------------------------------------
# Costs
# --------------------------------------------------------------------------------------


class CostTests(unittest.TestCase):
    def test_live_rows_match_verified_exness_specs(self):
        xau, jpy, eur, spx = (HARVEST_COSTS[s] for s in LIVE4)
        self.assertEqual((xau.spread, xau.swap_long, xau.swap_short), (0.24, -0.4725, 0.0))
        self.assertEqual((xau.lot_min, xau.contract), (0.01, 100.0))
        self.assertEqual((jpy.spread, jpy.swap_long, jpy.swap_short), (0.010, 0.0, -0.0987))
        self.assertEqual((eur.spread, eur.swap_long, eur.swap_short), (0.00006, -0.058, 0.0))
        self.assertEqual((spx.spread, spx.swap_long, spx.swap_short), (0.40, -0.2006, 0.0))
        self.assertEqual((spx.lot_min, spx.triple_weekday), (0.14, 4))
        # US500m: 0.14 USD per index point at the 0.14 minimum lot.
        self.assertAlmostEqual(spx.usd_per_price(5000.0) * spx.lot_min, 0.14)
        self.assertTrue(all(HARVEST_COSTS[s].verified for s in LIVE4))
        self.assertFalse(any(HARVEST_COSTS[s].verified for s in ISPOS7 if s not in LIVE4))

    def test_json_spec_accepts_box_and_mt5_field_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "exness_live_specs.json"
            path.write_text(
                json.dumps(
                    {
                        "symbols": {
                            "XAUUSDm": {"sp": 0.20, "swl": -0.5, "sws": 0.0, "vol_min": 0.01},
                            "US500m": {
                                "spread": 0.40, "swap_long": -0.2006, "swap_short": 0.0,
                                "vol_min": 0.14, "usd_per_pt": 0.14, "swap_rollover3days": 5,
                            },
                            "XTIUSD": {"sp": 0.03, "swl": -0.1, "sws": -0.05,
                                       "contract_size": 100, "foo": 1},
                            "meta": {"generated": "2026-12-01"},
                        }
                    }
                )
            )  # fmt: skip
            costs, report = load_harvest_costs(path)
        self.assertEqual((costs["XAUUSD"].spread, costs["XAUUSD"].swap_long), (0.20, -0.5))
        self.assertEqual(costs["XAUUSD"].slippage, HARVEST_COSTS["XAUUSD"].slippage)
        spx = costs["SPXUSD"]
        self.assertEqual((spx.lot_min, spx.contract, spx.triple_weekday), (0.14, 1.0, 4))
        self.assertTrue(costs["WTIUSD"].verified)
        self.assertEqual(costs["WTIUSD"].spread, 0.03)
        self.assertEqual(report["WTIUSD"]["ignored"], ["foo"])
        self.assertEqual(report["_skipped"]["keys"], ["meta"])
        self.assertEqual(costs["EURUSD"], HARVEST_COSTS["EURUSD"])

    def test_canonical_symbol_strips_broker_suffixes(self):
        self.assertEqual(canonical_symbol("US500m"), "SPXUSD")
        self.assertEqual(canonical_symbol("XAUUSDm"), "XAUUSD")
        self.assertEqual(canonical_symbol("EURUSDc"), "EURUSD")
        self.assertEqual(canonical_symbol("XTIUSD"), "WTIUSD")
        self.assertEqual(canonical_symbol("gold"), "XAUUSD")
        self.assertEqual(canonical_symbol("USTEC"), "NSXUSD")

    def test_invalid_specs_fail_loudly(self):
        with self.assertRaises(ValueError):
            cost_row_from_spec("ZZZUSD", {"spread": 1.0}, None)
        with self.assertRaises(ValueError):
            cost_row_from_spec("XAUUSD", {"swap_rollover3days": 0}, HARVEST_COSTS["XAUUSD"])
        row, _ = cost_row_from_spec("XAUUSD", {"triple_day": "Fri"}, HARVEST_COSTS["XAUUSD"])
        self.assertEqual(row.triple_weekday, 4)


# --------------------------------------------------------------------------------------
# Signals
# --------------------------------------------------------------------------------------


class SessionSignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = prepare_harvest_market("XAUUSD", trend_m1("2024-01-01", 120, 2000.0, 2e-6))
        cls.down = prepare_harvest_market("XAUUSD", trend_m1("2024-01-01", 120, 2000.0, -2e-6))

    def test_f15_fires_on_the_1200_bar_monday_to_thursday_and_flattens_at_2000(self):
        table = session_signals(self.up, F15_RULE)
        stamps = utc_index(table.time_ns)
        self.assertGreater(len(table), 20)
        self.assertTrue((stamps.hour == 12).all() and (stamps.minute == 0).all())
        self.assertTrue(set(stamps.day_of_week) <= {0, 1, 2, 3})
        self.assertTrue((table.direction == 1).all())
        np.testing.assert_array_equal(table.flat_ns - table.time_ns, 8 * NS_PER_HOUR)
        # Once the D1 EMA50 is warm, every Monday..Thursday trades.
        days = stamps.normalize()
        expected = pd.date_range(days[0], days[-1], freq="D", tz="UTC")
        expected = expected[expected.day_of_week < 4]
        self.assertEqual(list(days), list(expected))
        prior = (self.up.d1.close_ns <= table.time_ns.iloc[0]).sum()
        self.assertGreaterEqual(prior, F15_RULE.ema_slow)

    def test_f15_shorts_a_downtrend_and_signal_hour_is_a_parity_knob(self):
        self.assertTrue((session_signals(self.down, F15_RULE).direction == -1).all())
        early = session_signals(self.up, replace(F15_RULE, signal_close_hour=11))
        self.assertTrue((utc_index(early.time_ns).hour == 11).all())

    def test_signals_are_causal_under_truncation(self):
        m1 = synthetic_m1("2024-01-01", 130, 1800.0, 0.0004, 1)
        full = prepare_harvest_market("XAUUSD", m1)
        cut = ts("2024-05-07 12:00")
        part = prepare_harvest_market("XAUUSD", m1[m1.index < cut])
        for rule in (F15_RULE, LDN_RULE, F01_RULE):
            a = sleeve_signals(full, rule)
            b = sleeve_signals(part, rule)
            a = a[a.time_ns <= cut.value].reset_index(drop=True)
            b = b[b.time_ns <= cut.value].reset_index(drop=True)
            self.assertGreater(len(a), 0, rule)
            pd.testing.assert_frame_equal(a, b)

    def test_session_rule_must_flatten_before_rollover(self):
        with self.assertRaises(ValueError):
            SessionDriftRule(signal_close_hour=12, flat_hour=22.0)
        with self.assertRaises(ValueError):
            SessionDriftRule(signal_close_hour=12, flat_hour=12.0)
        with self.assertRaises(ValueError):
            SessionDriftRule(weekdays=(5,))
        self.assertEqual((LDN_RULE.signal_close_hour, LDN_RULE.flat_hour), (7, 11.5))


def staircase_market(direction=1, d1_up=True, periods=24) -> HarvestMarket:
    """H4 staircase: ten quiet bars below the last high, then two breakout bars, repeated."""
    closes = []
    for p in range(periods):
        base = 100.0 + 3.0 * p
        closes += [base - 0.5 + (0.05 if j % 2 else -0.05) for j in range(10)]
        closes += [base + 2.0, base + 3.0]
    c = np.asarray(closes)
    if direction < 0:
        c = 400.0 - c
    t0 = ns("2024-03-01 04:00")
    h4 = pd.DataFrame(
        {
            "open": np.concatenate([[c[0]], c[:-1]]),
            "high": c + 0.02,
            "low": c - 0.02,
            "close": c,
            "atr": np.ones(len(c)),
            "close_ns": t0 + np.arange(len(c), dtype=np.int64) * H4_NS,
        }
    )
    d1_close = np.linspace(50.0, 100.0, 100) if d1_up else np.linspace(100.0, 50.0, 100)
    d1 = pd.DataFrame({"close": d1_close, "close_ns": t0 - np.arange(99, -1, -1) * NS_PER_DAY})
    empty = np.zeros(0)
    return HarvestMarket(
        symbol="TEST", times=np.zeros(0, np.int64), open=empty, high=empty, low=empty,
        close=empty, features=h4, d1=d1,
    )  # fmt: skip


class TsmomSignalTests(unittest.TestCase):
    def expected_bars(self, hm):
        valid = np.isfinite(adx(hm.h4, 14).to_numpy())
        return [k for k in range(len(hm.h4)) if k % 12 == 10 and valid[k]]

    def test_donchian_cross_fires_once_per_breakout(self):
        hm = staircase_market()
        table = tsmom_signals(hm, replace(F01_RULE, adx_min=0.0))
        self.assertEqual(list(table.bar_i), self.expected_bars(hm))
        self.assertTrue((table.direction == 1).all())
        self.assertGreater(len(table), 10)

    def test_short_breakdown_needs_negative_d1_returns(self):
        hm = staircase_market(direction=-1, d1_up=False)
        table = tsmom_signals(hm, replace(F01_RULE, adx_min=0.0))
        self.assertEqual(list(table.bar_i), self.expected_bars(hm))
        self.assertTrue((table.direction == -1).all())

    def test_d1_disagreement_and_adx_floor_block_entries(self):
        self.assertTrue(tsmom_signals(staircase_market(d1_up=False), F01_RULE).empty)
        self.assertTrue(tsmom_signals(staircase_market(), replace(F01_RULE, adx_min=101)).empty)

    def test_rule_validation(self):
        with self.assertRaises(ValueError):
            TsmomRule(donchian=1)
        with self.assertRaises(ValueError):
            TsmomRule(ret_short_days=60, ret_long_days=20)


# --------------------------------------------------------------------------------------
# Portfolio engine: zero swap, guards, compounding, stress
# --------------------------------------------------------------------------------------


class ZeroSwapTests(unittest.TestCase):
    def test_session_trade_flattens_at_2000_and_pays_no_swap(self):
        hm = flat_market()
        inject(hm, F15_RULE, [("2024-01-09 12:00", 1, "2024-01-09 20:00")])
        result = replay(variant([XAU_F15]), {"XAUUSD": hm})
        (trade,) = result.trades
        self.assertEqual(trade["exit_time"], ts("2024-01-09 20:00"))
        self.assertEqual(trade["reason"], "TIME")
        self.assertEqual(trade["swap_usd"], 0.0)
        self.assertFalse(trade["zero_swap_breach"])
        self.assertEqual(result.flags, {"zero_swap_breach": 0, "risk_over_cap": 0,
                                        "session_trades": 1})  # fmt: skip

    def test_session_flat_caps_a_longer_plan(self):
        hm = flat_market()
        rule = replace(F15_RULE, ema_fast=21)
        sleeve = HarvestSleeve("XAUUSD_S", "XAUUSD", "F15", rule, replace(F15_PLAN, max_hold_h=72))
        inject(hm, rule, [("2024-01-09 12:00", 1, "2024-01-09 20:00")])
        (trade,) = replay(variant([sleeve]), {"XAUUSD": hm}).trades
        self.assertEqual(trade["exit_time"], ts("2024-01-09 20:00"))
        self.assertEqual(trade["swap_usd"], 0.0)

    def test_overnight_long_pays_swap_without_a_session_flat(self):
        hm = flat_market()
        rule = replace(F01_RULE, donchian=11)
        sleeve = HarvestSleeve("XAUUSD_O", "XAUUSD", "F01", rule, replace(F01_PLAN, max_hold_h=24))
        inject(hm, rule, [("2024-01-09 12:00", 1, None)])
        result = replay(variant([sleeve]), {"XAUUSD": hm})
        (trade,) = result.trades
        self.assertLess(trade["swap_usd"], 0.0)
        self.assertEqual(result.flags["session_trades"], 0)

    def test_signal_after_the_flat_is_skipped(self):
        hm = flat_market()
        inject(hm, F15_RULE, [("2024-01-09 20:30", 1, "2024-01-09 20:00")])
        result = replay(variant([XAU_F15]), {"XAUUSD": hm})
        self.assertEqual(result.trades, [])
        self.assertEqual(result.skips, {"session_closed": 1})

    def test_dual_session_variant_never_crosses_rollover(self):
        markets = {
            s: prepare_harvest_market(s, synthetic_m1("2024-01-01", 130, p, v, seed))
            for s, (p, v, seed) in {
                "XAUUSD": (1800.0, 0.0004, 1), "USDJPY": (110.0, 0.0002, 2),
                "EURUSD": (1.10, 0.0002, 3), "SPXUSD": (4000.0, 0.0003, 5),
            }.items()
        }  # fmt: skip
        v2 = next(
            v for v in build_harvest_variants(use_5751=False)
            if v.name == "V2_DUAL_SESSION_ZERO_SWAP_Live4"
        )  # fmt: skip
        self.assertTrue(all(s.family in ("F15", "F15_LDN") for s in v2.sleeves))
        result = replay(v2, markets, start="2024-03-20", end="2024-05-10")
        self.assertGreater(len(result.trades), 10)
        self.assertEqual(result.flags["zero_swap_breach"], 0)
        for t in result.trades:
            self.assertEqual(t["swap_usd"], 0.0)
            self.assertEqual(t["entry_time"].date(), t["exit_time"].date())
            limit = "11:30" if t["family"] == "F15_LDN" else "20:00"
            self.assertLessEqual(t["exit_time"].strftime("%H:%M"), limit)
        self.assertEqual(harvest_metrics(result).zero_swap_breaches, 0)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.hm = flat_market()
        inject(self.hm, F15_RULE, [("2024-01-09 12:00", 1, "2024-01-09 20:00"),
                                   ("2024-01-16 12:00", 1, "2024-01-16 20:00")])  # fmt: skip

    def run_guard(self, guard, anchors, start_equity=400.0):
        v = variant([ANCHOR, XAU_F15], guard)
        return replay(
            v, {"XAUUSD": self.hm}, external=anchor_trades(anchors), start_equity=start_equity
        )

    def research(self, result):
        return [t for t in result.trades if t["reason"] != "EXTERNAL"]

    def test_15_usd_lock_exempts_anchor_and_resets_weekly(self):
        anchors = [("2024-01-08 01:00", "2024-01-08 02:00", 20.0),
                   ("2024-01-10 01:00", "2024-01-10 02:00", 5.0)]  # fmt: skip
        locked = self.run_guard(G2, anchors)
        self.assertEqual(locked.skips, {"weekly_lock": 1})
        self.assertEqual(len(self.research(locked)), 1)
        self.assertEqual(self.research(locked)[0]["entry_time"], ts("2024-01-16 12:00"))
        self.assertEqual(sum(t["reason"] == "EXTERNAL" for t in locked.trades), 2)
        free = self.run_guard(G0, anchors)
        self.assertEqual(len(self.research(free)), 2)

    def test_scaled_lock_and_brake_use_week_start_equity(self):
        def research_count(net, start_equity=400.0):
            anchors = [("2024-01-08 01:00", "2024-01-08 02:00", net)]
            result = self.run_guard(G3_SCALED, anchors, start_equity)
            return len(self.research(result)), result.skips

        self.assertEqual(research_count(9.0), (1, {"weekly_lock": 1}))  # +2.25% >= +2%
        self.assertEqual(research_count(7.0), (2, {}))  # +1.75%
        self.assertEqual(research_count(-15.0), (1, {"weekly_brake": 1}))  # -3.75% <= -3.5%
        self.assertEqual(research_count(-13.0), (2, {}))  # -3.25%
        self.assertEqual(research_count(15.0, 1000.0), (2, {}))  # +1.5% of 1000
        self.assertEqual(research_count(21.0, 1000.0), (1, {"weekly_lock": 1}))

    def test_max_concurrent_counts_but_never_blocks_the_protected_anchor(self):
        inject(self.hm, F01_RULE, [("2024-01-10 04:00", 1, None)])
        inject(self.hm, F15_RULE, [("2024-01-09 12:00", 1, "2024-01-09 20:00"),
                                   ("2024-01-10 12:00", 1, "2024-01-10 20:00")])  # fmt: skip
        anchors = [("2024-01-09 08:00", "2024-01-09 23:00", 1.0),
                   ("2024-01-10 08:00", "2024-01-10 09:00", 1.0)]  # fmt: skip
        guard = HarvestGuard("one", max_concurrent=1)
        v = variant([ANCHOR, XAU_F01, XAU_F15], guard)
        result = replay(v, {"XAUUSD": self.hm}, external=anchor_trades(anchors))
        self.assertEqual(result.skips, {"concurrency": 2})
        self.assertEqual(sum(t["reason"] == "EXTERNAL" for t in result.trades), 2)
        self.assertEqual([t["sleeve"] for t in self.research(result)], ["XAUUSD_F01"])
        open_guard = replace(guard, protect_anchor=False)
        result = replay(
            variant([ANCHOR, XAU_F01, XAU_F15], open_guard),
            {"XAUUSD": self.hm},
            external=anchor_trades(anchors),
        )
        self.assertEqual(sum(t["reason"] == "EXTERNAL" for t in result.trades), 1)

    def test_one_open_position_per_sleeve(self):
        inject(self.hm, F01_RULE, [("2024-01-09 04:00", 1, None), ("2024-01-09 08:00", -1, None)])
        result = replay(variant([XAU_F01]), {"XAUUSD": self.hm})
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.skips, {"busy_sleeve": 1})

    def test_guard_validation(self):
        with self.assertRaises(ValueError):
            HarvestGuard("bad", weekly_lock_pct=0.0)
        with self.assertRaises(ValueError):
            HarvestGuard("bad", max_concurrent=0)


class CompoundingTests(unittest.TestCase):
    def test_multiplier_steps_caps_and_halves_in_drawdown(self):
        comp = COMP_STEP500_CAP8_DD12
        self.assertEqual(comp.multiplier(400, 400), 1.0)
        self.assertEqual(comp.multiplier(999.99, 999.99), 1.0)
        self.assertEqual(comp.multiplier(1000, 1000), 2.0)
        self.assertEqual(comp.multiplier(4100, 4100), 8.0)
        self.assertEqual(comp.multiplier(50_000, 50_000), 8.0)
        self.assertEqual(comp.multiplier(880, 1000), 0.5)  # exactly 12% below peak
        self.assertEqual(comp.multiplier(890, 1000), 1.0)
        self.assertEqual(comp.multiplier(4400, 5000), 4.0)
        self.assertEqual(FIXED_MIN_LOT.multiplier(10_000, 20_000), 1.0)

    def test_lots_respect_min_lot_and_step(self):
        comp = COMP_STEP500_CAP8_DD12
        xau, spx = HARVEST_COSTS["XAUUSD"], HARVEST_COSTS["SPXUSD"]
        self.assertEqual(comp.lots(xau, 1500, 1500), 0.03)
        self.assertEqual(comp.lots(xau, 1500, 1720), 0.01)  # 1.5x floors to one step
        self.assertEqual(comp.lots(spx, 1500, 1500), 0.42)
        self.assertEqual(comp.lots(spx, 1500, 1720), 0.21)
        self.assertEqual(comp.lots(spx, 900, 1100), 0.14)  # never below the 0.14 minimum
        self.assertEqual(FIXED_MIN_LOT.lots(spx, 9000, 9000), 0.14)
        with self.assertRaises(ValueError):
            LotPolicy("bad", compounding=True, dd_factor=0.0)
        with self.assertRaises(ValueError):
            LotPolicy("bad", compounding=True, dd_throttle_pct=1.0)

    def setUp(self):
        self.hm = flat_market()
        inject(self.hm, F15_RULE, [("2024-01-09 12:00", 1, "2024-01-09 20:00")])
        self.v = variant([ANCHOR, XAU_F15])

    def research_trade(self, result):
        return next(t for t in result.trades if t["reason"] != "EXTERNAL")

    def test_realized_growth_scales_research_lots_only(self):
        anchors = anchor_trades([("2024-01-08 01:00", "2024-01-08 02:00", 700.0),
                                 ("2024-01-10 01:00", "2024-01-10 02:00", 10.0)])  # fmt: skip
        markets = {"XAUUSD": self.hm}
        comp = replay(self.v, markets, external=anchors, lot_policy=COMP_STEP500_CAP8_DD12)
        fixed = replay(self.v, markets, external=anchors, lot_policy=FIXED_MIN_LOT)
        self.assertEqual(self.research_trade(comp)["lots"], 0.02)
        self.assertEqual(self.research_trade(fixed)["lots"], 0.01)
        self.assertEqual(comp.trades[-1]["net_usd"], 10.0)
        scaled = replay(
            self.v,
            markets,
            external=anchors,
            lot_policy=replace(COMP_STEP500_CAP8_DD12, scale_anchor=True),
        )
        self.assertEqual(scaled.trades[-1]["net_usd"], 20.0)
        self.assertEqual(scaled.lot_policy, "Comp_Step500_Cap8_DD12")

    def test_drawdown_throttle_halves_the_multiplier(self):
        markets = {"XAUUSD": self.hm}
        loss = anchor_trades([("2024-01-08 01:00", "2024-01-08 02:00", -150.0)])
        flat = anchor_trades([("2024-01-08 01:00", "2024-01-08 02:00", 0.0)])
        kw = {"lot_policy": COMP_STEP500_CAP8_DD12, "start_equity": 1000.0}
        hit = self.research_trade(replay(self.v, markets, external=loss, **kw))
        calm = self.research_trade(replay(self.v, markets, external=flat, **kw))
        self.assertEqual((hit["lot_mult"], hit["lots"]), (0.5, 0.01))
        self.assertEqual((calm["lot_mult"], calm["lots"]), (2.0, 0.02))

    def test_peak_drawdown_is_measured_from_the_running_peak(self):
        self.assertAlmostEqual(peak_drawdown_pct(np.array([500.0, 390.0]), 400.0), 22.0)
        self.assertEqual(peak_drawdown_pct(np.array([]), 400.0), 0.0)
        anchors = anchor_trades([("2024-01-08 01:00", "2024-01-08 02:00", 100.0),
                                 ("2024-01-09 01:00", "2024-01-09 02:00", -110.0)])  # fmt: skip
        result = replay(variant([ANCHOR]), {}, external=anchors)
        self.assertAlmostEqual(result.max_dd_peak_pct, 22.0)
        metrics = harvest_metrics(result)
        self.assertAlmostEqual(metrics.ending_equity, 390.0)
        self.assertAlmostEqual(metrics.max_dd_peak_pct, 22.0)


class StressTests(unittest.TestCase):
    def test_stress_scales_friction_1p5x_and_swap_1p3x_but_not_the_anchor(self):
        hm = flat_market()
        rule = replace(F01_RULE, donchian=11)
        sleeve = HarvestSleeve("XAUUSD_O", "XAUUSD", "F01", rule, replace(F01_PLAN, max_hold_h=24))
        inject(hm, rule, [("2024-01-09 12:00", 1, None)])
        anchors = anchor_trades([("2024-01-15 01:00", "2024-01-15 02:00", 10.0)])
        v = variant([ANCHOR, sleeve])
        base = replay(v, {"XAUUSD": hm}, external=anchors)
        stress = replay(v, {"XAUUSD": hm}, external=anchors, scen=STRESS)
        b, s = base.trades[0], stress.trades[0]
        self.assertAlmostEqual(s["cost_usd"] / b["cost_usd"], 1.5)
        self.assertAlmostEqual(s["swap_usd"] / b["swap_usd"], 1.3)
        self.assertLess(s["net_usd"], b["net_usd"])
        self.assertEqual(base.trades[-1]["net_usd"], stress.trades[-1]["net_usd"])


# --------------------------------------------------------------------------------------
# Challenger filters
# --------------------------------------------------------------------------------------


class VolGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m1 = synthetic_m1("2024-01-01", 200, 1800.0, 0.0004, 21)
        cls.hm = prepare_harvest_market("XAUUSD", cls.m1)

    def test_gate_keeps_a_subset_inside_the_band_with_d1_slope_agreement(self):
        base = sleeve_signals(self.hm, F15_RULE)
        gated = sleeve_signals(self.hm, F15_RULE, V1_GATE)
        self.assertGreater(len(gated), 0)
        self.assertLess(len(gated), len(base))
        self.assertTrue(set(gated.time_ns) <= set(base.time_ns))
        self.assertTrue(((gated.atr_pct_rank >= 0.10) & (gated.atr_pct_rank <= 0.95)).all())
        ema = _d1_ema(self.hm.d1, 50)
        slope = last_closed(
            self.hm.d1.close_ns.to_numpy(np.int64),
            (ema - ema.shift(5)).to_numpy(float),
            gated.time_ns.to_numpy(np.int64),
        )
        np.testing.assert_array_equal(np.sign(slope), gated.direction)
        wide = sleeve_signals(self.hm, F15_RULE, replace(V1_GATE, lo_pct=0.0, hi_pct=1.0))
        self.assertGreaterEqual(len(wide), len(gated))

    def test_atr_percentile_is_causal(self):
        cut = ts("2024-06-03 00:00")
        part = prepare_harvest_market("XAUUSD", self.m1[self.m1.index < cut])
        full = atr_percentile(self.hm, "H1", 260)
        head = atr_percentile(part, "H1", 260)
        self.assertTrue(np.isfinite(head).any())
        np.testing.assert_allclose(full[: len(head)], head, equal_nan=True)

    def test_gate_validation(self):
        with self.assertRaises(ValueError):
            VolRegimeGate(lo_pct=0.5, hi_pct=0.5)
        with self.assertRaises(ValueError):
            VolRegimeGate(lookback_days=5)


def d1_panel(mus, days=100, vol=0.002, seed=0):
    rng = np.random.default_rng(seed)
    close_ns = ns("2024-01-01") + np.arange(1, days + 1, dtype=np.int64) * NS_PER_DAY
    out = {}
    for name, mu in mus.items():
        close = 100.0 * np.exp(np.cumsum(mu + vol * rng.standard_normal(days)))
        out[name] = SimpleNamespace(d1=pd.DataFrame({"close": close, "close_ns": close_ns}))
    return out


class CrossSectionTests(unittest.TestCase):
    def test_top_and_bottom_forty_percent_with_sign_agreement(self):
        markets = d1_panel({"A": 0.005, "B": 0.002, "C": 0.0, "D": -0.002, "E": -0.005})
        panel = build_xs_panel(markets, list(markets), V4_XS)
        last = -1
        self.assertEqual({s for s in "ABCDE" if panel.long_ok[s][last]}, {"A", "B"})
        self.assertEqual({s for s in "ABCDE" if panel.short_ok[s][last]}, {"D", "E"})
        self.assertFalse(panel.long_ok["A"][V4_XS.vol_days - 1])  # still warming up

    def test_small_or_one_sided_universe(self):
        two = d1_panel({"A": 0.004, "B": -0.004})
        panel = build_xs_panel(two, list(two), V4_XS)
        self.assertFalse(panel.long_ok["A"].any() or panel.short_ok["B"].any())
        ups = d1_panel({"A": 0.006, "B": 0.003, "C": 0.002})
        panel = build_xs_panel(ups, list(ups), V4_XS)
        self.assertEqual({s for s in "ABC" if panel.long_ok[s][-1]}, {"A"})
        self.assertFalse(any(panel.short_ok[s].any() for s in "ABC"))

    def test_score_is_scale_free_and_vol_normalised(self):
        quiet = d1_panel({"Q": 0.002}, vol=0.001, seed=3)["Q"].d1
        loud = d1_panel({"L": 0.004}, vol=0.02, seed=3)["L"].d1
        scaled = quiet.assign(close=quiet.close * 1000.0)
        pd.testing.assert_series_equal(xs_score(quiet, V4_XS), xs_score(scaled, V4_XS))
        self.assertGreater(xs_score(quiet, V4_XS).iloc[-1], xs_score(loud, V4_XS).iloc[-1])

    def test_apply_xs_filters_by_last_closed_day(self):
        markets = d1_panel({"A": 0.005, "B": 0.002, "C": 0.0, "D": -0.002, "E": -0.005})
        panel = build_xs_panel(markets, list(markets), V4_XS)
        after = int(panel.close_ns[-1]) + NS_PER_HOUR
        before = int(panel.close_ns[0]) - NS_PER_HOUR
        table = _signal_frame([after, after, before], [1, -1, 1], [1.0] * 3, [0, 1, 2])
        kept = apply_xs(table, "B", panel)
        self.assertEqual(list(kept.direction), [1])
        self.assertEqual(int(kept.time_ns.iloc[0]), after)

    def test_validation(self):
        with self.assertRaises(ValueError):
            XsConfirm(frac=0.6)
        with self.assertRaises(ValueError):
            XsConfirm(min_universe=1)


class CarryTests(unittest.TestCase):
    def test_adverse_swap_side_is_capped_at_24h(self):
        hm = flat_market()
        carry = replace(F01_PLAN, max_hold_h=24.0)
        long_sleeve = HarvestSleeve("XAUUSD_F01", "XAUUSD", "F01", F01_RULE, F01_PLAN, carry)
        inject(hm, F01_RULE, [("2024-01-09 04:00", 1, None), ("2024-01-16 04:00", -1, None)])
        result = replay(variant([long_sleeve]), {"XAUUSD": hm})
        long_trade, short_trade = result.trades
        self.assertTrue(long_trade["carry_plan"])  # XAU long pays -0.4725 per night
        self.assertEqual(long_trade["exit_time"], ts("2024-01-10 04:00"))
        self.assertFalse(short_trade["carry_plan"])  # XAU short pays no swap
        self.assertEqual(short_trade["exit_time"], ts("2024-01-19 04:00"))


# --------------------------------------------------------------------------------------
# Catalog
# --------------------------------------------------------------------------------------


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.variants = build_harvest_variants()
        cls.by_name = {v.name: v for v in cls.variants}

    def research(self, v, family):
        return [s for s in v.sleeves if s.family == family]

    def test_controls_are_faithful(self):
        p2 = self.by_name["P2_Live4_G0"]
        self.assertEqual(p2.guard, G0)
        self.assertTrue(p2.sleeves[0].anchor)
        self.assertEqual(p2.symbols, tuple(sorted(LIVE4)))
        for s in self.research(p2, "F15"):
            self.assertEqual((s.rule, s.plan), (F15_RULE, F15_PLAN))
            self.assertEqual((s.plan.sl_atr, s.plan.tp_atr, s.plan.max_hold_h), (1.6, 2.4, 8.0))
            self.assertEqual((s.rule.signal_close_hour, s.rule.flat_hour), (12, 20.0))
            self.assertEqual(s.rule.weekdays, (0, 1, 2, 3))
        for s in self.research(p2, "F01"):
            self.assertEqual((s.rule.donchian, s.rule.adx_min), (10, 18.0))
            self.assertEqual((s.plan.sl_atr, s.plan.tp_atr, s.plan.be_r), (1.8, 3.2, 1.2))
            self.assertEqual(s.plan.max_hold_h, 72.0)
        p1 = self.by_name["P1_Live4_G2"]
        self.assertEqual((p1.guard.max_concurrent, p1.guard.weekly_lock_usd), (4, 15.0))
        self.assertTrue(p1.guard.protect_anchor)
        self.assertEqual(self.by_name["P8_ISPos7_G0"].symbols, tuple(sorted(ISPOS7)))
        self.assertEqual(self.by_name["P8_ISPos7_G2"].guard, G2)
        self.assertFalse(any(s.anchor for s in self.by_name["P3_Live4_Standalone"].sleeves))
        self.assertEqual([s.anchor for s in self.by_name["A0_5751_Anchor"].sleeves], [True])
        self.assertTrue(set(VERIFIED_HARVEST) <= set(self.by_name))

    def test_parameters_are_uniform_across_symbols(self):
        for v in self.variants:
            for family in ("F15", "F15_LDN", "F01"):
                configs = {
                    (s.rule, s.plan, s.carry_plan, s.gate, s.xs) for s in self.research(v, family)
                }
                self.assertLessEqual(len(configs), 1, (v.name, family))

    def test_every_neighbor_moves_one_lever_by_twenty_percent(self):
        primaries = {v.name for v in self.variants if v.role == "primary"}
        rings = {}
        for v in self.variants:
            if v.role != "neighbor":
                continue
            anchor = self.by_name[v.neighbors_of]
            self.assertEqual(v.universe, anchor.universe)
            rings.setdefault(v.neighbors_of, []).append(v)
            moved = []
            for a, b in zip(anchor.sleeves, v.sleeves):
                self.assertEqual((a.symbol, a.family), (b.symbol, b.family))
                for part in ("rule", "plan", "carry_plan", "gate", "xs"):
                    x, y = getattr(a, part), getattr(b, part)
                    if x == y:
                        continue
                    for key, value in vars(x).items():
                        if getattr(y, key) == value:
                            continue
                        if key == "hi_pct":  # the lever is the excluded top tail
                            moved.append((1.0 - getattr(y, key)) / (1.0 - value))
                        else:
                            moved.append(getattr(y, key) / value)
            for key in ("weekly_lock_pct", "weekly_brake_pct"):
                if getattr(anchor.guard, key) != getattr(v.guard, key):
                    moved.append(getattr(v.guard, key) / getattr(anchor.guard, key))
            self.assertTrue(moved, v.name)
            for ratio in moved:
                self.assertAlmostEqual(min(abs(ratio - 0.8), abs(ratio - 1.2)), 0.0, 9, v.name)
        self.assertEqual(set(rings), primaries | {"P2_Live4_G0"})
        self.assertTrue(all(len(r) >= 4 for r in rings.values()))
        self.assertEqual(len(rings["P2_Live4_G0"]), 8)

    def test_challengers_match_their_design(self):
        v1 = self.by_name["V1_VOL_REGIME_GATE"]
        self.assertTrue(all(s.gate == V1_GATE for s in v1.sleeves if not s.anchor))
        self.assertEqual((V1_GATE.lo_pct, V1_GATE.hi_pct), (0.10, 0.95))
        v2 = self.by_name["V2_DUAL_SESSION_ZERO_SWAP"]
        self.assertFalse(self.research(v2, "F01"))
        for s in v2.sleeves:
            if not s.anchor:
                self.assertLessEqual(s.rule.flat_hour, 21.0)
                self.assertLessEqual(s.plan.max_hold_h, s.rule.flat_hour - s.rule.signal_close_hour)
        v3 = self.by_name["V3_SCALED_WEEKLY_GUARD"]
        self.assertEqual((v3.guard.weekly_lock_pct, v3.guard.weekly_brake_pct), (0.02, 0.035))
        self.assertIsNone(v3.guard.weekly_lock_usd)
        self.assertTrue(v3.guard.protect_anchor)
        self.assertEqual(self.by_name["V3x_SCALED_WEEKLY_GUARD_lock3"].guard.weekly_lock_pct, 0.03)
        v4 = self.by_name["V4_XS_CONFIRM_HARVEST"]
        self.assertTrue(all(s.xs == V4_XS for s in v4.sleeves if not s.anchor))
        v5 = self.by_name["V5_ASYM_CARRY_HARVEST"]
        self.assertEqual(v5.guard, G3_SCALED)
        for s in self.research(v5, "F01"):
            self.assertEqual((s.plan.max_hold_h, s.carry_plan.max_hold_h), (72.0, 24.0))
        self.assertTrue(all(v.rationale for v in self.variants if v.role != "neighbor"))

    def test_anchorless_catalog_and_fingerprint(self):
        bare = build_harvest_variants(use_5751=False)
        names = {v.name for v in bare}
        self.assertNotIn("A0_5751_Anchor", names)
        self.assertNotIn("P3_Live4_Standalone", names)
        self.assertFalse(any(s.anchor for v in bare for s in v.sleeves))
        self.assertEqual(catalog_fingerprint(self.variants), catalog_fingerprint(self.variants))
        self.assertNotEqual(catalog_fingerprint(self.variants), catalog_fingerprint(bare))
        shifted = build_harvest_variants(f15_signal_hour=11)
        self.assertNotEqual(catalog_fingerprint(shifted), catalog_fingerprint(self.variants))
        f15 = self.research(shifted[1], "F15")[0]
        self.assertEqual(f15.rule.signal_close_hour, 11)


# --------------------------------------------------------------------------------------
# Verdict gate and root-cause log
# --------------------------------------------------------------------------------------


def metric(net=100.0, pf=1.5, pos=55.0, mdd=15.0, dry=4, zero=0.0, **kw) -> HarvestMetrics:
    fields = dict(
        weeks=100, pos_weeks_pct=pos, neg_weeks_pct=100.0 - pos - zero, zero_weeks_pct=zero,
        active_pos_weeks_pct=pos, worst_week=-20.0, best_week=30.0, mean_week=net / 100,
        max_non_pos_streak=dry, weekly_sharpe=1.0, profit_factor=pf, max_dd_pct=mdd,
        max_dd_realized_pct=mdd, net_usd=net, trades=200, win_rate=0.5,
    )  # fmt: skip
    fields.update(kw)
    return HarvestMetrics(**fields)


def splits(**kw):
    return {s: metric(**kw) for s in ("holdout", "is", "oos")}


class VerdictTests(unittest.TestCase):
    def setUp(self):
        ctrl_comp = metric(max_dd_peak_pct=25.0, return_sharpe=1.0, ending_equity=30_000.0)
        self.controls = {
            "P2": ControlEvidence(splits(pos=50.0, mdd=20.0, dry=6), ctrl_comp),
            "P8": ControlEvidence(splits(pos=52.0, mdd=19.0, dry=5), ctrl_comp),
        }
        self.fixed = splits(pos=60.0, mdd=15.0, dry=4)
        self.stress = splits(net=80.0, pf=1.3)
        self.comp = metric(max_dd_peak_pct=18.0, return_sharpe=1.4, ending_equity=40_000.0)
        self.ring = [(metric(), metric(pos=58.0)) for _ in range(4)]

    def verdict(self, **kw):
        args = dict(
            fixed=self.fixed, stress=self.stress, compound=self.comp, controls=self.controls,
            neighbors=self.ring,
        )  # fmt: skip
        args.update(kw)
        return harvest_verdict("V9", **args)

    def test_promote_needs_robustness_and_a_beat_of_both_controls(self):
        v = self.verdict()
        self.assertEqual(v["verdict"], "PROMOTE_TO_SHADOW")
        self.assertEqual(v["root_causes"], [])
        self.assertEqual(v["live_promotion"], "BLOCKED")
        self.assertEqual(v["beats"], {"P2": True, "P8": True})

    def test_partial_beat_and_robust_not_better(self):
        controls = dict(self.controls)
        controls["P8"] = ControlEvidence(splits(pos=65.0, mdd=19.0, dry=5), self.comp)
        v = self.verdict(controls=controls)
        self.assertEqual(v["verdict"], "PARTIAL_BEAT")
        self.assertIn("NO_WEEKLY_EDGE_P8", v["root_causes"])
        controls["P2"] = controls["P8"]
        self.assertEqual(self.verdict(controls=controls)["verdict"], "ROBUST_NOT_BETTER")

    def test_fail_closed_cases(self):
        hold = dict(self.fixed, holdout=metric(net=-5.0, pf=0.9))
        v = self.verdict(fixed=hold)
        self.assertEqual((v["verdict"], v["root_causes"][0]), ("FAIL", "HOLDOUT_FAIL"))
        v = self.verdict(stress=dict(self.stress, oos=metric(net=-1.0, pf=0.95)))
        self.assertIn("COST_STRESS_FAIL", v["root_causes"])
        v = self.verdict(zero_swap_breaches=1)
        self.assertEqual(v["verdict"], "FAIL")
        self.assertIn("ZERO_SWAP_BREACH", v["root_causes"])
        losing = [(metric(net=-10.0, pf=0.8), metric(net=-5.0))] * 3 + self.ring[:1]
        self.assertIn("PARAMETER_FRAGILE", self.verdict(neighbors=losing)["root_causes"])
        cliff = [(metric(), metric(pos=40.0))] * 4
        self.assertIn("PARAMETER_CLIFF", self.verdict(neighbors=cliff)["root_causes"])
        empty = self.verdict(neighbors=[])
        self.assertEqual(empty["verdict"], "FAIL")
        self.assertIn("NEIGHBORS_ABSENT", empty["root_causes"])
        self.assertNotIn("PARAMETER_FRAGILE", empty["root_causes"])

    def test_missing_control_or_compounding_cannot_promote(self):
        v = self.verdict(controls={"P2": self.controls["P2"], "P8": None})
        self.assertEqual(v["verdict"], "PARTIAL_BEAT")
        self.assertIn("CONTROL_ABSENT_P8", v["root_causes"])
        v = self.verdict(compound=None)
        self.assertEqual(v["verdict"], "ROBUST_NOT_BETTER")
        self.assertIn("COMPOUND_SHARPE_WORSE_P2", v["root_causes"])

    def test_verified_control_numbers_also_gate(self):
        controls = dict(self.controls)
        controls["P2"] = replace(controls["P2"], verified={"oos": {"pos_weeks_pct": 62.0}})
        v = self.verdict(controls=controls)
        self.assertEqual(v["verdict"], "PARTIAL_BEAT")
        self.assertFalse(v["checks"]["oos_pos_weeks_beats_P2"])

    def test_worse_drawdown_or_dry_spell_blocks_the_beat(self):
        worse = dict(self.fixed, oos=metric(pos=60.0, mdd=19.5, dry=4))
        v = self.verdict(fixed=worse)
        self.assertEqual(v["verdict"], "PARTIAL_BEAT")
        self.assertIn("DRAWDOWN_BREACH_P8", v["root_causes"])
        dry = dict(self.fixed, oos=metric(pos=60.0, mdd=15.0, dry=7))
        v = self.verdict(fixed=dry)
        self.assertIn("DRY_SPELL_P2", v["root_causes"])


class RootCauseLogTests(unittest.TestCase):
    def record(self, **kw):
        fields = dict(
            timestamp="2026-12-18T00:00:00Z", round_id="R15", candidate="V1_VOL_REGIME_GATE",
            verdict="FAIL", root_causes=("HOLDOUT_FAIL", "NO_WEEKLY_EDGE_P2"),
            evidence={"oos_pos_wks_pct": 51.234, "neighbors_is_oos_positive": "5/6/6"},
            next_action="Drop; do not retune on holdout or neighbors.",
        )  # fmt: skip
        fields.update(kw)
        return HarvestRootCause(**fields)

    def test_markdown_and_jsonl_are_append_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "logs" / "ROOT_CAUSE_LOG.md"
            append_harvest_root_cause(md, self.record())
            first = md.read_bytes()
            append_harvest_root_cause(md, self.record(candidate="V2_DUAL_SESSION_ZERO_SWAP"))
            self.assertTrue(md.read_bytes().startswith(first))
            text = md.read_text()
            self.assertTrue(text.startswith(ROOT_CAUSE_HEADER))
            self.assertIn("`HOLDOUT_FAIL`", text)
            self.assertIn("oos_pos_wks_pct: 51.23", text)
            lines = md.with_suffix(".jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[1])["candidate"], "V2_DUAL_SESSION_ZERO_SWAP")

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.record(root_causes=("MADE_UP",))
        with self.assertRaises(ValueError):
            self.record(verdict="LIVE")
        with self.assertRaises(ValueError):
            self.record(verdict="PROMOTE_TO_SHADOW", root_causes=("HOLDOUT_FAIL",))
        info = self.record(verdict="PROMOTE_TO_SHADOW", root_causes=("MINLOT_RISK_OVER_CAP",))
        self.assertEqual(info.verdict, "PROMOTE_TO_SHADOW")
        self.assertTrue(INFO_CAUSES <= set(HARVEST_ROOT_CAUSES))
        self.assertIn("NOT_MEASURED", VERDICTS)


# --------------------------------------------------------------------------------------
# Yearly table and parity
# --------------------------------------------------------------------------------------


class YearlyAndParityTests(unittest.TestCase):
    def test_yearly_rows_chain_equity_and_count_positive_years(self):
        anchors = anchor_trades([
            ("2023-12-20 01:00", "2023-12-20 02:00", 10.0),
            ("2024-03-05 01:00", "2024-03-05 02:00", -30.0),
            ("2024-07-09 01:00", "2024-07-09 02:00", 5.0),
            ("2025-01-07 01:00", "2025-01-07 02:00", 8.0),
        ])  # fmt: skip
        result = replay(
            variant([ANCHOR]), {}, external=anchors, start="2023-12-18", end="2025-01-11"
        )
        rows = yearly_table(result)
        self.assertEqual([r["year"] for r in rows], [2023, 2024, 2025])
        self.assertEqual([r["net_usd"] for r in rows], [10.0, -25.0, 8.0])
        self.assertEqual([r["ending_equity"] for r in rows], [410.0, 385.0, 393.0])
        self.assertEqual([r["trades"] for r in rows], [1, 2, 1])
        self.assertEqual(years_positive(rows), {"positive": 2, "total": 3})

    def test_parity_flags_only_out_of_tolerance_fields(self):
        engine = {"oos": {"net_usd": 100.0, "pos_weeks_pct": 50.0, "max_dd_pct": 21.0}}
        verified = {"oos": {"net_usd": 120.0, "pos_weeks_pct": 54.0, "max_dd_pct": 20.0}}
        table = parity_table(engine, verified)
        self.assertAlmostEqual(table["oos"]["net_usd"]["delta"], -20.0)
        warnings = parity_warnings("P2_Live4_G0", table)
        self.assertEqual(len(warnings), 2)
        self.assertTrue(any("net_usd" in w for w in warnings))
        self.assertTrue(any("pos_weeks_pct" in w for w in warnings))
        close = parity_table({"oos": {"net_usd": 110.0}}, {"oos": {"net_usd": 120.0}})
        self.assertEqual(parity_warnings("P2_Live4_G0", close), [])


# --------------------------------------------------------------------------------------
# Loaders
# --------------------------------------------------------------------------------------


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.m1 = synthetic_m1("2024-01-01", 2, 1800.0, 0.0004, 5)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pickled_frame_with_datetime_index(self):
        path = self.root / "XAUUSD_M1.pkl"
        self.m1.to_pickle(path)
        expected = self.m1.set_axis(self.m1.index.as_unit("ns"))
        pd.testing.assert_frame_equal(
            wc_runner.read_ohlc_file(path), expected, check_names=False, check_freq=False
        )

    def test_pickled_mt5_rates_array_and_symbol_dict(self):
        rates = np.zeros(len(self.m1), dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"),
                                              ("low", "<f8"), ("close", "<f8"),
                                              ("tick_volume", "<u8")])  # fmt: skip
        rates["time"] = self.m1.index.as_unit("s").asi8
        for col in ("open", "high", "low", "close"):
            rates[col] = self.m1[col].to_numpy()
        path = self.root / "XAUUSD_M1.pkl"
        with path.open("wb") as handle:
            pickle.dump(rates, handle)
        frame = wc_runner.read_ohlc_file(path)
        self.assertEqual(frame.index[0], self.m1.index[0])
        np.testing.assert_allclose(frame.close.to_numpy(), self.m1.close.to_numpy())
        other = self.m1 * 0.5
        bundle = self.root / "bundle_M1.pkl"
        with bundle.open("wb") as handle:
            pickle.dump({"XAUUSDm": self.m1.reset_index(names="time"),
                         "EURUSDm": other.reset_index(names="time")}, handle)  # fmt: skip
        eur = wc_runner.read_ohlc_file(bundle, symbol="EURUSD")
        np.testing.assert_allclose(eur.close.to_numpy(), other.close.to_numpy())
        bad = self.root / "bad.pkl"
        with bad.open("wb") as handle:
            pickle.dump(42, handle)
        with self.assertRaises(ValueError):
            wc_runner.read_ohlc_file(bad)

    def test_anchor_trades_from_pickle_and_csv(self):
        frame = pd.DataFrame(
            {
                "open_time": pd.to_datetime(["2024-01-08 08:00", "2024-01-09 08:00"]),
                "close_time": pd.to_datetime(["2024-01-08 10:00", "2024-01-09 12:00"]),
                "profit": [10.0, -4.0],
                "swap": [-0.5, 0.0],
                "commission": [-0.2, -0.2],
                "type": ["buy", "sell"],
                "volume": [0.01, 0.02],
            }
        )
        pkl, csv = self.root / "trades.pkl", self.root / "trades.csv"
        frame.to_pickle(pkl)
        frame.to_csv(csv, index=False)
        for path in (pkl, csv):
            trades = wc_runner.read_external_trades(path)
            np.testing.assert_allclose(trades.net_usd, [9.3, -4.2])
            self.assertEqual(list(trades.direction), [1, -1])
            self.assertEqual(list(trades.lots), [0.01, 0.02])
            self.assertEqual(int(trades.entry_ns.iloc[0]), ns("2024-01-08 08:00"))

    def test_discovery_aliases_and_format_preference(self):
        for name in ("US500m_M1.csv", "US500m_M1.pkl", "XTIUSD_M1.csv", "XAUUSD_H1.csv",
                     "XAUUSD_M1.csv", "trades.pkl"):  # fmt: skip
            (self.root / name).write_text("x")
        spx = runner.discover_symbol_files(self.root, "SPXUSD")
        self.assertEqual([p.name for p in spx], ["US500m_M1.pkl"])
        self.assertEqual(
            [p.name for p in runner.discover_symbol_files(self.root, "WTIUSD")], ["XTIUSD_M1.csv"]
        )
        self.assertEqual(
            [p.name for p in runner.discover_symbol_files(self.root, "XAUUSD")], ["XAUUSD_M1.csv"]
        )


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

CLI_FIXTURES = {
    "XAUUSD": (1800.0, 0.0004, 1), "USDJPY": (110.0, 0.0002, 2), "EURUSD": (1.10, 0.0002, 3),
    "SPXUSD": (4000.0, 0.0003, 5), "GBPUSD": (1.30, 0.00022, 7), "AUDUSD": (0.70, 0.00025, 4),
    "NSXUSD": (14000.0, 0.00035, 6), "WTIUSD": (70.0, 0.0005, 8),
}  # fmt: skip
FILE_NAMES = {"SPXUSD": "US500m", "WTIUSD": "XTIUSD"}
CLI_SPLITS = [
    "--split", "holdout=2024-04-01:2024-04-29",
    "--split", "is=2024-04-29:2024-05-27",
    "--split", "oos=2024-05-27:2024-06-18",
]  # fmt: skip


def write_cli_fixtures(root: Path, skip=()) -> None:
    for i, (symbol, (price, vol, seed)) in enumerate(CLI_FIXTURES.items()):
        if symbol in skip:
            continue
        frame = synthetic_m1("2024-01-01", 170, price, vol, seed).reset_index(names="time")
        name = FILE_NAMES.get(symbol, symbol)
        if i % 2:
            frame.to_pickle(root / f"{name}_M1.pkl")
        else:
            frame["time"] = frame["time"].dt.strftime("%Y-%m-%d %H:%M")
            frame.to_csv(root / f"{name}_M1.csv", index=False, float_format="%.6f")


class SelectionTests(unittest.TestCase):
    def test_only_keeps_controls_and_the_family_rings(self):
        catalog = build_harvest_variants()
        names = {v.name for v in runner._select(catalog, ["V1_VOL_REGIME_GATE_Live4"])}
        self.assertTrue({"A0_5751_Anchor", "P2_Live4_G0", "P8_ISPos7_G0"} <= names)
        self.assertIn("V1n_lo8", names)
        self.assertIn("P2n_f01_don8", names)
        self.assertNotIn("V2_DUAL_SESSION_ZERO_SWAP", names)
        self.assertNotIn("V1_VOL_REGIME_GATE", names)
        with self.assertRaises(ValueError):
            runner._select(catalog, ["NOPE"])

    def test_run_plans(self):
        full = runner.run_plan("primary", compounding=True, yearly=True)
        self.assertEqual(len(full), 9)
        self.assertIn(("fixed", "full", "base"), full)
        self.assertIn(("compound", "comp", STRESS.name), full)
        self.assertEqual(
            runner.run_plan("neighbor", compounding=True, yearly=True),
            [("fixed", "is", "base"), ("fixed", "oos", "base")],
        )
        self.assertEqual(len(runner.run_plan("control", compounding=False, yearly=False)), 6)


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = cls.root / "data"
        cls.data.mkdir()
        write_cli_fixtures(cls.data)
        days = pd.date_range("2024-03-01", "2024-06-14", freq="B")
        rng = np.random.default_rng(9)
        cls.anchor = pd.DataFrame(
            {
                "entry_time": days + pd.Timedelta(hours=9),
                "exit_time": days + pd.Timedelta(hours=11),
                "net_usd": np.round(rng.normal(1.0, 4.0, len(days)), 2),
                "direction": "buy",
            }
        )
        cls.trades = cls.root / "trades.pkl"
        cls.anchor.to_pickle(cls.trades)
        cls.log = cls.root / "ROOT_CAUSE_LOG.md"
        cls.serial = cls.root / "serial"
        cls.code, cls.out = cls.run_cli(
            "--data-dir", str(cls.data), "--xau-5751-trades", str(cls.trades),
            "--output", str(cls.serial), "--root-cause-log", str(cls.log), *CLI_SPLITS,
        )  # fmt: skip

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def run_cli(*args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = runner.main(list(args))
        return code, out.getvalue()

    def test_end_to_end_outputs(self):
        self.assertEqual(self.code, 0, self.out)
        for name in ("COMPLETE", "summary.csv", "weekly_pnl.csv", "yearly.csv", "verdicts.json",
                     "manifest.json"):  # fmt: skip
            self.assertTrue((self.serial / name).exists(), name)
        summary = pd.read_csv(self.serial / "summary.csv")
        self.assertEqual(set(summary.window), {"holdout", "is", "oos", "full", "comp"})
        self.assertEqual(set(summary["mode"]), {"fixed", "compound"})
        self.assertEqual(set(summary.scenario), {BASE.name, STRESS.name})
        a0 = summary[(summary.variant == "A0_5751_Anchor") & (summary.window == "is")]
        entry = pd.to_datetime(self.anchor.entry_time, utc=True)
        in_is = (entry >= ts("2024-04-29")) & (entry < ts("2024-05-27"))
        expected = self.anchor.net_usd[in_is].sum()
        self.assertAlmostEqual(a0[a0.scenario == BASE.name].net_usd.iloc[0], expected)
        self.assertAlmostEqual(a0[a0.scenario == STRESS.name].net_usd.iloc[0], expected)
        self.assertEqual(summary.zero_swap_breaches.sum(), 0)
        yearly = pd.read_csv(self.serial / "yearly.csv")
        self.assertEqual(set(yearly.window), {"full", "comp"})
        self.assertIn("P2_Live4_G0", set(yearly.variant))
        self.assertTrue(any((self.serial / "trades").glob("V2_DUAL_SESSION_ZERO_SWAP__*.csv")))

    def test_verdicts_manifest_and_log(self):
        verdicts = json.loads((self.serial / "verdicts.json").read_text())
        catalog = build_harvest_variants()
        expected = {v.name for v in catalog if v.role in ("primary", "extension")}
        self.assertEqual({v["candidate"] for v in verdicts}, expected)
        self.assertEqual(len(expected), 12)
        for v in verdicts:
            self.assertIn(v["verdict"], VERDICTS)
            self.assertEqual(v["live_promotion"], "BLOCKED")
            self.assertGreaterEqual(len(v["neighbor_names"]), 4)
        manifest = json.loads((self.serial / "manifest.json").read_text())
        self.assertEqual(manifest["live_promotion"], "BLOCKED")
        self.assertEqual(manifest["promotion_ceiling"], "PROMOTE_TO_SHADOW")
        self.assertFalse(manifest["live_config_touched"])
        self.assertFalse(manifest["verified_gating"])  # custom splits never gate on R10-R14
        self.assertEqual(manifest["catalog_sha256"], catalog_fingerprint(catalog))
        self.assertEqual(manifest["missing_symbols"], [])
        audit = manifest["data_audit"]
        self.assertTrue(audit["SPXUSD"]["files"][0].endswith("US500m_M1.pkl"))
        self.assertTrue(audit["WTIUSD"]["files"][0].endswith("XTIUSD_M1.pkl"))
        self.assertIn("P2_Live4_G0", manifest["parity"])
        self.assertEqual(manifest["control_stability"]["P2_Live4_G0"]["neighbors"], 8)
        self.assertTrue(any("Unverified cost rows" in w for w in manifest["warnings"]))
        lines = self.log.with_suffix(".jsonl").read_text().splitlines()
        self.assertGreaterEqual(len(lines), 12)
        self.assertTrue(all(json.loads(line)["round_id"] == "R15_weekly_harvest" for line in lines))
        self.assertIn("V5_ASYM_CARRY_HARVEST", self.log.read_text())

    def test_parallel_run_matches_serial_and_log_appends(self):
        before = self.log.read_bytes()
        output = self.root / "parallel"
        code, out = self.run_cli(
            "--data-dir", str(self.data), "--xau-5751-trades", str(self.trades),
            "--output", str(output), "--root-cause-log", str(self.log), "--jobs", "2",
            *CLI_SPLITS,
        )  # fmt: skip
        self.assertEqual(code, 0, out)
        for name in ("summary.csv", "weekly_pnl.csv", "yearly.csv", "verdicts.json"):
            self.assertEqual((self.serial / name).read_text(), (output / name).read_text(), name)
        self.assertTrue(self.log.read_bytes().startswith(before))
        self.assertGreater(len(self.log.read_bytes()), len(before))

    def test_partial_data_without_anchor_marks_not_measured(self):
        data = self.root / "partial"
        data.mkdir()
        write_cli_fixtures(data, skip=("GBPUSD",))
        output = self.root / "partial-out"
        code, out = self.run_cli(
            "--data-dir", str(data), "--output", str(output), "--skip-yearly", *CLI_SPLITS
        )
        self.assertEqual(code, 0, out)
        manifest = json.loads((output / "manifest.json").read_text())
        self.assertEqual(manifest["missing_symbols"], ["GBPUSD"])
        self.assertIn("V1_VOL_REGIME_GATE", manifest["skipped_variants"])
        self.assertIn("P8_ISPos7_G0", manifest["skipped_variants"])
        self.assertTrue(any("No --xau-5751-trades" in w for w in manifest["warnings"]))
        self.assertNotIn("A0_5751_Anchor", manifest["variants"])
        verdicts = {v["candidate"]: v for v in json.loads((output / "verdicts.json").read_text())}
        live4 = verdicts["V1_VOL_REGIME_GATE_Live4"]
        self.assertEqual(live4["verdict"], "FAIL")
        self.assertIn("NEIGHBORS_ABSENT", live4["root_causes"])
        self.assertIn("CONTROL_ABSENT_P8", live4["root_causes"])
        log = (output / "ROOT_CAUSE_LOG.md").read_text()
        self.assertIn("V1_VOL_REGIME_GATE | NOT_MEASURED", log)
        yearly = pd.read_csv(output / "yearly.csv")
        self.assertEqual(set(yearly["mode"]), {"compound"})  # --skip-yearly drops fixed 2011+

    def test_data_absent_exit_2(self):
        empty = self.root / "empty"
        empty.mkdir()
        output = self.root / "absent-out"
        code, _ = self.run_cli("--data-dir", str(empty), "--output", str(output))
        self.assertEqual(code, 2)
        payload = json.loads((output / "DATA_ABSENT.json").read_text())
        self.assertFalse(payload["measured"])
        self.assertEqual(sorted(payload["missing_live4"]), sorted(LIVE4))
        self.assertEqual(payload["live_promotion"], "BLOCKED")
        self.assertFalse((output / "summary.csv").exists())

    def test_input_errors_exit_3(self):
        output = self.root / "exists"
        output.mkdir()
        code, out = self.run_cli("--data-dir", str(self.data), "--output", str(output))
        self.assertEqual(code, 3)
        self.assertIn("refusing to overwrite", out)
        code, out = self.run_cli(
            "--data-dir", str(self.data), "--output", str(self.root / "x"), "--only", "NOPE"
        )
        self.assertEqual(code, 3)
        self.assertIn("unknown --only", out)

    def test_list_data(self):
        code, out = self.run_cli(
            "--data-dir", str(self.data), "--output", str(self.root / "unused"), "--list-data",
            "--xau-5751-trades", str(self.trades),
        )  # fmt: skip
        self.assertEqual(code, 0)
        self.assertIn("US500m_M1.pkl", out)
        self.assertIn('"missing": []', out)
        self.assertFalse((self.root / "unused").exists())


if __name__ == "__main__":
    unittest.main()
