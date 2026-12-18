"""Round-16 weekly-harvest suite. Synthetic M1 fixtures only; no market data download."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from scripts.research.loop_tune import run_weekly_harvest as r15_runner
from scripts.research.loop_tune import run_weekly_harvest_r16 as runner
from scripts.research.loop_tune.weekly_challengers import BASE, NS_PER_DAY, STRESS
from scripts.research.loop_tune.weekly_harvest import (
    COMP_STEP500_CAP8_DD12,
    EARLIEST_ROLLOVER_UTC_H,
    F01_PLAN,
    F01_RULE,
    F15_PLAN,
    F15_RULE,
    FIXED_MIN_LOT,
    G0,
    G2,
    G3_SCALED,
    HARVEST_COSTS,
    ISPOS7,
    LIVE4,
    VERDICTS,
    HarvestMarket,
    HarvestVariant,
    _signal_frame,
    build_harvest_variants,
    catalog_fingerprint,
    harvest_metrics,
    prepare_harvest_market,
    run_harvest,
)
from scripts.research.loop_tune.weekly_harvest_r16 import (
    CHALLENGERS,
    R16_RATIONALE,
    REFERENCE_ROLE,
    W1_SIZING,
    W2_PLAN,
    W2_QUALITY,
    W3_BLACKOUT,
    W3_BUDGET,
    W4_ROUTE,
    W5_BAND_PCT,
    W5_GUARD,
    BookGuard,
    DriftQuality,
    KellyVolTarget,
    R16Sleeve,
    R16Variant,
    RegimeRoute,
    TurnOfWeekBlackout,
    UsdFactorBudget,
    as_r16,
    body_ratio,
    build_r16_challengers,
    build_r16_variants,
    efficiency_ratio,
    run_harvest_r16,
    trail_view,
    usd_side,
    variant_tables_r16,
    weekly_stop,
)

PRIMARIES = (
    "W1_FRACTIONAL_KELLY_VOLTARGET",
    "W2_MULTI_HORIZON_DRIFT_CONFIRM",
    "W3_WEEKDAY_AND_CORR_BUDGET",
    "W4_REGIME_SWITCH_TREND_DRIFT",
    "W5_COMBINED_HARVEST_CHAMPION",
)
EXTENSIONS = tuple(f"{name}_Live4" for name in PRIMARIES) + ("W4x_REGIME_EXCLUSIVE_ROUTER",)
RING_SIZES = {"W1": 4, "W2": 8, "W3": 4, "W4": 4, "W4x": 4, "W5": 8}


def ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def ns(text: str) -> int:
    return int(ts(text).as_unit("ns").value)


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


def shaped_market(symbol="XAUUSD", price=2000.0, levels=(), bars=(), days=21) -> HarvestMarket:
    """Flat M1 market with hand-set prices and unit ATR on H1 and H4.

    `levels` are (start, end, price) spans with open = high = low = close; `bars` are
    (time, open, high, low, close) single bars applied afterwards.
    """
    index = pd.date_range("2024-01-01", periods=days * 1440, freq="min", tz="UTC")
    frame = pd.DataFrame(price, index=index, columns=["open", "high", "low", "close"])
    for start, end, level in levels:
        frame.loc[ts(start) : ts(end) - pd.Timedelta(minutes=1), :] = level
    for when, o, h, lo, c in bars:
        frame.loc[ts(when), :] = (o, h, lo, c)
    hm = prepare_harvest_market(symbol, frame)
    hm.h1 = hm.h1.assign(atr=1.0)
    hm.features = hm.features.assign(atr=1.0)
    return hm


def inject(hm: HarvestMarket, rule, rows, atr=1.0) -> None:
    """Hand-placed signals: rows of (time, direction, flat time or None)."""
    hm._signals[(rule, None)] = _signal_frame(
        [ns(t) for t, _, _ in rows],
        [d for _, d, _ in rows],
        [atr] * len(rows),
        list(range(len(rows))),
        [ns(f) if f else -1 for _, _, f in rows],
    )


def trending_d1(hm: HarvestMarket, mu: float, last_close="2024-01-08", days=120, seed=0) -> None:
    """Replace D1 with a noisy trend whose last bar closes at `last_close` 00:00 UTC."""
    rng = np.random.default_rng(seed)
    close = 100.0 * np.exp(np.cumsum(mu + rng.standard_normal(days) * 0.002))
    close_ns = ns(last_close) - np.arange(days - 1, -1, -1, dtype=np.int64) * NS_PER_DAY
    hm.d1 = pd.DataFrame({"close": close, "close_ns": close_ns})
    hm._cache.clear()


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


ANCHOR = R16Sleeve("XAUUSD_5751", "XAUUSD", "ANCHOR", None, None, priority=0)


def f15(symbol="XAUUSD", **kw) -> R16Sleeve:
    return R16Sleeve(f"{symbol}_F15", symbol, "F15", F15_RULE, kw.pop("plan", F15_PLAN), **kw)


def f01(symbol="XAUUSD", **kw) -> R16Sleeve:
    return R16Sleeve(f"{symbol}_F01", symbol, "F01", F01_RULE, F01_PLAN, priority=1, **kw)


def book(sleeves, guard=G0, **kw) -> R16Variant:
    return R16Variant("T", "T", "primary", "Live4", tuple(sleeves), guard, **kw)


def replay(v, markets, *, external=None, scen=BASE, start="2024-01-01", end="2024-01-20", **kw):
    return run_harvest_r16(
        v, markets, HARVEST_COSTS, scen, ts(start), ts(end), external=external, **kw
    )


def research(result) -> list[dict]:
    return [t for t in result.trades if t["reason"] != "EXTERNAL"]


SYNTHETIC = {
    "XAUUSD": (1800.0, 0.0004, 1), "USDJPY": (110.0, 0.0002, 2), "EURUSD": (1.10, 0.0002, 3),
    "SPXUSD": (4000.0, 0.0003, 5), "GBPUSD": (1.30, 0.00022, 7), "AUDUSD": (0.70, 0.00025, 4),
    "NSXUSD": (14000.0, 0.00035, 6), "WTIUSD": (70.0, 0.0005, 8),
}  # fmt: skip
_SHARED: dict = {}


def synthetic_markets() -> dict[str, HarvestMarket]:
    if "markets" not in _SHARED:
        _SHARED["markets"] = {
            s: prepare_harvest_market(s, synthetic_m1("2024-01-01", 170, p, v, seed))
            for s, (p, v, seed) in SYNTHETIC.items()
        }
    return _SHARED["markets"]


def synthetic_anchor() -> pd.DataFrame:
    days = pd.date_range("2024-03-01", "2024-06-14", freq="B", tz="UTC")
    rng = np.random.default_rng(9)
    return pd.DataFrame(
        {
            "entry_ns": (days + pd.Timedelta(hours=9)).as_unit("ns").asi8,
            "exit_ns": (days + pd.Timedelta(hours=11)).as_unit("ns").asi8,
            "net_usd": np.round(rng.normal(1.0, 4.0, len(days)), 2),
            "direction": 1,
            "lots": np.nan,
        }
    )


def synthetic_replay(v, policy=FIXED_MIN_LOT, scen=BASE, runner_fn=run_harvest_r16):
    return runner_fn(
        v,
        synthetic_markets(),
        HARVEST_COSTS,
        scen,
        ts("2024-04-01"),
        ts("2024-06-18"),
        external=synthetic_anchor(),
        lot_policy=policy,
    )


# --------------------------------------------------------------------------------------
# Engine parity with Round 15
# --------------------------------------------------------------------------------------


class EngineParityTests(unittest.TestCase):
    def assert_same(self, a, b):
        fa, fb = pd.DataFrame(a.trades), pd.DataFrame(b.trades)
        pd.testing.assert_frame_equal(fa, fb[list(fa.columns)])
        np.testing.assert_array_equal(a.event_ns, b.event_ns)
        np.testing.assert_array_equal(a.event_usd, b.event_usd)
        self.assertEqual((a.skips, a.flags), (b.skips, b.flags))
        self.assertEqual(harvest_metrics(a).as_dict(), harvest_metrics(b).as_dict())

    def test_r16_loop_reproduces_every_r15_variant_trade_for_trade(self):
        checked = trades = 0
        for v in build_harvest_variants():
            if v.role == "neighbor" and v.neighbors_of != "P2_Live4_G0":
                continue
            wrapped = as_r16(v)
            self.assertIsInstance(wrapped, R16Variant)
            plans = [(FIXED_MIN_LOT, BASE)]
            if v.role != "neighbor":
                plans += [(FIXED_MIN_LOT, STRESS), (COMP_STEP500_CAP8_DD12, BASE)]
                plans.append((COMP_STEP500_CAP8_DD12, STRESS))
            for policy, scen in plans:
                want = synthetic_replay(v, policy, scen, run_harvest)
                got = synthetic_replay(wrapped, policy, scen)
                self.assert_same(want, got)
                checked += 1
                trades += len(want.trades)
        self.assertEqual(checked, 18 * 4 + 8)
        self.assertGreater(trades, 5000)

    def test_r15_variants_run_on_the_r15_engine_itself(self):
        p8 = next(v for v in build_harvest_variants() if v.name == "P8_ISPos7_G0")
        self.assertNotIsInstance(p8, R16Variant)
        direct = synthetic_replay(p8, runner_fn=run_harvest)
        via = synthetic_replay(p8)
        self.assertEqual(direct.trades, via.trades)
        self.assertNotIn("risk_usd", via.trades[0])
        wrapped = synthetic_replay(as_r16(p8))
        self.assertEqual(
            set(research(wrapped)[0]) - set(research(via)[0]),
            {"risk_usd", "size_scalar", "usd_units"},
        )

    def test_as_r16_keeps_every_field_and_is_idempotent(self):
        p1 = next(v for v in build_harvest_variants() if v.name == "P1_Live4_G2")
        wrapped = as_r16(p1)
        for f in fields(HarvestVariant):
            self.assertEqual(getattr(wrapped, f.name), getattr(p1, f.name), f.name)
        self.assertIsNone(wrapped.sizing)
        self.assertIsNone(wrapped.budget)
        self.assertIs(as_r16(wrapped), wrapped)


# --------------------------------------------------------------------------------------
# Signal filters
# --------------------------------------------------------------------------------------


def tiny_market(d1_close, h1_rows=((100.0, 101.5, 99.0, 101.0),)) -> HarvestMarket:
    """D1 closes ending at 2024-03-01 00:00 UTC and hand-made H1 bars (open, high, low, close)."""
    n = len(d1_close)
    close_ns = ns("2024-03-01") - np.arange(n - 1, -1, -1, dtype=np.int64) * NS_PER_DAY
    d1 = pd.DataFrame({"close": np.asarray(d1_close, dtype=float), "close_ns": close_ns})
    h1 = pd.DataFrame(list(h1_rows), columns=["open", "high", "low", "close"])
    empty = np.zeros(0)
    return HarvestMarket(
        symbol="TEST", times=np.zeros(0, np.int64), open=empty, high=empty, low=empty,
        close=empty, features=pd.DataFrame(), h1=h1, d1=d1,
    )  # fmt: skip


def signals(directions, bar_i=None, when="2024-03-01 12:00") -> pd.DataFrame:
    n = len(directions)
    return _signal_frame([ns(when)] * n, directions, [1.0] * n, bar_i or [0] * n)


def from_changes(changes, start=100.0) -> np.ndarray:
    return start + np.concatenate([[0.0], np.cumsum(changes)])


class DriftQualityTests(unittest.TestCase):
    def test_stacked_emas_gate_each_direction(self):
        up = tiny_market(np.linspace(100.0, 160.0, 120))
        down = tiny_market(np.linspace(160.0, 100.0, 120), [(101.0, 101.5, 99.0, 100.0)])
        quality = DriftQuality()
        self.assertEqual(quality.mask(up, signals([1, -1]), F15_RULE).tolist(), [True, False])
        self.assertEqual(quality.mask(down, signals([1, -1]), F15_RULE).tolist(), [False, True])

    def test_fading_trend_is_rejected_while_the_r15_rule_still_fires(self):
        close = np.concatenate([np.linspace(100.0, 160.0, 110), np.linspace(159.0, 150.0, 10)])
        hm = tiny_market(close)
        ema = {n: hm.d1.close.ewm(span=n, adjust=False, min_periods=n).mean().iat[-1]
               for n in (10, 20, 50)}  # fmt: skip
        self.assertGreater(ema[20], ema[50])  # Round-15 F15 still calls this an uptrend
        self.assertLess(ema[10], ema[20])
        self.assertEqual(DriftQuality().mask(hm, signals([1]), F15_RULE).tolist(), [False])

    def test_body_threshold_is_inclusive_and_rejects_doji_bars(self):
        rows = [
            (100.0, 101.5, 99.0, 101.0),  # body 1.0 of range 2.5 = 0.40
            (100.0, 102.0, 99.5, 100.5),  # 0.20
            (100.0, 100.0, 100.0, 100.0),  # no range
            (100.0, 101.0, 100.0, 101.0),  # 1.00
        ]
        hm = tiny_market(np.linspace(100.0, 160.0, 120), rows)
        np.testing.assert_allclose(body_ratio(hm.h1, np.arange(3)), [0.4, 0.2, np.nan])
        table = signals([1, 1, 1, 1], bar_i=[0, 1, 2, 3])
        self.assertEqual(
            DriftQuality().mask(hm, table, F15_RULE).tolist(), [True, False, False, True]
        )
        strict = DriftQuality(min_body=0.48)
        self.assertEqual(strict.mask(hm, table, F15_RULE).tolist(), [False, False, False, True])

    def test_signal_before_the_first_closed_day_is_rejected(self):
        hm = tiny_market(np.linspace(100.0, 160.0, 120))
        early = signals([1], when="2023-10-01 12:00")
        self.assertEqual(DriftQuality().mask(hm, early, F15_RULE).tolist(), [False])

    def test_validation(self):
        for bad in ({"ema_confirm": 1}, {"min_body": 0.0}, {"min_body": 1.01}):
            with self.assertRaises(ValueError):
                DriftQuality(**bad)
        hm = tiny_market(np.linspace(100.0, 160.0, 120))
        with self.assertRaises(ValueError):
            DriftQuality(ema_confirm=20).mask(hm, signals([1]), F15_RULE)
        with self.assertRaises(ValueError):
            DriftQuality().mask(hm, signals([1]), F01_RULE)


class RegimeRouteTests(unittest.TestCase):
    def er_now(self, changes, days=20) -> float:
        d1 = tiny_market(from_changes(changes)).d1
        return float(efficiency_ratio(d1, days)[-1])

    def routes(self, changes, route=W4_ROUTE):
        hm = tiny_market(from_changes(changes))
        table = signals([1])
        return (
            bool(route.mask(hm, table, F01_RULE)[0]),
            bool(replace(route, trend=False).mask(hm, table, F15_RULE)[0]),
        )

    def test_efficiency_ratio_is_net_move_over_path(self):
        self.assertEqual(self.er_now([1.0] * 30), 1.0)
        self.assertEqual(self.er_now([-0.5] * 30), 1.0)
        self.assertEqual(self.er_now([1.0, -1.0] * 15), 0.0)
        mixed = [2.5] * 5 + [-1.5] * 5 + [0.0] * 10  # net 5 over a path of 20
        self.assertEqual(self.er_now(mixed), 0.25)
        d1 = tiny_market(from_changes([1.0] * 30)).d1
        self.assertTrue(np.isnan(efficiency_ratio(d1, 20)[:20]).all())
        self.assertTrue(np.isfinite(efficiency_ratio(d1, 20)[20:]).all())

    def test_route_sends_trend_to_f01_and_range_to_f15(self):
        self.assertEqual(self.routes([1.0] * 30), (True, False))
        self.assertEqual(self.routes([1.0, -1.0] * 15), (False, True))
        boundary = [2.5] * 5 + [-1.5] * 5 + [0.0] * 10
        self.assertEqual(self.routes(boundary), (True, False))  # ER == er_min counts as trend
        self.assertEqual(self.routes(boundary, replace(W4_ROUTE, er_min=0.3)), (False, True))

    def test_unknown_er_keeps_nothing_on_either_side(self):
        self.assertEqual(self.routes([1.0] * 12), (False, False))  # warmup
        self.assertEqual(self.routes([0.0] * 30), (False, False))  # flat path

    def test_only_closed_days_are_read(self):
        hm = tiny_market(from_changes([1.0, -1.0] * 15 + [1.0] * 20))
        day = "2024-02-10 12:00"  # 20 closed days before the trend leg ends
        early = signals([1], when=day)
        self.assertEqual(W4_ROUTE.mask(hm, early, F01_RULE).tolist(), [False])
        self.assertEqual(W4_ROUTE.mask(hm, signals([1]), F01_RULE).tolist(), [True])

    def test_validation(self):
        for bad in ({"er_days": 1}, {"er_min": 0.0}, {"er_min": 1.0}):
            with self.assertRaises(ValueError):
                RegimeRoute(**bad)


class BlackoutTests(unittest.TestCase):
    def allowed(self, blackout, *times) -> list[bool]:
        table = _signal_frame([ns(t) for t in times], [1] * len(times), [1.0] * len(times),
                              list(range(len(times))))  # fmt: skip
        return blackout.mask(None, table, F01_RULE).tolist()

    def test_week_opens_monday_0800_and_closes_24h_before_friday_rollover(self):
        got = self.allowed(
            W3_BLACKOUT,
            "2024-01-07 23:00",  # Sunday
            "2024-01-08 04:00",
            "2024-01-08 07:59",
            "2024-01-08 08:00",
            "2024-01-10 12:00",
            "2024-01-11 20:00",
            "2024-01-11 20:59",
            "2024-01-11 21:00",
            "2024-01-12 00:00",
            "2024-01-12 16:00",
            "2024-01-13 00:00",  # Saturday
        )
        want = [False, False, False, True, True, True, True, False, False, False, False]
        self.assertEqual(got, want)

    def test_neighbors_move_the_cutoff_on_the_h4_grid(self):
        grid = ("2024-01-11 16:00", "2024-01-11 20:00", "2024-01-12 00:00", "2024-01-12 04:00")
        self.assertEqual(self.allowed(W3_BLACKOUT, *grid), [True, True, False, False])
        short = replace(W3_BLACKOUT, carry_h=19.2)
        self.assertEqual(self.allowed(short, *grid), [True, True, True, False])
        long = replace(W3_BLACKOUT, carry_h=28.8)
        self.assertEqual(self.allowed(long, *grid), [True, False, False, False])

    def test_validation(self):
        for bad in ({"carry_h": 0.0}, {"reopen_h": -1.0}, {"carry_h": 110.0, "reopen_h": 8.0}):
            with self.assertRaises(ValueError):
                TurnOfWeekBlackout(**bad)


class FilterPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.markets = synthetic_markets()
        cls.variants = {v.name: v for v in build_r16_challengers(use_5751=False)}

    def tables(self, name, markets=None):
        v = self.variants[name]
        return v, variant_tables_r16(v, markets or self.markets, None)

    def test_filtered_tables_are_subsets_of_the_round_15_signals(self):
        p8 = next(v for v in build_harvest_variants(use_5751=False) if v.name == "P8_ISPos7_G0")
        base = dict(zip([s.name for s in p8.sleeves], variant_tables_r16(p8, self.markets, None)))
        dropped = {}
        for name in ("W2_MULTI_HORIZON_DRIFT_CONFIRM", "W3_WEEKDAY_AND_CORR_BUDGET",
                     "W4_REGIME_SWITCH_TREND_DRIFT", "W4x_REGIME_EXCLUSIVE_ROUTER",
                     "W5_COMBINED_HARVEST_CHAMPION"):  # fmt: skip
            v, tables = self.tables(name)
            for sleeve, table in zip(v.sleeves, tables):
                keys = set(zip(table.time_ns, table.direction))
                full = base[sleeve.name]
                self.assertTrue(keys <= set(zip(full.time_ns, full.direction)), sleeve.name)
                dropped[(name, sleeve.family)] = dropped.get((name, sleeve.family), 0) + (
                    len(full) - len(table)
                )
        self.assertGreater(dropped[("W2_MULTI_HORIZON_DRIFT_CONFIRM", "F15")], 0)
        self.assertEqual(dropped[("W2_MULTI_HORIZON_DRIFT_CONFIRM", "F01")], 0)
        self.assertEqual(dropped[("W3_WEEKDAY_AND_CORR_BUDGET", "F15")], 0)
        self.assertGreater(dropped[("W3_WEEKDAY_AND_CORR_BUDGET", "F01")], 0)
        self.assertEqual(dropped[("W4_REGIME_SWITCH_TREND_DRIFT", "F15")], 0)
        self.assertGreater(dropped[("W4x_REGIME_EXCLUSIVE_ROUTER", "F15")], 0)

    def test_w2_signals_pass_an_independent_recomputation(self):
        v, tables = self.tables("W2_MULTI_HORIZON_DRIFT_CONFIRM_Live4")
        seen = 0
        for sleeve, table in zip(v.sleeves, tables):
            if sleeve.family != "F15":
                continue
            hm = self.markets[sleeve.symbol]
            h1 = hm.h1.set_index("close_ns")
            for when, direction in zip(table.time_ns, table.direction):
                closed = hm.d1[hm.d1.close_ns <= when].close
                ema10 = closed.ewm(span=10, adjust=False, min_periods=10).mean().iat[-1]
                ema20 = closed.ewm(span=20, adjust=False, min_periods=20).mean().iat[-1]
                self.assertGreater(direction * (ema10 - ema20), 0.0)
                bar = h1.loc[when]
                self.assertGreaterEqual(abs(bar.close - bar.open) / (bar.high - bar.low), 0.40)
                seen += 1
        self.assertGreater(seen, 20)

    def test_w4_routes_by_an_independently_computed_efficiency_ratio(self):
        def er(hm, when):
            closed = hm.d1[hm.d1.close_ns <= when].close.to_numpy()[-21:]
            return abs(closed[-1] - closed[0]) / np.abs(np.diff(closed)).sum()

        v, tables = self.tables("W4x_REGIME_EXCLUSIVE_ROUTER")
        seen = {"F01": 0, "F15": 0}
        for sleeve, table in zip(v.sleeves, tables):
            hm = self.markets[sleeve.symbol]
            for when in table.time_ns:
                ratio = er(hm, when)
                if sleeve.family == "F01":
                    self.assertGreaterEqual(ratio, 0.25)
                else:
                    self.assertLess(ratio, 0.25)
                seen[sleeve.family] += 1
        self.assertGreater(seen["F01"], 10)
        self.assertGreater(seen["F15"], 0)

    def test_filters_and_rank_keys_are_causal_under_truncation(self):
        cut = ts("2024-05-15")
        short = {
            s: prepare_harvest_market(s, synthetic_m1("2024-01-01", 170, p, v, seed).loc[:cut])
            for s, (p, v, seed) in SYNTHETIC.items()
            if s in LIVE4
        }
        limit = ns("2024-05-14")
        for name in ("W5_COMBINED_HARVEST_CHAMPION_Live4", "W3_WEEKDAY_AND_CORR_BUDGET_Live4"):
            _, full = self.tables(name)
            _, part = self.tables(name, short)
            rows = 0
            for a, b in zip(full, part):
                a = a[a.time_ns < limit].reset_index(drop=True)
                b = b[b.time_ns < limit].reset_index(drop=True)
                pd.testing.assert_frame_equal(a, b)
                rows += len(a)
            self.assertGreater(rows, 20, name)


# --------------------------------------------------------------------------------------
# W2 intraday profit lock on H1 closes
# --------------------------------------------------------------------------------------

# Long from the 12:00 open at 2000: entry 2000.22 after half spread and slippage, so the bid
# shows profit of price - 2000.34. Stop 1.6, +1.0R lock at 2001.94, target at 2002.74.
RALLY = [("2024-01-09 12:30", "2024-01-09 13:10", 2002.2)]
SIGNAL = [("2024-01-09 12:00", 1, "2024-01-09 20:00")]


class TrailLockTests(unittest.TestCase):
    def one_trade(self, hm, plan=W2_PLAN, trail_tf="H1", signal=SIGNAL):
        inject(hm, F15_RULE, signal)
        result = replay(book([f15(plan=plan, trail_tf=trail_tf)]), {"XAUUSD": hm})
        (trade,) = result.trades
        return trade, result

    def test_view_shares_the_m1_arrays_and_swaps_only_the_trail_bars(self):
        hm = shaped_market()
        self.assertIs(trail_view(hm, "H4"), hm)
        view = trail_view(hm, "H1")
        self.assertIs(view, trail_view(hm, "H1"))
        for name in ("times", "open", "high", "low", "close"):
            self.assertIs(getattr(view, name), getattr(hm, name))
        self.assertIs(view.features, hm.h1)
        np.testing.assert_array_equal(view.h4_close_ns, hm.h1.close_ns.to_numpy())
        with self.assertRaises(ValueError):
            f15(trail_tf="M15")

    def test_lock_ratchets_to_the_h1_close_minus_0p8_atr(self):
        dip = ("2024-01-09 12:50", 2002.2, 2002.2, 2000.9, 2002.2)  # above break-even
        drop = ("2024-01-09 13:10", 2002.2, 2002.2, 2001.0, 2001.0)
        hm = shaped_market(
            levels=RALLY + [("2024-01-09 13:11", "2024-01-10 00:00", 2001.0)], bars=[dip, drop]
        )
        trade, result = self.one_trade(hm)
        # 13:00 H1 close 2002.2 is +1.86; the stop moves to +1.86 - 0.8 = +1.06 from 13:00.
        self.assertEqual(trade["reason"], "TRAIL")
        self.assertEqual(trade["exit_time"], ts("2024-01-09 13:10"))
        self.assertAlmostEqual(trade["exit"] - trade["entry"], 1.06 - 0.10)
        self.assertAlmostEqual(trade["net_usd"], 0.96)
        self.assertEqual(trade["swap_usd"], 0.0)
        self.assertFalse(trade["zero_swap_breach"])
        self.assertEqual(result.flags["zero_swap_breach"], 0)

    def test_h4_trail_and_the_round_15_plan_ride_the_same_path_to_the_flat(self):
        drop = ("2024-01-09 13:10", 2002.2, 2002.2, 2001.0, 2001.0)
        levels = RALLY + [("2024-01-09 13:11", "2024-01-10 00:00", 2001.0)]
        for plan, trail_tf in ((W2_PLAN, "H4"), (F15_PLAN, "H4"), (F15_PLAN, "H1")):
            trade, _ = self.one_trade(shaped_market(levels=levels, bars=[drop]), plan, trail_tf)
            self.assertEqual(trade["reason"], "TIME", (plan, trail_tf))
            self.assertEqual(trade["exit_time"], ts("2024-01-09 20:00"))
            self.assertAlmostEqual(trade["net_usd"], 0.66 - 0.10)

    def test_stop_never_loosens_on_a_lower_h1_close(self):
        levels = RALLY + [("2024-01-09 13:00", "2024-01-10 00:00", 2001.9)]
        slip = ("2024-01-09 14:05", 2001.9, 2001.9, 2001.3, 2001.9)  # +0.96, under the +1.06 lock
        trade, _ = self.one_trade(shaped_market(levels=levels, bars=[slip]))
        self.assertEqual((trade["reason"], trade["exit_time"]), ("TRAIL", ts("2024-01-09 14:05")))
        self.assertAlmostEqual(trade["net_usd"], 0.96)

    def test_stop_ratchets_up_on_a_higher_h1_close(self):
        levels = RALLY + [("2024-01-09 13:00", "2024-01-10 00:00", 2002.6)]
        slip = ("2024-01-09 14:05", 2002.6, 2002.6, 2001.7, 2002.6)  # +1.36, under +1.46
        trade, _ = self.one_trade(shaped_market(levels=levels, bars=[slip]))
        self.assertEqual((trade["reason"], trade["exit_time"]), ("TRAIL", ts("2024-01-09 14:05")))
        self.assertAlmostEqual(trade["net_usd"], 1.46 - 0.10)

    def test_break_even_before_the_first_h1_close(self):
        fall = ("2024-01-09 12:40", 2002.2, 2002.2, 1999.9, 1999.9)
        levels = [
            ("2024-01-09 12:30", "2024-01-09 12:40", 2002.2),
            ("2024-01-09 12:41", "2024-01-10 00:00", 1999.9),
        ]
        trade, _ = self.one_trade(shaped_market(levels=levels, bars=[fall]))
        self.assertEqual((trade["reason"], trade["exit_time"]), ("BE", ts("2024-01-09 12:40")))
        self.assertAlmostEqual(trade["net_usd"], -0.10)
        plain, _ = self.one_trade(shaped_market(levels=levels, bars=[fall]), F15_PLAN)
        self.assertEqual(plain["reason"], "TIME")
        self.assertAlmostEqual(plain["net_usd"], -0.44 - 0.10)

    def test_lock_needs_plus_one_r_and_the_target_still_fills(self):
        below = [("2024-01-09 12:30", "2024-01-10 00:00", 2001.9)]  # +1.56 < +1.6
        trade, _ = self.one_trade(shaped_market(levels=below))
        self.assertEqual(trade["reason"], "TIME")
        spike = ("2024-01-09 13:30", 2002.2, 2002.8, 2002.2, 2002.2)
        trade, _ = self.one_trade(
            shaped_market(levels=[("2024-01-09 12:30", "2024-01-10 00:00", 2002.2)], bars=[spike])
        )
        self.assertEqual((trade["reason"], trade["exit_time"]), ("TP", ts("2024-01-09 13:30")))
        self.assertAlmostEqual(trade["net_usd"], 2.4)

    def test_short_side_mirrors_the_long_side(self):
        levels = [
            ("2024-01-09 12:30", "2024-01-09 13:10", 1997.8),
            ("2024-01-09 13:11", "2024-01-10 00:00", 1999.0),
        ]
        bounce = ("2024-01-09 13:10", 1997.8, 1999.0, 1997.8, 1999.0)
        signal = [("2024-01-09 12:00", -1, "2024-01-09 20:00")]
        trade, _ = self.one_trade(shaped_market(levels=levels, bars=[bounce]), signal=signal)
        self.assertEqual((trade["reason"], trade["exit_time"]), ("TRAIL", ts("2024-01-09 13:10")))
        self.assertAlmostEqual(trade["net_usd"], 0.96)

    def test_w2_plan_keeps_the_round_15_stop_target_and_session(self):
        for key in ("sl_atr", "tp_atr", "max_hold_h", "partial_r"):
            self.assertEqual(getattr(W2_PLAN, key), getattr(F15_PLAN, key))
        self.assertEqual((W2_PLAN.be_r, W2_PLAN.trail_atr), (1.0, 0.8))
        self.assertIsNone(F15_PLAN.trail_atr)


# --------------------------------------------------------------------------------------
# W3 USD-factor budget
# --------------------------------------------------------------------------------------

FX_PRICES = {"USDJPY": 150.0, "EURUSD": 1.10, "GBPUSD": 1.30, "AUDUSD": 0.70}
NOON = "2024-01-09 12:00"
FLAT = "2024-01-09 20:00"


class UsdBudgetTests(unittest.TestCase):
    def markets(self, signals_by_symbol):
        out = {}
        for symbol, rows in signals_by_symbol.items():
            price = FX_PRICES.get(symbol, 2000.0)
            hm = shaped_market(symbol, price)
            inject(hm, F15_RULE, rows, atr=price * 0.001)
            out[symbol] = hm
        return out

    def run_book(self, signals_by_symbol, order=None, budget=W3_BUDGET, prepare=None, **kw):
        markets = self.markets(signals_by_symbol)
        if prepare:
            prepare(markets)
        sleeves = [f15(s) for s in (order or signals_by_symbol)]
        return replay(book(sleeves, budget=budget), markets, **kw)

    def test_usd_side_by_symbol(self):
        sides = {s: usd_side(c) for s, c in HARVEST_COSTS.items()}
        self.assertEqual(
            sides,
            {"XAUUSD": 0, "USDJPY": 1, "EURUSD": -1, "SPXUSD": 0, "GBPUSD": -1, "AUDUSD": -1,
             "NSXUSD": 0, "WTIUSD": 0},
        )  # fmt: skip
        self.assertEqual(usd_side(replace(HARVEST_COSTS["EURUSD"], symbol="EURGBP")), 0)

    def test_allows_is_a_cap_on_net_units(self):
        budget = UsdFactorBudget()
        self.assertTrue(budget.allows(0, 1) and budget.allows(0, -1))
        self.assertFalse(budget.allows(1, 1) or budget.allows(-1, -1))
        self.assertTrue(budget.allows(1, -1) and budget.allows(-1, 1))
        self.assertTrue(budget.allows(1, 0) and budget.allows(-3, 0))
        self.assertTrue(UsdFactorBudget(max_net=2).allows(1, 1))
        self.assertFalse(UsdFactorBudget(max_net=2).allows(2, 1))

    def test_second_same_side_usd_trade_is_refused(self):
        long_usd = {"USDJPY": [(NOON, 1, FLAT)], "EURUSD": [(NOON, -1, FLAT)]}
        result = self.run_book(long_usd)
        self.assertEqual([t["symbol"] for t in result.trades], ["USDJPY"])
        self.assertEqual(result.skips, {"usd_budget": 1})
        self.assertEqual(result.trades[0]["usd_units"], 1)
        free = self.run_book(long_usd, budget=None)
        self.assertEqual(len(free.trades), 2)
        self.assertEqual(free.skips, {})
        self.assertEqual({t["usd_units"] for t in free.trades}, {0})

    def test_short_usd_side_is_capped_the_same_way(self):
        short_usd = {
            "EURUSD": [(NOON, 1, FLAT)], "GBPUSD": [(NOON, 1, FLAT)], "AUDUSD": [(NOON, 1, FLAT)],
        }  # fmt: skip
        result = self.run_book(short_usd)
        self.assertEqual([t["symbol"] for t in result.trades], ["EURUSD"])
        self.assertEqual(result.skips, {"usd_budget": 2})
        self.assertEqual(result.trades[0]["usd_units"], -1)

    def test_offsetting_trade_is_allowed_and_frees_the_side(self):
        mixed = {
            "USDJPY": [(NOON, 1, FLAT)],  # +1
            "EURUSD": [(NOON, 1, FLAT)],  # -1, net 0
            "GBPUSD": [(NOON, 1, FLAT)],  # -1, net -1
            "AUDUSD": [(NOON, 1, FLAT)],  # -1, would be -2
        }
        result = self.run_book(mixed)
        self.assertEqual([t["symbol"] for t in result.trades], ["USDJPY", "EURUSD", "GBPUSD"])
        self.assertEqual(result.skips, {"usd_budget": 1})

    def test_metals_and_indices_are_never_refused(self):
        rows = {s: [(NOON, 1, FLAT)] for s in ("USDJPY", "XAUUSD", "SPXUSD", "NSXUSD", "WTIUSD")}
        rows["EURUSD"] = [(NOON, -1, FLAT)]
        result = self.run_book(rows, order=["EURUSD", "XAUUSD", "SPXUSD", "NSXUSD", "WTIUSD",
                                            "USDJPY"])  # fmt: skip
        taken = [t["symbol"] for t in result.trades]
        self.assertEqual(taken, ["EURUSD", "XAUUSD", "SPXUSD", "NSXUSD", "WTIUSD"])
        self.assertEqual(result.skips, {"usd_budget": 1})

    def test_budget_frees_when_the_position_closes(self):
        rows = {
            "USDJPY": [(NOON, 1, FLAT)],
            "EURUSD": [
                ("2024-01-09 14:00", -1, FLAT),
                ("2024-01-10 12:00", -1, "2024-01-10 20:00"),
            ],
        }
        result = self.run_book(rows)
        self.assertEqual(
            [(t["symbol"], t["entry_time"]) for t in result.trades],
            [("USDJPY", ts(NOON)), ("EURUSD", ts("2024-01-10 12:00"))],
        )
        self.assertEqual(result.skips, {"usd_budget": 1})

    def test_strongest_trend_wins_whatever_the_sleeve_order(self):
        rows = {"USDJPY": [(NOON, 1, FLAT)], "EURUSD": [(NOON, -1, FLAT)]}

        def winner(order, jpy_mu, eur_mu):
            def prepare(markets):
                trending_d1(markets["USDJPY"], jpy_mu, seed=1)
                trending_d1(markets["EURUSD"], eur_mu, seed=2)

            result = self.run_book(rows, order=order, prepare=prepare)
            self.assertEqual(result.skips, {"usd_budget": 1})
            return [t["symbol"] for t in result.trades]

        for order in (["USDJPY", "EURUSD"], ["EURUSD", "USDJPY"]):
            self.assertEqual(winner(order, 0.0005, -0.004), ["EURUSD"])
            self.assertEqual(winner(order, 0.004, -0.0005), ["USDJPY"])

    def test_rank_key_is_minus_the_absolute_vol_scaled_return(self):
        hm = shaped_market("EURUSD", 1.10)
        trending_d1(hm, -0.003, seed=4)
        table = _signal_frame([ns(NOON), ns("2023-01-01")], [1, 1], [1.0, 1.0], [0, 1])
        key = W3_BUDGET.rank_key(hm, table)
        logc = np.log(hm.d1.close.to_numpy())
        vol = pd.Series(np.diff(logc)).rolling(60).std().iat[-1]
        self.assertAlmostEqual(key[0], -abs(logc[-1] - logc[-21]) / (vol * np.sqrt(20)))
        self.assertEqual(key[1], 0.0)  # no closed day yet ranks last, never first

    def test_anchor_is_outside_the_budget(self):
        rows = {"USDJPY": [(NOON, 1, FLAT)], "EURUSD": [(NOON, -1, FLAT)]}
        markets = self.markets(rows)
        markets["XAUUSD"] = shaped_market()
        anchors = anchor_trades([("2024-01-09 11:00", "2024-01-09 15:00", 3.0),
                                 ("2024-01-09 12:00", "2024-01-09 13:00", 2.0)])  # fmt: skip
        v = book([ANCHOR, f15("USDJPY"), f15("EURUSD")], budget=W3_BUDGET)
        result = replay(v, markets, external=anchors)
        self.assertEqual(sum(t["reason"] == "EXTERNAL" for t in result.trades), 2)
        self.assertEqual(result.skips, {"usd_budget": 1})
        self.assertEqual({t.get("usd_units", 0) for t in result.trades}, {0, 1})
        self.assertEqual([t["symbol"] for t in research(result)], ["USDJPY"])

    def test_synthetic_book_never_holds_more_than_one_net_usd_unit(self):
        v = next(v for v in build_r16_challengers() if v.name == "W3_WEEKDAY_AND_CORR_BUDGET")
        result = synthetic_replay(v)
        trades = [t for t in research(result) if t["usd_units"]]
        self.assertGreater(len(trades), 30)
        self.assertGreater(result.skips.get("usd_budget", 0), 0)
        for i, trade in enumerate(trades):
            held = sum(t["usd_units"] for t in trades[:i] if t["exit_time"] >= trade["entry_time"])
            self.assertLessEqual(abs(held + trade["usd_units"]), 1)
        free = [t for t in research(result) if not t["usd_units"]]
        self.assertTrue({t["symbol"] for t in free} <= {"XAUUSD", "SPXUSD", "NSXUSD", "WTIUSD"})

    def test_validation(self):
        for bad in ({"max_net": 0}, {"rank_days": 1}, {"rank_vol_days": 4}):
            with self.assertRaises(ValueError):
                UsdFactorBudget(**bad)


# --------------------------------------------------------------------------------------
# W1 fractional-Kelly volatility-target sizing
# --------------------------------------------------------------------------------------

EUR = HARVEST_COSTS["EURUSD"]


class SizingTests(unittest.TestCase):
    def test_cushion_scalar_is_linear_in_drawdown(self):
        k = W1_SIZING
        self.assertEqual((k.risk_frac, k.dd_budget, k.max_units), (0.015, 0.25, 8.0))
        self.assertEqual(k.scalar(400, 400, 400, False), 1.0)
        self.assertAlmostEqual(k.scalar(350, 400, 400, False), 0.5)
        self.assertAlmostEqual(k.scalar(380, 400, 400, False), 0.8)
        self.assertEqual(k.scalar(300, 400, 400, False), 0.0)
        self.assertEqual(k.scalar(100, 400, 400, False), 0.0)
        self.assertEqual(k.scalar(900, 900, 400, False), 1.0)  # fresh high restores full size
        # Fixed lots: drawdown against the 400 base. Compounding: against the running peak.
        self.assertAlmostEqual(k.scalar(1900, 2000, 400, False), 0.0)
        self.assertAlmostEqual(k.scalar(1900, 2000, 400, True), 0.8)
        self.assertEqual(k.scalar(0, 0, 0, True), 0.0)

    def test_lots_target_equal_stop_risk_and_floor_to_the_lot_step(self):
        k = W1_SIZING
        # 6 USD budget over 164 USD of stop risk per lot.
        self.assertEqual(k.size(EUR, FIXED_MIN_LOT, 400, 400, 400, 164.0), (0.03, 1.0, ""))
        self.assertEqual(k.size(EUR, FIXED_MIN_LOT, 350, 400, 400, 164.0), (0.01, 0.5, ""))
        self.assertEqual(k.size(EUR, FIXED_MIN_LOT, 400, 400, 400, 300.0), (0.02, 1.0, ""))
        for risk_per_lot in (90.0, 120.0, 164.0, 240.0, 410.0, 590.0):
            lots, _, bound = k.size(EUR, FIXED_MIN_LOT, 400, 400, 400, risk_per_lot)
            self.assertEqual(bound, "")
            self.assertLessEqual(lots * risk_per_lot, 6.0 + 1e-9)
            self.assertGreater((lots + EUR.lot_step) * risk_per_lot, 6.0)

    def test_min_lot_floor_and_unit_cap(self):
        k = W1_SIZING
        xau, spx = HARVEST_COSTS["XAUUSD"], HARVEST_COSTS["SPXUSD"]
        self.assertEqual(k.size(xau, FIXED_MIN_LOT, 400, 400, 400, 810.0), (0.01, 1.0, "floor"))
        self.assertEqual(k.size(EUR, FIXED_MIN_LOT, 300, 400, 400, 164.0), (0.01, 0.0, "floor"))
        self.assertEqual(k.size(EUR, FIXED_MIN_LOT, 400, 400, 400, 5.6), (0.08, 1.0, "cap"))
        self.assertEqual(k.size(spx, FIXED_MIN_LOT, 400, 400, 400, 16.2), (0.37, 1.0, ""))
        self.assertEqual(k.size(spx, FIXED_MIN_LOT, 400, 400, 400, 60.0), (0.14, 1.0, "floor"))
        self.assertEqual(k.size(spx, FIXED_MIN_LOT, 400, 400, 400, 1.0), (1.12, 1.0, "cap"))

    def test_budget_follows_the_compounding_ladder_and_its_throttle(self):
        k, comp = W1_SIZING, COMP_STEP500_CAP8_DD12
        self.assertEqual(k.size(EUR, comp, 1100, 1100, 400, 164.0), (0.07, 1.0, ""))
        lots, scalar, bound = k.size(EUR, comp, 990, 1100, 400, 164.0)  # 10% under the peak
        self.assertEqual((lots, bound), (0.02, ""))
        self.assertAlmostEqual(scalar, 0.6)
        # 12% under the peak: the policy halves its multiplier before the overlay applies.
        lots, scalar, _ = k.size(EUR, comp, 4400, 5000, 400, 164.0)
        self.assertAlmostEqual(scalar, 0.52)
        self.assertEqual(lots, 0.07)  # 6 x 4 x 0.52 = 12.48 USD
        self.assertEqual(k.size(EUR, comp, 5000, 5000, 400, 5.6), (0.64, 1.0, "cap"))

    def trade_with(self, anchors, policy=FIXED_MIN_LOT, atr=0.001, symbol="EURUSD", **kw):
        hm = shaped_market(symbol, {"EURUSD": 1.10, "XAUUSD": 2000.0}[symbol])
        inject(hm, F15_RULE, [("2024-01-16 12:00", 1, "2024-01-16 20:00")], atr=atr)
        v = book([ANCHOR, f15(symbol)], sizing=kw.pop("sizing", W1_SIZING))
        result = replay(v, {symbol: hm}, external=anchor_trades(anchors), lot_policy=policy, **kw)
        (trade,) = research(result)
        return trade, result

    def test_engine_sizes_down_in_drawdown_and_back_up_at_a_new_high(self):
        calm, result = self.trade_with([("2024-01-08 01:00", "2024-01-08 02:00", 0.0)])
        self.assertEqual((calm["lots"], calm["size_scalar"]), (0.03, 1.0))
        self.assertAlmostEqual(calm["risk_usd"], 0.00164 * 0.03 * 100_000)
        self.assertEqual((result.flags["size_floor"], result.flags["size_cap"]), (0, 0))
        hit, _ = self.trade_with([("2024-01-08 01:00", "2024-01-08 02:00", -50.0)])
        self.assertEqual((hit["lots"], hit["size_scalar"]), (0.01, 0.5))
        deep, result = self.trade_with([("2024-01-08 01:00", "2024-01-08 02:00", -100.0)])
        self.assertEqual((deep["lots"], deep["size_scalar"]), (0.01, 0.0))
        self.assertEqual(result.flags["size_floor"], 1)
        recovered, _ = self.trade_with(
            [("2024-01-08 01:00", "2024-01-08 02:00", -50.0),
             ("2024-01-09 01:00", "2024-01-09 02:00", 60.0)]
        )  # fmt: skip
        self.assertEqual((recovered["lots"], recovered["size_scalar"]), (0.03, 1.0))

    def test_engine_respects_the_min_lot_floor_and_the_cap(self):
        wide, result = self.trade_with([], symbol="XAUUSD", atr=5.0)
        self.assertEqual(wide["lots"], 0.01)
        self.assertEqual(result.flags["size_floor"], 1)
        self.assertGreater(wide["risk_usd"], 6.0)
        tight, result = self.trade_with([], atr=0.00001)
        self.assertEqual(tight["lots"], 0.08)
        self.assertEqual(result.flags["size_cap"], 1)

    def test_engine_scales_the_budget_with_the_compounding_multiplier(self):
        anchors = [("2024-01-08 01:00", "2024-01-08 02:00", 700.0)]
        comp, _ = self.trade_with(anchors, COMP_STEP500_CAP8_DD12)
        fixed, _ = self.trade_with(anchors, FIXED_MIN_LOT)
        self.assertEqual((comp["lots"], comp["lot_mult"]), (0.07, 2.0))
        self.assertEqual((fixed["lots"], fixed["lot_mult"]), (0.03, 1.0))
        plain, result = self.trade_with(anchors, COMP_STEP500_CAP8_DD12, sizing=None)
        self.assertEqual(plain["lots"], 0.02)
        self.assertNotIn("size_floor", result.flags)

    def test_synthetic_book_keeps_exness_lot_rules(self):
        v = next(v for v in build_r16_challengers() if v.name == PRIMARIES[0])
        for policy in (FIXED_MIN_LOT, COMP_STEP500_CAP8_DD12):
            result = synthetic_replay(v, policy)
            trades = research(result)
            self.assertGreater(len(trades), 100)
            for t in trades:
                cost = HARVEST_COSTS[t["symbol"]]
                self.assertGreaterEqual(t["lots"], cost.lot_min)
                steps = t["lots"] / cost.lot_step
                self.assertAlmostEqual(steps, round(steps), 6)
                self.assertTrue(0.0 <= t["size_scalar"] <= 1.0)
            self.assertEqual(result.flags["zero_swap_breach"], 0)

    def test_validation(self):
        for bad in ({"risk_frac": 0.0}, {"risk_frac": 0.11}, {"dd_budget": 0.0},
                    {"dd_budget": 1.0}, {"max_units": 0.5}):  # fmt: skip
            with self.assertRaises(ValueError):
                KellyVolTarget(**bad)


# --------------------------------------------------------------------------------------
# W5 book guard
# --------------------------------------------------------------------------------------


class BookGuardTests(unittest.TestCase):
    def setUp(self):
        self.hm = shaped_market()
        inject(self.hm, F15_RULE, [("2024-01-09 12:00", 1, "2024-01-09 20:00"),
                                   ("2024-01-16 12:00", 1, "2024-01-16 20:00")])  # fmt: skip

    def run_guard(self, guard, anchors, **kw):
        v = book([ANCHOR, f15()], guard)
        result = replay(v, {"XAUUSD": self.hm}, external=anchor_trades(anchors), **kw)
        return len(research(result)), result.skips, result

    def test_band_is_the_verified_15_usd_lock_per_unit_of_book_capital(self):
        self.assertEqual(W5_BAND_PCT * 400.0, G2.weekly_lock_usd)
        self.assertEqual((W5_GUARD.book_lock_pct, W5_GUARD.book_brake_pct), (0.0375, 0.0375))
        self.assertIsNone(W5_GUARD.max_concurrent)
        self.assertTrue(W5_GUARD.protect_anchor)

    def test_weekly_stop_orders_round_15_checks_first(self):
        self.assertIsNone(weekly_stop(G0, 400, 1e9, 400))
        self.assertEqual(weekly_stop(G2, 400, 15.0, 400), "weekly_lock")
        self.assertIsNone(weekly_stop(G2, 400, 14.99, 400))
        self.assertEqual(weekly_stop(G3_SCALED, 400, 8.0, 400), "weekly_lock")
        self.assertEqual(weekly_stop(G3_SCALED, 400, -14.5, 400), "weekly_brake")
        self.assertEqual(weekly_stop(W5_GUARD, 400, 15.0, 400), "weekly_lock")
        self.assertEqual(weekly_stop(W5_GUARD, 400, -15.0, 400), "weekly_brake")
        self.assertIsNone(weekly_stop(W5_GUARD, 400, 14.99, 400))
        self.assertIsNone(weekly_stop(W5_GUARD, 400, -14.99, 400))
        self.assertIsNone(weekly_stop(W5_GUARD, 400, 29.0, 800))
        self.assertEqual(weekly_stop(W5_GUARD, 400, 30.0, 800), "weekly_lock")
        lock_only = BookGuard("lock", book_lock_pct=0.0375)
        self.assertIsNone(weekly_stop(lock_only, 400, -1e9, 400))

    def test_lock_and_brake_skip_research_and_reset_each_week(self):
        up = [("2024-01-08 01:00", "2024-01-08 02:00", 16.0),
              ("2024-01-10 01:00", "2024-01-10 02:00", 5.0)]  # fmt: skip
        count, skips, result = self.run_guard(W5_GUARD, up)
        self.assertEqual((count, skips), (1, {"weekly_lock": 1}))
        self.assertEqual(research(result)[0]["entry_time"], ts("2024-01-16 12:00"))
        self.assertEqual(sum(t["reason"] == "EXTERNAL" for t in result.trades), 2)
        down = [("2024-01-08 01:00", "2024-01-08 02:00", -16.0)]
        self.assertEqual(self.run_guard(W5_GUARD, down)[:2], (1, {"weekly_brake": 1}))
        small = [("2024-01-08 01:00", "2024-01-08 02:00", 14.0)]
        self.assertEqual(self.run_guard(W5_GUARD, small)[:2], (2, {}))
        self.assertEqual(self.run_guard(G0, up)[:2], (2, {}))

    def test_band_stays_live_when_fixed_lot_equity_outgrows_a_percent_guard(self):
        grown = [("2024-01-02 01:00", "2024-01-02 02:00", 700.0),
                 ("2024-01-08 01:00", "2024-01-08 02:00", 16.0)]  # fmt: skip
        # Week-start equity is 1100: 2% of it is 22 USD, so the Round-15 scaled lock is inert.
        self.assertEqual(self.run_guard(G3_SCALED, grown)[:2], (2, {}))
        self.assertEqual(self.run_guard(W5_GUARD, grown)[:2], (1, {"weekly_lock": 1}))

    def test_band_scales_with_the_lot_ladder_and_the_start_equity(self):
        grown = [("2024-01-02 01:00", "2024-01-02 02:00", 700.0),
                 ("2024-01-08 01:00", "2024-01-08 02:00", 16.0)]  # fmt: skip
        comp = {"lot_policy": COMP_STEP500_CAP8_DD12}
        self.assertEqual(self.run_guard(W5_GUARD, grown, **comp)[:2], (2, {}))  # band 30 USD
        more = [grown[0], ("2024-01-08 01:00", "2024-01-08 02:00", 31.0)]
        self.assertEqual(self.run_guard(W5_GUARD, more, **comp)[:2], (1, {"weekly_lock": 1}))
        week = [("2024-01-08 01:00", "2024-01-08 02:00", 16.0)]
        self.assertEqual(self.run_guard(W5_GUARD, week, start_equity=1000.0)[:2], (2, {}))

    def test_validation(self):
        with self.assertRaises(ValueError):
            BookGuard("bad", book_lock_pct=0.0)
        with self.assertRaises(ValueError):
            BookGuard("bad", book_brake_pct=-0.01)
        with self.assertRaises(ValueError):
            BookGuard("bad", weekly_lock_pct=0.0)


# --------------------------------------------------------------------------------------
# Preregistered catalog
# --------------------------------------------------------------------------------------


def levers(v) -> dict:
    """Every tunable number of a variant, keyed by where it lives; uniform across symbols."""
    out: dict = {}

    def add(prefix, obj):
        if obj is None:
            return
        for f in fields(obj):
            value = getattr(obj, f.name)
            if is_dataclass(value):
                add(f"{prefix}.{f.name}", value)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                key = f"{prefix}.{f.name}"
                assert out.setdefault(key, value) == value, (v.name, key)

    for s in v.sleeves:
        if s.anchor:
            continue
        for part in ("rule", "plan", "carry_plan", "gate", "xs"):
            add(f"{s.family}.{part}", getattr(s, part))
        for flt in getattr(s, "filters", ()):
            add(f"{s.family}.{type(flt).__name__}", flt)
    add("guard", v.guard)
    add("sizing", getattr(v, "sizing", None))
    add("budget", getattr(v, "budget", None))
    return out


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.variants = build_r16_variants()
        cls.by_name = {v.name: v for v in cls.variants}
        cls.w = [v for v in cls.variants if isinstance(v, R16Variant)]

    def sleeves(self, name, family):
        return [s for s in self.by_name[name].sleeves if s.family == family]

    def test_names_roles_and_universes(self):
        roles = {v.name: v.role for v in self.w if v.role != "neighbor"}
        self.assertEqual({n for n, r in roles.items() if r == "primary"}, set(PRIMARIES))
        self.assertEqual({n for n, r in roles.items() if r == "extension"}, set(EXTENSIONS))
        for name in PRIMARIES + ("W4x_REGIME_EXCLUSIVE_ROUTER",):
            self.assertEqual(self.by_name[name].universe, "ISPos7")
            self.assertEqual(self.by_name[name].symbols, tuple(sorted(ISPOS7)))
        for name in PRIMARIES:
            twin = self.by_name[f"{name}_Live4"]
            self.assertEqual((twin.universe, twin.symbols), ("Live4", tuple(sorted(LIVE4))))
            self.assertEqual(twin.family, self.by_name[name].family)
            self.assertEqual(levers(twin), levers(self.by_name[name]))
        self.assertEqual([c.name for c in CHALLENGERS if c.role == "primary"], list(PRIMARIES))
        self.assertEqual(len({v.name for v in self.variants}), len(self.variants))
        self.assertTrue(all(v.sleeves[0].anchor for v in self.w))
        self.assertTrue(all(v.guard.protect_anchor for v in self.w))

    def test_round_15_controls_and_references_are_the_round_15_objects(self):
        r15 = {v.name: v for v in build_harvest_variants()}
        controls = [v for v in self.variants if v.role == "control"]
        self.assertEqual(
            [v.name for v in controls],
            ["A0_5751_Anchor", "P2_Live4_G0", "P1_Live4_G2", "P8_ISPos7_G0", "P8_ISPos7_G2",
             "P3_Live4_Standalone"],
        )  # fmt: skip
        for v in controls:
            self.assertEqual(v, r15[v.name])
        ring = [v for v in self.variants if v.neighbors_of == "P2_Live4_G0"]
        self.assertEqual(len(ring), 8)
        self.assertTrue(all(v == r15[v.name] for v in ring))
        refs = [v for v in self.variants if v.role == REFERENCE_ROLE]
        self.assertEqual(len(refs), 12)
        for v in refs:
            self.assertTrue(v.name.startswith("V"))
            self.assertEqual(replace(v, role=r15[v.name].role), r15[v.name])
            self.assertNotIsInstance(v, R16Variant)
        bare = build_r16_variants(r15_reference=False)
        self.assertFalse([v for v in bare if v.role == REFERENCE_ROLE])
        self.assertEqual(len(bare), len(self.variants) - 12)

    def test_parameters_are_uniform_across_symbols(self):
        for v in self.w:
            levers(v)  # asserts one value per lever across every symbol
            for family in ("F15", "F01"):
                configs = {
                    (s.rule, s.plan, s.carry_plan, s.gate, s.xs, s.filters, s.trail_tf)
                    for s in v.sleeves
                    if s.family == family
                }
                self.assertEqual(len(configs), 1, (v.name, family))
            self.assertEqual({s.family for s in v.sleeves}, {"ANCHOR", "F15", "F01"})

    def test_every_neighbor_moves_one_lever_by_twenty_percent(self):
        rings: dict = {}
        for v in self.w:
            if v.role != "neighbor":
                continue
            anchor = self.by_name[v.neighbors_of]
            self.assertEqual((v.universe, v.family), (anchor.universe, anchor.family))
            self.assertEqual(
                [(s.name, s.symbol, s.family) for s in v.sleeves],
                [(s.name, s.symbol, s.family) for s in anchor.sleeves],
            )
            a, b = levers(anchor), levers(v)
            self.assertEqual(set(a), set(b))
            moved = {k.rsplit(".", 1)[1]: b[k] / a[k] for k in a if a[k] != b[k]}
            self.assertEqual(len(moved), 1, (v.name, moved))
            (ratio,) = moved.values()
            self.assertAlmostEqual(min(abs(ratio - 0.8), abs(ratio - 1.2)), 0.0, 9, v.name)
            rings.setdefault(v.neighbors_of, []).append((next(iter(moved)), round(ratio, 9)))
        self.assertEqual(set(rings), set(PRIMARIES) | set(EXTENSIONS))
        for name, ring in rings.items():
            key = "W4x" if name.startswith("W4x") else name[:2]
            self.assertEqual(len(ring), RING_SIZES[key], name)
            for lever in {k for k, _ in ring}:
                self.assertEqual(sorted(r for k, r in ring if k == lever), [0.8, 1.2], name)

    def test_ring_levers_are_the_preregistered_ones(self):
        def ring_levers(name):
            anchor = levers(self.by_name[name])
            out = set()
            for v in self.w:
                if v.neighbors_of == name:
                    out |= {k for k, val in levers(v).items() if anchor[k] != val}
            return {k.rsplit(".", 1)[1] for k in out}

        self.assertEqual(ring_levers(PRIMARIES[0]), {"risk_frac", "dd_budget"})
        self.assertEqual(
            ring_levers(PRIMARIES[1]), {"min_body", "ema_confirm", "be_r", "trail_atr"}
        )
        self.assertEqual(ring_levers(PRIMARIES[2]), {"carry_h", "rank_days"})
        self.assertEqual(ring_levers(PRIMARIES[3]), {"er_min", "er_days"})
        self.assertEqual(ring_levers("W4x_REGIME_EXCLUSIVE_ROUTER"), {"er_min", "er_days"})
        self.assertEqual(
            ring_levers(PRIMARIES[4]), {"min_body", "er_min", "book_lock_pct", "book_brake_pct"}
        )
        for name in PRIMARIES:
            self.assertEqual(ring_levers(f"{name}_Live4"), ring_levers(name))
        names = {v.name for v in self.w if v.neighbors_of == PRIMARIES[1]}
        self.assertEqual(
            names,
            {"W2n_body0p32", "W2n_body0p48", "W2n_ema8", "W2n_ema12", "W2n_lock0p8", "W2n_lock1p2",
             "W2n_trail0p64", "W2n_trail0p96"},
        )  # fmt: skip
        twin = {v.name for v in self.w if v.neighbors_of == f"{PRIMARIES[1]}_Live4"}
        self.assertEqual(twin, {f"{n}_Live4" for n in names})

    def test_challengers_match_their_design(self):
        w1 = self.by_name[PRIMARIES[0]]
        self.assertEqual((w1.sizing, w1.budget, w1.guard), (W1_SIZING, None, G0))
        w2 = self.by_name[PRIMARIES[1]]
        self.assertEqual((w2.sizing, w2.budget, w2.guard), (None, None, G0))
        for s in self.sleeves(PRIMARIES[1], "F15"):
            self.assertEqual((s.rule, s.plan, s.filters, s.trail_tf),
                             (F15_RULE, W2_PLAN, (W2_QUALITY,), "H1"))  # fmt: skip
        self.assertEqual((W2_QUALITY.ema_confirm, W2_QUALITY.min_body), (10, 0.40))
        self.assertEqual((F15_RULE.ema_fast, F15_RULE.ema_slow), (20, 50))
        self.assertEqual(F15_RULE.signal_close_hour, 12)
        w3 = self.by_name[PRIMARIES[2]]
        self.assertEqual((w3.sizing, w3.budget, w3.guard), (None, W3_BUDGET, G0))
        self.assertEqual(W3_BUDGET.max_net, 1)
        for s in self.sleeves(PRIMARIES[2], "F01"):
            self.assertEqual(s.filters, (W3_BLACKOUT,))
        w4 = self.by_name[PRIMARIES[3]]
        self.assertEqual((w4.sizing, w4.budget, w4.guard), (None, None, G0))
        self.assertEqual((W4_ROUTE.er_days, W4_ROUTE.er_min, W4_ROUTE.trend), (20, 0.25, True))
        for s in self.sleeves(PRIMARIES[3], "F01"):
            self.assertEqual(s.filters, (W4_ROUTE,))
        for s in self.sleeves("W4x_REGIME_EXCLUSIVE_ROUTER", "F15"):
            self.assertEqual(s.filters, (replace(W4_ROUTE, trend=False),))
        w5 = self.by_name[PRIMARIES[4]]
        self.assertEqual((w5.sizing, w5.budget, w5.guard), (None, W3_BUDGET, W5_GUARD))
        for s in self.sleeves(PRIMARIES[4], "F15"):
            self.assertEqual((s.plan, s.filters, s.trail_tf), (W2_PLAN, (W2_QUALITY,), "H1"))
        for s in self.sleeves(PRIMARIES[4], "F01"):
            self.assertEqual(s.filters, (W4_ROUTE,))
        # Levers a challenger does not own stay at the Round-15 control values.
        for name in (PRIMARIES[0], PRIMARIES[2], PRIMARIES[3]):
            for s in self.sleeves(name, "F15"):
                self.assertEqual((s.rule, s.plan, s.trail_tf), (F15_RULE, F15_PLAN, "H4"))
        for name in (PRIMARIES[0], PRIMARIES[2]):
            self.assertTrue(all(not s.filters for s in self.sleeves(name, "F15")))
        self.assertTrue(all(not s.filters for s in self.sleeves(PRIMARIES[3], "F15")))
        for v in self.w:
            for s in v.sleeves:
                if s.family == "F01":
                    self.assertEqual((s.rule, s.plan, s.trail_tf), (F01_RULE, F01_PLAN, "H4"))
                    self.assertIsNone(s.carry_plan)
                if not s.anchor:
                    self.assertIsNone(s.gate)
                    self.assertIsNone(s.xs)

    def test_session_sleeves_cannot_reach_a_rollover(self):
        for v in self.w:
            for s in v.sleeves:
                if s.family == "F15":
                    self.assertLessEqual(s.rule.flat_hour, EARLIEST_ROLLOVER_UTC_H)
                    self.assertLessEqual(
                        s.plan.max_hold_h, s.rule.flat_hour - s.rule.signal_close_hour
                    )

    def test_every_challenger_states_its_rationale(self):
        self.assertEqual(set(R16_RATIONALE), {c.key for c in CHALLENGERS})
        for v in self.w:
            if v.role == "neighbor":
                self.assertEqual(v.rationale, "")
            else:
                self.assertGreater(len(v.rationale), 200, v.name)
                if v.family == "W5":  # the combination names the levers it reuses
                    self.assertTrue(all(k in v.rationale for k in ("W2", "W3", "W4")))
                else:
                    self.assertRegex(v.rationale, r"\b(19|20)\d\d\b")  # cites its source

    def test_anchorless_catalog_and_fingerprint(self):
        bare = build_r16_variants(use_5751=False)
        self.assertFalse(any(s.anchor for v in bare for s in v.sleeves))
        self.assertNotIn("A0_5751_Anchor", {v.name for v in bare})
        self.assertEqual(catalog_fingerprint(self.variants), catalog_fingerprint(self.variants))
        self.assertNotEqual(catalog_fingerprint(self.variants), catalog_fingerprint(bare))
        shifted = build_r16_variants(f15_signal_hour=11)
        self.assertNotEqual(catalog_fingerprint(shifted), catalog_fingerprint(self.variants))
        w2 = next(v for v in shifted if v.name == PRIMARIES[1])
        self.assertEqual({s.rule.signal_close_hour for s in w2.sleeves if s.family == "F15"}, {11})
        edited = [
            replace(v, sizing=replace(v.sizing, risk_frac=0.02)) if v.name == PRIMARIES[0] else v
            for v in self.variants
        ]
        self.assertNotEqual(catalog_fingerprint(edited), catalog_fingerprint(self.variants))

    def test_every_symbol_has_a_cost_row(self):
        self.assertTrue({s for v in self.w for s in v.symbols} <= set(HARVEST_COSTS))


# --------------------------------------------------------------------------------------
# Whole books on synthetic data
# --------------------------------------------------------------------------------------


class SyntheticBookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.variants = {v.name: v for v in build_r16_challengers()}

    def test_every_challenger_replays_with_zero_swap_session_trades(self):
        for name in PRIMARIES + EXTENSIONS:
            for policy in (FIXED_MIN_LOT, COMP_STEP500_CAP8_DD12):
                result = synthetic_replay(self.variants[name], policy)
                self.assertGreater(len(research(result)), 20, name)
                self.assertEqual(result.flags["zero_swap_breach"], 0, name)
                self.assertEqual(result.lot_policy, policy.name)
                for t in research(result):
                    if t["family"] != "F15":
                        continue
                    self.assertTrue(t["session_flat"])
                    self.assertEqual(t["swap_usd"], 0.0)
                    self.assertEqual(t["entry_time"].date(), t["exit_time"].date())
                    self.assertLessEqual(t["exit_time"].strftime("%H:%M"), "20:00")
                metrics = harvest_metrics(result)
                self.assertEqual(metrics.zero_swap_breaches, 0)
                self.assertAlmostEqual(
                    metrics.ending_equity, 400.0 + sum(t["net_usd"] for t in result.trades)
                )

    def test_anchor_trades_are_identical_in_every_book(self):
        want = [t for t in synthetic_replay(self.variants[PRIMARIES[0]]).trades
                if t["reason"] == "EXTERNAL"]  # fmt: skip
        self.assertGreater(len(want), 40)
        for name in PRIMARIES + EXTENSIONS:
            for scen in (BASE, STRESS):
                got = [t for t in synthetic_replay(self.variants[name], scen=scen).trades
                       if t["reason"] == "EXTERNAL"]  # fmt: skip
                self.assertEqual(got, want, name)

    def test_w2_lock_produces_break_even_and_trail_exits(self):
        result = synthetic_replay(self.variants[PRIMARIES[1]])
        reasons = {t["reason"] for t in research(result) if t["family"] == "F15"}
        self.assertTrue(reasons & {"BE", "TRAIL"}, reasons)
        control = synthetic_replay(self.variants[PRIMARIES[3]])
        plain = {t["reason"] for t in research(control) if t["family"] == "F15"}
        self.assertFalse(plain & {"BE", "TRAIL"})

    def test_stress_costs_more_than_base(self):
        for name in PRIMARIES:
            base = harvest_metrics(synthetic_replay(self.variants[name]))
            stress = harvest_metrics(synthetic_replay(self.variants[name], scen=STRESS))
            self.assertGreater(stress.cost_usd, base.cost_usd, name)

    def test_replay_is_deterministic(self):
        v = self.variants[PRIMARIES[4]]
        a, b = synthetic_replay(v), synthetic_replay(v)
        self.assertEqual(a.trades, b.trades)
        self.assertEqual((a.skips, a.flags), (b.skips, b.flags))


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

FILE_NAMES = {"SPXUSD": "US500m", "WTIUSD": "XTIUSD"}
CLI_SPLITS = [
    "--split", "holdout=2024-04-01:2024-04-29",
    "--split", "is=2024-04-29:2024-05-27",
    "--split", "oos=2024-05-27:2024-06-18",
]  # fmt: skip
OUTPUTS = ("summary.csv", "weekly_pnl.csv", "yearly.csv", "head_to_head.csv", "verdicts.json")


def write_cli_fixtures(root: Path, skip=()) -> None:
    for i, (symbol, (price, vol, seed)) in enumerate(SYNTHETIC.items()):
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
    def test_only_keeps_controls_and_the_named_variants_own_ring(self):
        catalog = build_r16_variants()
        twin = f"{PRIMARIES[1]}_Live4"
        names = {v.name for v in runner.select_variants(catalog, [twin])}
        self.assertTrue({"A0_5751_Anchor", "P2_Live4_G0", "P8_ISPos7_G0", twin} <= names)
        self.assertIn("W2n_body0p32_Live4", names)
        self.assertIn("P2n_f01_don8", names)
        self.assertNotIn("W2n_body0p32", names)
        self.assertNotIn(PRIMARIES[1], names)
        self.assertNotIn("V1_VOL_REGIME_GATE", names)
        self.assertIs(runner.select_variants(catalog, None), catalog)
        with self.assertRaises(ValueError):
            runner.select_variants(catalog, ["NOPE"])

    def test_run_plans(self):
        full = runner.run_plan("primary", compounding=True, yearly=True)
        self.assertEqual(len(full), 9)
        for role in ("control", "extension", REFERENCE_ROLE):
            self.assertEqual(runner.run_plan(role, compounding=True, yearly=True), full)
        self.assertIn(("fixed", "full", BASE.name), full)
        self.assertIn(("compound", "comp", STRESS.name), full)
        self.assertEqual(
            runner.run_plan("neighbor", compounding=True, yearly=True),
            [("fixed", "is", BASE.name), ("fixed", "oos", BASE.name)],
        )
        self.assertEqual(len(runner.run_plan(REFERENCE_ROLE, compounding=False, yearly=False)), 6)

    def test_engine_parity_rows_name_the_fields_that_differ(self):
        result = synthetic_replay(build_r16_challengers()[0])
        m = harvest_metrics(result)
        key = ("P2_Live4_G0", "fixed", "oos", BASE.name)
        (same,) = runner.engine_parity({key: m}, {key: m})
        self.assertTrue(same["identical"])
        self.assertEqual(same["fields_off"], [])
        (off,) = runner.engine_parity({key: m}, {key: replace(m, net_usd=m.net_usd + 0.01)})
        self.assertFalse(off["identical"])
        self.assertEqual(off["fields_off"], ["net_usd"])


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
        cls.common = ["--data-dir", str(cls.data), "--xau-5751-trades", str(cls.trades)]
        cls.code, cls.out = cls.run_cli(
            *cls.common, "--output", str(cls.serial), "--root-cause-log", str(cls.log), *CLI_SPLITS
        )
        cls.catalog = build_r16_variants()
        cls.judged = [v for v in cls.catalog if v.role in ("primary", "extension")]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def run_cli(*args, main=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = (main or runner.main)(list(args))
        return code, out.getvalue()

    def test_end_to_end_outputs(self):
        self.assertEqual(self.code, 0, self.out)
        for name in OUTPUTS + ("COMPLETE", "manifest.json"):
            self.assertTrue((self.serial / name).exists(), name)
        self.assertTrue(self.log.exists())
        self.assertFalse((self.serial / "ENGINE_PARITY_FAIL.json").exists())
        summary = pd.read_csv(self.serial / "summary.csv")
        self.assertEqual(set(summary.window), {"holdout", "is", "oos", "full", "comp"})
        self.assertEqual(set(summary["mode"]), {"fixed", "compound"})
        self.assertEqual(set(summary.scenario), {BASE.name, STRESS.name})
        self.assertEqual(set(summary.lot_policy), {"FixedMinLot", "Comp_Step500_Cap8_DD12"})
        self.assertEqual(set(summary.variant), {v.name for v in self.catalog})
        engines = summary.groupby("variant").engine.agg(set)
        for v in self.catalog:
            self.assertEqual(engines[v.name], {"R16" if isinstance(v, R16Variant) else "R15"})
        rows = summary.groupby("variant").size()
        for v in self.catalog:
            self.assertEqual(rows[v.name], 2 if v.role == "neighbor" else 9, v.name)
        a0 = summary[(summary.variant == "A0_5751_Anchor") & (summary.window == "is")]
        entry = pd.to_datetime(self.anchor.entry_time, utc=True)
        in_is = (entry >= ts("2024-04-29")) & (entry < ts("2024-05-27"))
        expected = self.anchor.net_usd[in_is].sum()
        self.assertAlmostEqual(a0[a0.scenario == BASE.name].net_usd.iloc[0], expected)
        self.assertAlmostEqual(a0[a0.scenario == STRESS.name].net_usd.iloc[0], expected)
        self.assertEqual(summary.zero_swap_breaches.sum(), 0)
        yearly = pd.read_csv(self.serial / "yearly.csv")
        self.assertEqual(set(yearly.window), {"full", "comp"})
        self.assertTrue(
            set(PRIMARIES) | {"P2_Live4_G0", "V1_VOL_REGIME_GATE"} <= set(yearly.variant)
        )
        weekly = pd.read_csv(self.serial / "weekly_pnl.csv")
        self.assertTrue(set(PRIMARIES) <= set(weekly.variant))
        trades = pd.read_csv(self.serial / "trades" / f"{PRIMARIES[0]}__fixed__oos__base.csv")
        self.assertTrue({"risk_usd", "size_scalar", "usd_units", "lots"} <= set(trades.columns))
        self.assertFalse(list((self.serial / "trades").glob("W1n_*")))

    def test_controls_and_references_match_the_round_15_runner(self):
        output = self.root / "r15"
        code, out = self.run_cli(
            *self.common, "--output", str(output), *CLI_SPLITS, main=r15_runner.main
        )
        self.assertEqual(code, 0, out)
        keys = ["variant", "mode", "window", "scenario"]
        want = pd.read_csv(output / "summary.csv").drop(columns=["role"])
        got = pd.read_csv(self.serial / "summary.csv").drop(columns=["engine", "role"])
        got = got[got.variant.isin(set(want.variant))]
        want = want[want.variant.isin(set(got.variant))]
        self.assertEqual(want.variant.nunique(), 6 + 8 + 12)
        pd.testing.assert_frame_equal(
            want.sort_values(keys).reset_index(drop=True),
            got.sort_values(keys).reset_index(drop=True),
        )

    def test_head_to_head_board(self):
        board = pd.read_csv(self.serial / "head_to_head.csv")
        full = [v for v in self.catalog if v.role != "neighbor"]
        self.assertEqual(list(board.variant), [v.name for v in full])
        self.assertEqual(len(board), 6 + 12 + 11)
        summary = pd.read_csv(self.serial / "summary.csv")
        oos = summary[(summary.window == "oos") & (summary.scenario == BASE.name)]
        oos = oos.set_index("variant")
        by = board.set_index("variant")
        for name in PRIMARIES:
            self.assertAlmostEqual(by.oos_pos_wks_pct[name], oos.pos_weeks_pct[name])
            self.assertAlmostEqual(by.oos_net_usd[name], oos.net_usd[name])
            self.assertAlmostEqual(
                by.oos_pos_wks_vs_P2_pp[name],
                oos.pos_weeks_pct[name] - oos.pos_weeks_pct["P2_Live4_G0"],
            )
            self.assertIn(by.verdict[name], VERDICTS)
            self.assertTrue(np.isfinite(by.comp_ending_equity[name]))
            self.assertEqual(by.years_total[name], 1)
        self.assertEqual(by.oos_pos_wks_vs_P2_pp["P2_Live4_G0"], 0.0)
        self.assertTrue(by.verdict[["P2_Live4_G0", "V1_VOL_REGIME_GATE"]].isna().all())
        self.assertEqual(set(by.engine[list(PRIMARIES)]), {"R16"})

    def test_verdicts_use_each_books_own_ring(self):
        verdicts = json.loads((self.serial / "verdicts.json").read_text())
        self.assertEqual([v["candidate"] for v in verdicts], [v.name for v in self.judged])
        self.assertEqual(len(verdicts), 11)
        for verdict, variant in zip(verdicts, self.judged):
            self.assertIn(verdict["verdict"], VERDICTS)
            self.assertEqual(verdict["live_promotion"], "BLOCKED")
            ring = [n.name for n in self.catalog if n.neighbors_of == variant.name]
            self.assertEqual(verdict["neighbor_names"], ring)
            self.assertEqual(verdict["neighbors"]["count"], len(ring))
            self.assertGreaterEqual(len(ring), 4)
            self.assertEqual(verdict["rationale"], variant.rationale)
            self.assertEqual(verdict["evidence"]["engine"], "R16")
            self.assertEqual(verdict["evidence"]["universe"], variant.universe)
            self.assertNotIn("NEIGHBORS_ABSENT", verdict["root_causes"])
            self.assertTrue(set(verdict["beats"]) == {"P2", "P8"})
        twin = next(v for v in verdicts if v["candidate"] == f"{PRIMARIES[2]}_Live4")
        self.assertTrue(all(n.endswith("_Live4") for n in twin["neighbor_names"]))
        self.assertIn("usd_budget", verdicts[4]["evidence"]["oos_skips"])

    def test_manifest_blocks_live_promotion_and_pins_the_catalog(self):
        manifest = json.loads((self.serial / "manifest.json").read_text())
        self.assertEqual(manifest["round_id"], "R16_weekly_harvest")
        self.assertEqual(manifest["live_promotion"], "BLOCKED")
        self.assertEqual(manifest["promotion_ceiling"], "PROMOTE_TO_SHADOW")
        self.assertFalse(manifest["live_config_touched"])
        self.assertEqual(manifest["execution_review"], "INCONCLUSIVE")
        self.assertFalse(manifest["verified_gating"])  # custom splits never gate on R10-R14
        self.assertEqual(manifest["catalog_sha256"], catalog_fingerprint(self.catalog))
        self.assertEqual(
            manifest["r15_catalog_sha256"], catalog_fingerprint(build_harvest_variants())
        )
        self.assertEqual(manifest["missing_symbols"], [])
        self.assertEqual(manifest["skipped_variants"], [])
        self.assertEqual(manifest["runs"], 29 * 9 + 68 * 2 + 6)
        self.assertEqual(manifest["control_stability"]["P2_Live4_G0"]["neighbors"], 8)
        self.assertIn("P2_Live4_G0", manifest["parity"])
        self.assertTrue(any("Unverified cost rows" in w for w in manifest["warnings"]))
        audit = manifest["data_audit"]
        self.assertTrue(audit["SPXUSD"]["files"][0].endswith("US500m_M1.pkl"))
        self.assertEqual(set(manifest["lot_policies"]), {"fixed", "compound"})
        w1 = manifest["variants"][PRIMARIES[0]]
        self.assertEqual(w1["engine"], "R16")
        self.assertEqual(w1["design"]["sizing"]["risk_frac"], 0.015)
        w5 = manifest["variants"][PRIMARIES[4]]
        self.assertEqual(w5["guard"]["book_lock_pct"], 0.0375)
        self.assertEqual(w5["design"]["usd_budget"]["max_net"], 1)
        self.assertEqual(w5["design"]["F15"]["trail_tf"], "H1")
        self.assertEqual(w5["design"]["F15"]["filters"][0]["filter"], "DriftQuality")
        self.assertEqual(w5["design"]["F01"]["filters"][0]["er_min"], 0.25)
        self.assertEqual(manifest["variants"]["P2_Live4_G0"]["engine"], "R15")

    def test_engine_parity_is_measured_on_this_data(self):
        manifest = json.loads((self.serial / "manifest.json").read_text())
        rows = manifest["engine_parity"]
        self.assertEqual(len(rows), 6)
        self.assertEqual({r["variant"] for r in rows}, {"P2_Live4_G0", "P8_ISPos7_G0"})
        self.assertEqual(
            {(r["mode"], r["window"], r["scenario"]) for r in rows}, set(runner.PARITY_RUNS)
        )
        for row in rows:
            self.assertTrue(row["identical"], row)
            self.assertEqual(row["fields_off"], [])
            self.assertEqual(row["r15_net_usd"], row["r16_net_usd"])
            self.assertGreater(row["trades"], 10)

    def test_engine_parity_failure_stops_the_run_before_any_verdict(self):
        output = self.root / "broken"

        def broken(variant):
            return replace(as_r16(variant), guard=G2)

        with mock.patch.object(runner, "as_r16", broken):
            code, out = self.run_cli(
                *self.common, "--output", str(output), "--only", f"{PRIMARIES[0]}_Live4",
                "--skip-yearly", *CLI_SPLITS,
            )  # fmt: skip
        self.assertEqual(code, 4, out)
        payload = json.loads((output / "ENGINE_PARITY_FAIL.json").read_text())
        self.assertFalse(payload["measured"])
        self.assertEqual(payload["live_promotion"], "BLOCKED")
        self.assertTrue(
            any(not r["identical"] and r["fields_off"] for r in payload["engine_parity"])
        )
        for name in OUTPUTS + ("COMPLETE", "manifest.json", "ROOT_CAUSE_LOG.md"):
            self.assertFalse((output / name).exists(), name)

    def test_root_cause_log_is_append_only(self):
        lines = self.log.with_suffix(".jsonl").read_text().splitlines()
        self.assertIn(len(lines), (11, 22))  # 22 once the parallel run has appended
        records = [json.loads(line) for line in lines[:11]]
        self.assertTrue(all(r["round_id"] == "R16_weekly_harvest" for r in records))
        self.assertEqual([r["candidate"] for r in records], [v.name for v in self.judged])
        text = self.log.read_text()
        for name in PRIMARIES:
            self.assertIn(f"R16_weekly_harvest | {name} |", text)

    def test_parallel_run_matches_serial_and_log_appends(self):
        before = self.log.read_bytes()
        output = self.root / "parallel"
        code, out = self.run_cli(
            *self.common, "--output", str(output), "--root-cause-log", str(self.log),
            "--jobs", "2", *CLI_SPLITS,
        )  # fmt: skip
        self.assertEqual(code, 0, out)
        for name in OUTPUTS:
            self.assertEqual((self.serial / name).read_text(), (output / name).read_text(), name)
        self.assertTrue(self.log.read_bytes().startswith(before))
        self.assertGreater(len(self.log.read_bytes()), len(before))
        self.assertEqual(len(self.log.with_suffix(".jsonl").read_text().splitlines()), 22)

    def test_partial_data_without_anchor_fails_closed(self):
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
        self.assertIn(PRIMARIES[0], manifest["skipped_variants"])
        self.assertIn("P8_ISPos7_G0", manifest["skipped_variants"])
        self.assertTrue(any("No --xau-5751-trades" in w for w in manifest["warnings"]))
        self.assertNotIn("A0_5751_Anchor", manifest["variants"])
        self.assertEqual({r["variant"] for r in manifest["engine_parity"]}, {"P2_Live4_G0"})
        verdicts = {v["candidate"]: v for v in json.loads((output / "verdicts.json").read_text())}
        self.assertEqual(set(verdicts), {v.name for v in self.judged})
        for name in PRIMARIES + ("W4x_REGIME_EXCLUSIVE_ROUTER",):
            self.assertEqual(verdicts[name]["verdict"], "NOT_MEASURED")
            self.assertEqual(verdicts[name]["root_causes"], ["DATA_ABSENT"])
            self.assertEqual(verdicts[name]["live_promotion"], "BLOCKED")
        for name in PRIMARIES:
            twin = verdicts[f"{name}_Live4"]
            self.assertEqual(twin["verdict"], "FAIL")  # no P8 control: cannot beat both
            self.assertIn("CONTROL_ABSENT_P8", twin["root_causes"])
            self.assertNotIn("NEIGHBORS_ABSENT", twin["root_causes"])
            self.assertGreaterEqual(twin["neighbors"]["count"], 4)
        log = (output / "ROOT_CAUSE_LOG.md").read_text()
        self.assertIn(f"{PRIMARIES[0]} | NOT_MEASURED", log)
        summary = pd.read_csv(output / "summary.csv")
        self.assertNotIn(PRIMARIES[0], set(summary.variant))
        yearly = pd.read_csv(output / "yearly.csv")
        self.assertEqual(set(yearly["mode"]), {"compound"})  # --skip-yearly drops fixed 2011+

    def test_only_and_skip_flags_narrow_the_run(self):
        output = self.root / "narrow"
        twin = f"{PRIMARIES[3]}_Live4"
        code, out = self.run_cli(
            *self.common, "--output", str(output), "--only", twin, "--skip-compounding",
            "--skip-yearly", "--skip-r15-reference", *CLI_SPLITS,
        )  # fmt: skip
        self.assertEqual(code, 0, out)
        manifest = json.loads((output / "manifest.json").read_text())
        names = set(manifest["selected_variants"])
        self.assertEqual(len(names), 3 + 8 + 1 + 4)
        self.assertFalse(any(n.startswith("V") for n in names))
        self.assertEqual(manifest["catalog_sha256"],
                         catalog_fingerprint(build_r16_variants(r15_reference=False)))  # fmt: skip
        (verdict,) = json.loads((output / "verdicts.json").read_text())
        self.assertEqual(verdict["candidate"], twin)
        # Without a compounding run a challenger cannot be shown to beat either control.
        self.assertEqual(verdict["beats"], {"P2": False, "P8": False})
        self.assertNotIn(verdict["verdict"], ("PROMOTE_TO_SHADOW", "PARTIAL_BEAT"))
        self.assertEqual(len(manifest["engine_parity"]), 4)
        self.assertFalse((output / "yearly.csv").read_text().strip())

    def test_data_absent_exit_2(self):
        empty = self.root / "empty"
        empty.mkdir()
        output = self.root / "absent-out"
        code, _ = self.run_cli("--data-dir", str(empty), "--output", str(output))
        self.assertEqual(code, 2)
        payload = json.loads((output / "DATA_ABSENT.json").read_text())
        self.assertFalse(payload["measured"])
        self.assertEqual(payload["round_id"], "R16_weekly_harvest")
        self.assertEqual(sorted(payload["missing_live4"]), sorted(LIVE4))
        self.assertEqual(payload["live_promotion"], "BLOCKED")
        self.assertFalse((output / "summary.csv").exists())
        self.assertFalse((output / "COMPLETE").exists())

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
        self.assertFalse((self.root / "x").exists())

    def test_list_data(self):
        code, out = self.run_cli(*self.common, "--output", str(self.root / "unused"), "--list-data")
        self.assertEqual(code, 0)
        self.assertIn("US500m_M1.pkl", out)
        self.assertIn('"missing": []', out)
        self.assertFalse((self.root / "unused").exists())

    def test_parser_defaults(self):
        args = runner.build_parser().parse_args(["--output", "x"])
        self.assertEqual(args.round_id, "R16_weekly_harvest")
        self.assertEqual((args.start_equity, args.f15_signal_hour, args.jobs), (400.0, 12, 1))
        self.assertFalse(args.skip_r15_reference)
        self.assertEqual(r15_runner.build_parser().parse_args(["--output", "x"]).round_id,
                         "R15_weekly_harvest")  # fmt: skip


if __name__ == "__main__":
    unittest.main()
