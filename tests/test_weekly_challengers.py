"""Weekly-income challenger suite. Synthetic M1 fixtures only; no market data download."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.loop_tune import run_weekly_challengers as runner
from scripts.research.loop_tune.weekly_challengers import (
    BASE,
    DEFAULT_COSTS,
    NS_PER_DAY,
    NS_PER_HOUR,
    R6_PLAN,
    ROOT_CAUSE_HEADER,
    STRESS,
    CostScenario,
    ExitPlan,
    Governor,
    Market,
    RevertRule,
    RootCauseRecord,
    Sizing,
    Sleeve,
    SymbolCost,
    TrendRule,
    Variant,
    WeeklyMetrics,
    adverse_swap,
    append_root_cause,
    build_variants,
    challenger_verdict,
    load_costs,
    metrics_for,
    prepare_market,
    run_portfolio,
    signal_table,
    simulate_trade,
    size_lots,
    split_bounds,
    swap_nights,
    week_key,
    weekly_metrics,
    window_weeks,
)

# Clean arithmetic: spread 0.2, slippage 0.1, 1 USD per price unit per lot, no swap.
TEST_COST = SymbolCost("TEST", 0.2, 0.1, 0.0, 0.0, 1.0, lot_min=0.01, lot_step=0.01)
TEST_COST_100 = SymbolCost("TEST", 0.2, 0.1, 0.0, 0.0, 100.0)


def ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def ns(text: str) -> int:
    return int(ts(text).as_unit("ns").value)


def make_market(rows, start="2024-01-02 00:00", symbol="TEST", h4=None) -> Market:
    """Market from explicit [open, high, low, close] M1 rows."""
    arr = np.asarray(rows, dtype=float)
    index = pd.date_range(start, periods=len(arr), freq="min", tz="UTC").as_unit("ns")
    if h4 is None:
        h4 = pd.DataFrame(
            {"close": [], "atr": [], "close_ns": np.zeros(0, np.int64)},
        )
    return Market(
        symbol=symbol,
        times=index.asi8.copy(),
        open=arr[:, 0],
        high=arr[:, 1],
        low=arr[:, 2],
        close=arr[:, 3],
        features=h4,
    )


def flat(price, n=1):
    return [[price, price, price, price] for _ in range(n)]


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


SYMBOL_FIXTURES = {
    "XAUUSD": (1800.0, 0.0004, 1),
    "USDJPY": (110.0, 0.0002, 2),
    "EURUSD": (1.10, 0.0002, 3),
    "AUDUSD": (0.70, 0.00025, 4),
    "SPXUSD": (4000.0, 0.0003, 5),
    "NSXUSD": (14000.0, 0.00035, 6),
}


class CostTests(unittest.TestCase):
    def test_swap_nights_weights_triple_and_weekend(self):
        # 2024-01-01 is a Monday.
        self.assertEqual(swap_nights(ns("2024-01-01 10:00"), ns("2024-01-01 23:00"), 2), 0)
        self.assertEqual(swap_nights(ns("2024-01-01 10:00"), ns("2024-01-02 01:00"), 2), 1)
        self.assertEqual(swap_nights(ns("2024-01-02 10:00"), ns("2024-01-04 01:00"), 2), 4)
        self.assertEqual(swap_nights(ns("2024-01-05 10:00"), ns("2024-01-08 01:00"), 2), 1)
        self.assertEqual(swap_nights(ns("2024-01-05 10:00"), ns("2024-01-08 01:00"), 4), 3)
        self.assertEqual(swap_nights(ns("2024-01-01 00:00"), ns("2024-01-08 00:00"), 2), 7)

    def test_scenarios_cannot_be_cheaper_and_stress_worsens_swap(self):
        with self.assertRaises(ValueError):
            CostScenario("cheap", spread_mult=0.9)
        self.assertAlmostEqual(STRESS.swap(-1.0), -1.3)
        self.assertAlmostEqual(STRESS.swap(1.3), 1.0)
        self.assertEqual(BASE.swap(-0.5), -0.5)

    def test_default_rows_match_operator_costs(self):
        xau = DEFAULT_COSTS["XAUUSD"]
        self.assertEqual(
            (xau.spread, xau.slippage, xau.swap_long, xau.swap_short), (0.24, 0.10, -0.4679, 0.0)
        )
        self.assertEqual(xau.triple_weekday, 2)
        jpy = DEFAULT_COSTS["USDJPY"]
        self.assertEqual((jpy.swap_long, jpy.swap_short, jpy.quote), (0.0, -0.0867, "JPY"))
        self.assertAlmostEqual(jpy.usd_per_price(125.0), 800.0)
        self.assertEqual(DEFAULT_COSTS["EURUSD"].swap_long, -0.054)
        self.assertEqual(DEFAULT_COSTS["SPXUSD"].spread, 0.48)
        self.assertEqual(DEFAULT_COSTS["NSXUSD"].slippage, 0.56)
        self.assertFalse(DEFAULT_COSTS["AUDUSD"].verified)

    def test_cost_override_file_marks_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "costs.json"
            path.write_text(json.dumps({"audusd": {"swap_long": -0.02}}))
            costs = load_costs(path)
        self.assertTrue(costs["AUDUSD"].verified)
        self.assertEqual(costs["AUDUSD"].swap_long, -0.02)
        self.assertEqual(costs["XAUUSD"], DEFAULT_COSTS["XAUUSD"])

    def test_adverse_swap_and_equity_exemption(self):
        self.assertTrue(adverse_swap(DEFAULT_COSTS["XAUUSD"], 1))
        self.assertFalse(adverse_swap(DEFAULT_COSTS["XAUUSD"], -1))
        self.assertFalse(adverse_swap(DEFAULT_COSTS["USDJPY"], 1))
        self.assertTrue(adverse_swap(DEFAULT_COSTS["USDJPY"], -1))
        self.assertTrue(adverse_swap(DEFAULT_COSTS["SPXUSD"], 1))
        self.assertFalse(adverse_swap(DEFAULT_COSTS["SPXUSD"], 1, ("SPXUSD",)))


class WeekTests(unittest.TestCase):
    def test_sunday_open_belongs_to_next_week(self):
        monday = ns("2024-01-08") // NS_PER_DAY
        self.assertEqual(week_key(ns("2024-01-07 22:00")), monday)
        self.assertEqual(week_key(ns("2024-01-12 21:59")), monday)
        self.assertEqual(week_key(ns("2024-01-13 12:00")), monday)
        self.assertEqual(week_key(ns("2024-01-14 00:00")), monday + 7)

    def test_split_week_counts_match_benchmark_calendar(self):
        self.assertEqual(len(window_weeks(*split_bounds("holdout"))), 209)
        self.assertEqual(len(window_weeks(*split_bounds("is"))), 314)
        self.assertEqual(len(window_weeks(*split_bounds("oos"))), 307)
        with self.assertRaises(ValueError):
            split_bounds("train")


class MetricsTests(unittest.TestCase):
    def test_weekly_metrics_by_hand(self):
        weeks = pd.Series([10.0, 0.0, -5.0, 0.0, 0.0, 3.0])
        m = weekly_metrics(weeks, [10.0, -5.0, 3.0], max_dd_usd=20.0, max_dd_realized_usd=8.0)
        self.assertEqual(m.weeks, 6)
        self.assertAlmostEqual(m.pos_weeks_pct, 100 * 2 / 6)
        self.assertAlmostEqual(m.neg_weeks_pct, 100 * 1 / 6)
        self.assertAlmostEqual(m.zero_weeks_pct, 50.0)
        self.assertAlmostEqual(m.active_pos_weeks_pct, 100 * 2 / 3)
        self.assertEqual(m.worst_week, -5.0)
        self.assertEqual(m.max_non_pos_streak, 4)
        self.assertAlmostEqual(m.profit_factor, 13 / 5)
        self.assertAlmostEqual(m.max_dd_pct, 5.0)
        self.assertAlmostEqual(m.max_dd_realized_pct, 2.0)
        self.assertAlmostEqual(m.net_usd, 8.0)
        expected = weeks.mean() / weeks.std(ddof=1) * np.sqrt(52)
        self.assertAlmostEqual(m.weekly_sharpe, expected)

    def test_null_pf_and_sharpe_stay_null(self):
        m = weekly_metrics(pd.Series([0.0, 0.0]), [])
        self.assertIsNone(m.profit_factor)
        self.assertIsNone(m.weekly_sharpe)
        self.assertIsNone(m.active_pos_weeks_pct)
        self.assertIsNone(m.win_rate)


class ExitEngineTests(unittest.TestCase):
    def run_trade(
        self, rows, plan, direction=1, stop=2.0, target=None, lots=1.0, cost=TEST_COST, **kw
    ):
        mkt = kw.pop("market", None) or make_market(rows)
        return simulate_trade(
            mkt, cost, BASE, entry_i=0, end_i=len(mkt.open) - 1, direction=direction,
            stop_dist=stop, plan=plan, lots=lots, target_dist=target, **kw,
        )  # fmt: skip

    def test_long_take_profit_is_limit_without_slippage(self):
        rows = flat(100.0, 2) + [[100.0, 105.0, 100.0, 104.0]] + flat(104.0, 2)
        out = self.run_trade(rows, ExitPlan(be_r=None, tp_atr=None), target=4.0)
        self.assertEqual(out.reason, "TP")
        self.assertAlmostEqual(out.entry, 100.0 + 0.1 + 0.1)
        self.assertAlmostEqual(out.final_usd, 4.0)
        self.assertEqual(out.exit_i, 2)

    def test_same_bar_collision_resolves_to_stop(self):
        rows = flat(100.0, 1) + [[100.0, 110.0, 90.0, 100.0]]
        out = self.run_trade(rows, ExitPlan(be_r=None), target=4.0)
        self.assertEqual(out.reason, "SL")
        self.assertAlmostEqual(out.final_usd, -2.0 - 0.1)

    def test_gap_through_stop_fills_at_open_minus_slippage(self):
        rows = flat(100.0, 1) + [[95.0, 95.0, 94.0, 94.5]]
        out = self.run_trade(rows, ExitPlan(be_r=None), target=10.0)
        self.assertEqual(out.reason, "SL_GAP")
        bid_open = 95.0 - 0.1
        self.assertAlmostEqual(out.exit, bid_open - 0.1)

    def test_break_even_moves_after_trigger_bar(self):
        # Entry 100.2. 1.5R = 3.0 -> bid 103.2 (mid 103.3). Then back to mid 100.0.
        rows = flat(100.0, 1) + [[100.0, 103.4, 100.0, 103.0]] + [[103.0, 103.0, 99.0, 99.5]]
        out = self.run_trade(rows, ExitPlan(be_r=1.5), target=10.0)
        self.assertEqual(out.reason, "BE")
        self.assertAlmostEqual(out.final_usd, -0.1)

    def test_partial_banks_half_then_break_even(self):
        rows = flat(100.0, 1) + [[100.0, 103.4, 100.0, 103.0]] + [[103.0, 103.0, 99.0, 99.5]]
        plan = ExitPlan(be_r=None, partial_r=1.5, partial_frac=0.5)
        out = self.run_trade(rows, plan, target=10.0, lots=0.02)
        self.assertEqual(out.partial_lots, 0.01)
        self.assertEqual(out.partial_i, 1)
        self.assertAlmostEqual(out.partial_usd, 3.0 * 0.01)
        self.assertAlmostEqual(out.final_usd, -0.1 * 0.01)
        self.assertGreater(out.net_usd, 0)

    def test_partial_blocked_at_min_lot_still_moves_to_break_even(self):
        rows = flat(100.0, 1) + [[100.0, 103.4, 100.0, 103.0]] + [[103.0, 103.0, 99.0, 99.5]]
        plan = ExitPlan(be_r=None, partial_r=1.5)
        out = self.run_trade(rows, plan, target=10.0, lots=0.01)
        self.assertTrue(out.partial_blocked)
        self.assertEqual(out.partial_lots, 0.0)
        self.assertEqual(out.reason, "BE")

    def test_trailing_stop_ratchets_from_h4_closes(self):
        start = ts("2024-01-02 00:00")
        n = 4 * 60 * 3
        mids = np.concatenate([np.linspace(100, 110, 480), np.full(240, 110.0)])
        rows = [[m, m + 0.05, m - 0.05, m] for m in mids]
        rows[-1] = [110.0, 110.0, 104.0, 104.0]
        h4_idx = pd.date_range(start, periods=3, freq="240min", tz="UTC").as_unit("ns")
        h4 = pd.DataFrame(
            {
                "close": [mids[239], mids[479], 110.0],
                "atr": [1.0, 1.0, 1.0],
                "close_ns": h4_idx.asi8 + 4 * NS_PER_HOUR,
            },
            index=h4_idx,
        )
        mkt = make_market(rows[:n], symbol="TEST", h4=h4)
        out = self.run_trade(
            None, ExitPlan(be_r=None, tp_atr=None, trail_atr=2.0), stop=5.0, market=mkt
        )
        self.assertEqual(out.reason, "TRAIL")
        # Last applied trail: bid at the 08:00 H4 close (110 - 0.1) minus 2 ATR.
        expected_stop_u = (110.0 - 0.1) - 2.0 - out.entry
        self.assertAlmostEqual(out.exit, out.entry + expected_stop_u - 0.1)
        self.assertGreater(out.net_usd, 0)

    def test_time_stop_exits_at_open_after_hold(self):
        rows = flat(100.0, 200)
        out = self.run_trade(rows, ExitPlan(be_r=None, max_hold_h=2.0), target=10.0)
        self.assertEqual(out.reason, "TIME")
        self.assertEqual(out.exit_i, 120)
        self.assertAlmostEqual(out.final_usd, -0.1 - 0.1 - 0.2)

    def test_short_take_profit_and_mid_basis(self):
        rows = flat(100.0, 1) + [[100.0, 100.0, 95.0, 96.0]]
        out = self.run_trade(rows, ExitPlan(be_r=None), direction=-1, target=4.0)
        self.assertEqual(out.reason, "TP")
        self.assertAlmostEqual(out.entry, 100.0 - 0.1 - 0.1)
        self.assertAlmostEqual(out.final_usd, 4.0)

    def test_bid_basis_charges_full_spread_on_entry(self):
        rows = flat(100.0, 2)
        out = self.run_trade(rows, ExitPlan(be_r=None), target=10.0, price_basis="bid")
        self.assertAlmostEqual(out.entry, 100.0 + 0.2 + 0.1)
        self.assertEqual(out.reason, "END_OF_WINDOW")

    def test_jpy_quote_converts_at_exit_price(self):
        jpy = SymbolCost("USDJPY", 0.012, 0.005, 0.0, -0.0867, 100_000.0, quote="JPY")
        rows = flat(110.0, 1) + [[110.0, 111.0, 110.0, 110.9]]
        out = self.run_trade(rows, ExitPlan(be_r=None), stop=0.5, target=0.5, lots=0.01, cost=jpy)
        self.assertEqual(out.reason, "TP")
        self.assertAlmostEqual(out.final_usd, 0.5 * 0.01 * 100_000.0 / out.exit)

    def test_swap_charged_with_wednesday_triple(self):
        xau = DEFAULT_COSTS["XAUUSD"]
        # Tue 2024-01-02 00:00 -> Thu 2024-01-04: Tue (1) + Wed (3) rollovers.
        rows = flat(2000.0, 2 * 1440 + 10)
        out = self.run_trade(
            rows, ExitPlan(be_r=None), stop=20.0, target=100.0, lots=0.02, cost=xau
        )
        self.assertEqual(out.reason, "END_OF_WINDOW")
        self.assertAlmostEqual(out.swap_usd, -0.4679 * 2 * 4)

    def test_chunked_scan_matches_full_scan(self):
        from scripts.research.loop_tune import weekly_challengers as wc

        mkt = prepare_market("XAUUSD", synthetic_m1("2024-01-01", 40, 1800.0, 0.0004, 21))
        plans = [
            R6_PLAN,
            ExitPlan(be_r=None, partial_r=1.5, trail_atr=2.0),
            ExitPlan(be_r=None, tp_atr=None, trail_atr=1.0),
            ExitPlan(be_r=1.0, max_hold_h=30.0),
        ]
        cost = DEFAULT_COSTS["XAUUSD"]
        starts = range(15 * 1440, 25 * 1440, 977)
        original = wc._SCAN_CHUNK
        try:
            results = {}
            for chunk in (5, 10**9):
                wc._SCAN_CHUNK = chunk
                results[chunk] = [
                    simulate_trade(
                        mkt,
                        cost,
                        BASE,
                        entry_i=i,
                        end_i=len(mkt.times) - 1,
                        direction=d,
                        stop_dist=8.0,
                        plan=p,
                        lots=0.04,
                        target_dist=20.0,
                    )  # fmt: skip
                    for i in starts
                    for d in (1, -1)
                    for p in plans
                ]
        finally:
            wc._SCAN_CHUNK = original
        reasons = set()
        for small, full in zip(results[5], results[10**9]):
            reasons.add(full.reason)
            self.assertEqual(
                (small.exit_i, small.reason, small.partial_i),
                (full.exit_i, full.reason, full.partial_i),
            )
            self.assertAlmostEqual(small.net_usd, full.net_usd)
            np.testing.assert_array_equal(small.mark_ns, full.mark_ns)
        self.assertGreaterEqual(len(reasons), 3)

    def test_revert_target_must_clear_minimum_reward(self):
        rows = flat(100.0, 5)
        out = self.run_trade(
            rows, ExitPlan(be_r=None, tp_atr=None), target_price=100.3, min_target_dist=1.0
        )
        self.assertIsNone(out)


class SizingTests(unittest.TestCase):
    def test_floor_to_step_and_min_lot_cap(self):
        sizing = Sizing(risk_pct=0.02)
        # 8 USD budget, per lot (2 + 0.1) * 100 = 210 -> 0.038 -> 0.03.
        self.assertEqual(size_lots(400.0, 2.0, TEST_COST_100, BASE, 100.0, sizing), 0.03)
        # Min lot risk 0.01 * (30.1 * 100) = 30.1 <= 40 cap -> min lot allowed.
        self.assertEqual(size_lots(400.0, 30.0, TEST_COST_100, BASE, 100.0, sizing), 0.01)
        # Min lot risk 45.1 > 40 cap -> refused.
        self.assertIsNone(size_lots(400.0, 45.0, TEST_COST_100, BASE, 100.0, sizing))
        with self.assertRaises(ValueError):
            Sizing(risk_pct=0.2)

    def test_vol_target_only_derisks(self):
        sizing = Sizing(risk_pct=0.02, vol_target=True)
        full = size_lots(10_000.0, 2.0, TEST_COST_100, BASE, 100.0, sizing, 1.0)
        half = size_lots(10_000.0, 2.0, TEST_COST_100, BASE, 100.0, sizing, 0.5)
        capped = size_lots(10_000.0, 2.0, TEST_COST_100, BASE, 100.0, sizing, 3.0)
        self.assertEqual(full, 0.95)
        self.assertEqual(half, 0.47)
        self.assertEqual(capped, full)


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m1 = synthetic_m1("2024-01-01", 160, 1800.0, 0.0004, 11)
        cls.market = prepare_market("XAUUSD", cls.m1)

    def test_trend_signals_follow_d1_direction(self):
        sig = signal_table(self.market.features, TrendRule())
        self.assertGreater(len(sig), 0)
        feats = self.market.features.set_index("close_ns")
        d1 = feats.loc[sig.time_ns.to_numpy(), "d1_trend"].to_numpy()
        self.assertTrue(np.all(d1 == sig.direction.to_numpy()))
        adx_values = feats.loc[sig.time_ns.to_numpy(), "adx"].to_numpy()
        self.assertTrue(np.all(adx_values >= 20.0))

    def test_signals_are_causal(self):
        cut = ts("2024-04-01")
        changed = self.m1.copy()
        later = changed.index >= cut
        changed.loc[later, ["open", "high", "low", "close"]] *= 1.3
        before = signal_table(self.market.features, TrendRule())
        after = signal_table(prepare_market("XAUUSD", changed).features, TrendRule())
        limit = ns("2024-04-01")
        a = before[before.time_ns <= limit].reset_index(drop=True)
        b = after[after.time_ns <= limit].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)

    def test_d1_context_uses_completed_day_only(self):
        feats = self.market.features
        midday = feats[feats.index.hour == 8].iloc[60]
        same_day = feats[
            (feats.index.normalize() == midday.name.normalize()) & (feats.index.hour == 0)
        ]
        self.assertEqual(int(midday.d1_trend), int(same_day.iloc[0].d1_trend))

    def test_revert_needs_low_d1_adx(self):
        feats = self.market.features.copy()
        feats["d1_adx"] = 50.0
        self.assertEqual(len(signal_table(feats, RevertRule())), 0)
        feats["d1_adx"] = 5.0
        sig = signal_table(feats, RevertRule())
        self.assertGreater(len(sig), 0)
        self.assertTrue(np.isfinite(sig.target_price).all())


def injected_market(symbol, start, days, price, signals: list[tuple[str, int]], atr=1.0):
    """Flat market with hand-placed signals so the governor can be tested in isolation."""
    m1 = synthetic_m1(start, days, price, 0.0, 0, weekdays_only=False)
    mkt = prepare_market(symbol, m1)
    rule = TrendRule(donchian=99)
    mkt._signals[rule] = pd.DataFrame(
        {
            "time_ns": [ns(t) for t, _ in signals],
            "direction": [d for _, d in signals],
            "atr": [atr] * len(signals),
            "target_price": [np.nan] * len(signals),
            "vol_scalar": [1.0] * len(signals),
        }
    )
    return mkt, rule


class GovernorTests(unittest.TestCase):
    def costs(self):
        return {
            "AAA": SymbolCost("AAA", 0.2, 0.1, 0.0, 0.0, 1.0, bucket="usd_fx"),
            "BBB": SymbolCost("BBB", 0.2, 0.1, 0.0, 0.0, 1.0, bucket="usd_fx"),
            "CCC": SymbolCost("CCC", 0.2, 0.1, 0.0, 0.0, 1.0, bucket="index_metal"),
        }

    def variant(self, sleeves, governor, plan=None):
        return Variant("T", "test", "primary", sleeves, governor, Sizing(risk_pct=0.02))

    def test_concurrency_and_one_per_symbol(self):
        a, rule = injected_market(
            "AAA", "2024-01-01", 10, 100.0, [("2024-01-02 04:00", 1), ("2024-01-02 08:00", 1)]
        )
        b, _ = injected_market("BBB", "2024-01-01", 10, 100.0, [("2024-01-02 06:00", 1)])
        plan = ExitPlan(be_r=None, tp_atr=None, max_hold_h=24.0)
        sleeves = (Sleeve("a", "AAA", rule, plan), Sleeve("b", "BBB", rule, plan))
        start, end = ts("2024-01-01"), ts("2024-01-09")
        free = run_portfolio(
            self.variant(sleeves, Governor()), {"AAA": a, "BBB": b}, self.costs(), BASE, start, end
        )
        self.assertEqual(len(free.trades), 2)
        self.assertEqual(free.skips["busy_symbol"], 1)
        capped = run_portfolio(
            self.variant(sleeves, Governor(max_concurrent=1)),
            {"AAA": a, "BBB": b},
            self.costs(),
            BASE,
            start,
            end,
        )
        self.assertEqual(len(capped.trades), 1)
        self.assertEqual(capped.skips["concurrency"], 1)
        buckets = run_portfolio(
            self.variant(sleeves, Governor(bucket_caps=(("usd_fx", 1),))),
            {"AAA": a, "BBB": b},
            self.costs(),
            BASE,
            start,
            end,
        )
        self.assertEqual(buckets.skips["bucket_cap"], 1)

    def test_weekly_loss_cap_resets_next_trading_week(self):
        # Each flat trade loses spread + slippage via a 1h time stop.
        times = ["2024-01-02 04:00", "2024-01-03 04:00", "2024-01-04 04:00", "2024-01-07 23:00"]
        a, rule = injected_market("AAA", "2024-01-01", 10, 100.0, [(t, 1) for t in times])
        plan = ExitPlan(be_r=None, tp_atr=None, max_hold_h=1.0)
        sleeves = (Sleeve("a", "AAA", rule, plan),)
        res = run_portfolio(
            self.variant(sleeves, Governor(max_weekly_losses=2)),
            {"AAA": a},
            self.costs(),
            BASE,
            ts("2024-01-01"),
            ts("2024-01-10"),
        )
        self.assertEqual(len(res.trades), 3)
        self.assertEqual(res.skips["weekly_losses"], 1)
        self.assertEqual(str(res.trades[-1]["entry_time"]), "2024-01-07 23:00:00+00:00")

    def test_weekly_pnl_brake_pauses_entries(self):
        times = ["2024-01-02 04:00", "2024-01-03 04:00"]
        a, rule = injected_market("AAA", "2024-01-01", 10, 100.0, [(t, 1) for t in times], atr=0.5)
        plan = ExitPlan(be_r=None, tp_atr=None, max_hold_h=1.0)
        sleeves = (Sleeve("a", "AAA", rule, plan),)
        res = run_portfolio(
            self.variant(sleeves, Governor(weekly_loss_brake_pct=0.0001)),
            {"AAA": a},
            self.costs(),
            BASE,
            ts("2024-01-01"),
            ts("2024-01-10"),
        )
        self.assertEqual(len(res.trades), 1)
        self.assertEqual(res.skips["weekly_brake"], 1)

    def test_carry_plan_applies_to_adverse_side_only(self):
        a, rule = injected_market(
            "XAUUSD",
            "2024-01-01",
            10,
            2000.0,
            [("2024-01-02 04:00", 1), ("2024-01-05 04:00", -1)],
            atr=5.0,
        )
        carry = ExitPlan(sl_atr=2.0, tp_atr=5.0, be_r=1.5, max_hold_h=2.0)
        sleeves = (Sleeve("x", "XAUUSD", rule, R6_PLAN, carry),)
        variant = Variant("T", "C2", "primary", sleeves, Governor(), Sizing(risk_pct=0.05))
        res = run_portfolio(
            variant, {"XAUUSD": a}, DEFAULT_COSTS, BASE, ts("2024-01-01"), ts("2024-01-10")
        )
        self.assertEqual([t["carry_plan"] for t in res.trades], [True, False])
        self.assertEqual(res.trades[0]["reason"], "TIME")
        self.assertEqual(res.trades[1]["reason"], "END_OF_WINDOW")

    def test_revert_sleeve_targets_band_mean_and_skips_thin_reward(self):
        m1 = synthetic_m1("2024-01-01", 10, 100.0, 0.0, 0, weekdays_only=False)
        m1.loc[m1.index >= ts("2024-01-02 06:00"), ["open", "high", "low", "close"]] = 101.0
        mkt = prepare_market("AAA", m1)
        rule = RevertRule(min_reward_r=0.25)
        mkt._signals[rule] = pd.DataFrame(
            {
                "time_ns": [ns("2024-01-02 04:00"), ns("2024-01-03 04:00")],
                "direction": [1, 1],
                "atr": [1.0, 1.0],
                "target_price": [100.8, 101.3],
                "vol_scalar": [1.0, 1.0],
            }
        )
        plan = ExitPlan(sl_atr=1.5, tp_atr=None, be_r=None, max_hold_h=24.0)
        variant = self.variant((Sleeve("a_revert", "AAA", rule, plan, priority=1),), Governor())
        res = run_portfolio(
            variant, {"AAA": mkt}, self.costs(), BASE, ts("2024-01-01"), ts("2024-01-09")
        )
        self.assertEqual(len(res.trades), 1)
        self.assertEqual(res.trades[0]["reason"], "TP_OPEN")
        self.assertAlmostEqual(res.trades[0]["exit"], 100.8)
        self.assertEqual(res.skips["target_unreachable"], 1)

    def test_external_trades_respect_governor_and_week_pnl(self):
        ext = pd.DataFrame(
            {
                "entry_ns": [
                    ns("2024-01-02 01:00"),
                    ns("2024-01-02 02:00"),
                    ns("2024-01-09 01:00"),
                ],
                "exit_ns": [ns("2024-01-02 05:00"), ns("2024-01-02 06:00"), ns("2024-01-09 05:00")],
                "net_usd": [10.0, -4.0, -6.0],
                "direction": [1, -1, 1],
            }
        )
        sleeves = (Sleeve("XAUUSD_5751", "XAUUSD", None, None),)
        variant = Variant("T", "reference", "reference", sleeves, Governor(), Sizing())
        res = run_portfolio(
            variant, {}, DEFAULT_COSTS, BASE, ts("2024-01-01"), ts("2024-01-15"), external=ext
        )
        self.assertEqual(len(res.trades), 2)
        self.assertEqual(res.skips["busy_symbol"], 1)
        weeks = res.week_pnl()
        self.assertEqual(list(weeks.round(2)), [10.0, -6.0])
        m = metrics_for(res)
        self.assertAlmostEqual(m.max_dd_pct, 100 * 6 / 400)
        self.assertAlmostEqual(m.profit_factor, 10 / 6)


class CatalogTests(unittest.TestCase):
    def test_catalog_shape(self):
        variants = {v.name: v for v in build_variants(use_5751=True)}
        primaries = [v for v in variants.values() if v.role == "primary"]
        self.assertEqual(sorted(v.family for v in primaries), ["C1", "C2", "C3", "C4"])
        for p in primaries:
            neighbors = [v for v in variants.values() if v.neighbors_of == p.name]
            self.assertGreaterEqual(len(neighbors), 2, p.name)
            self.assertTrue(p.rationale)
        self.assertTrue(variants["R6b_ref"].needs_external())
        self.assertEqual(
            variants["R6b_ref"].governor, Governor(max_concurrent=2, max_weekly_losses=2)
        )
        self.assertEqual(variants["R6a_ref"].governor, Governor())
        self.assertIn("XAUUSD", variants["C2_carry_hold48h"].symbols)
        self.assertIn("5751_ref", variants)
        c4 = variants["C4_rp_volt_brake4_corr"]
        self.assertTrue(c4.sizing.vol_target)
        self.assertEqual(dict(c4.governor.bucket_caps), {"usd_fx": 1, "index_metal": 1})
        c3 = variants["C3_trend_fxrevert_adx20"]
        self.assertEqual(
            sorted(s.symbol for s in c3.sleeves if isinstance(s.rule, RevertRule)),
            ["AUDUSD", "EURUSD", "USDJPY"],
        )
        c1 = variants["C1_partial50_1p5R_trail2atr"]
        plan = next(s.plan for s in c1.sleeves if s.plan is not None)
        self.assertEqual(
            (plan.partial_r, plan.partial_frac, plan.trail_atr, plan.tp_atr), (1.5, 0.5, 2.0, 5.0)
        )

    def test_rule_based_xau_without_5751(self):
        variants = {v.name: v for v in build_variants(use_5751=False)}
        self.assertNotIn("5751_ref", variants)
        self.assertFalse(any(v.needs_external() for v in variants.values()))
        self.assertIn("XAUUSD", variants["R6b_ref"].symbols)


def wm(**overrides) -> WeeklyMetrics:
    base = dict(
        weeks=300, pos_weeks_pct=40.0, neg_weeks_pct=40.0, zero_weeks_pct=20.0, active_pos_weeks_pct=50.0,
        worst_week=-30.0, best_week=80.0, mean_week=5.0, max_non_pos_streak=10, weekly_sharpe=1.0,
        profit_factor=1.5, max_dd_pct=15.0, max_dd_realized_pct=12.0, net_usd=1000.0, trades=400, win_rate=0.4,
    )  # fmt: skip
    base.update(overrides)
    return WeeklyMetrics(**base)


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.ref = {
            "holdout": wm(pos_weeks_pct=35.0),
            "is": wm(pos_weeks_pct=36.0),
            "oos": wm(pos_weeks_pct=42.0, max_dd_pct=17.0, max_non_pos_streak=11),
        }
        self.good = {
            "holdout": wm(pos_weeks_pct=36.0),
            "is": wm(),
            "oos": wm(pos_weeks_pct=46.0, max_dd_pct=14.0, max_non_pos_streak=8),
        }
        self.ring = [wm(), wm(), wm(net_usd=-1.0)]

    def test_beats(self):
        v = challenger_verdict("C", self.good, wm(), self.ref, self.ring)
        self.assertEqual(v["verdict"], "BEATS_R6B")
        self.assertEqual(v["root_causes"], [])

    def test_verified_numbers_are_also_required(self):
        verified = {"oos": {"pos_weeks_pct": 47.0, "max_dd_pct": 17.2, "max_non_pos_streak": 11}}
        v = challenger_verdict("C", self.good, wm(), self.ref, self.ring, verified=verified)
        self.assertEqual(v["verdict"], "ROBUST_NOT_BETTER")
        self.assertIn("NO_WEEKLY_EDGE", v["root_causes"])

    def test_holdout_and_fragility_fail_closed(self):
        bad = dict(self.good, holdout=wm(net_usd=-10.0, pos_weeks_pct=20.0))
        v = challenger_verdict("C", bad, wm(), self.ref, [wm(net_usd=-1.0), wm()])
        self.assertEqual(v["verdict"], "FAIL")
        for code in ("HOLDOUT_FAIL", "HOLDOUT_WEEKS_DECAY", "PARAMETER_FRAGILE"):
            self.assertIn(code, v["root_causes"])
        v = challenger_verdict("C", self.good, wm(), self.ref, [])
        self.assertFalse(v["checks"]["neighbor_ring"])

    def test_diagnostic_causes(self):
        diag = {
            "gross_profit_usd": 100.0,
            "swap_usd": -40.0,
            "cost_usd": 50.0,
            "signals_considered": 10,
            "minlot_skips": 5,
        }
        v = challenger_verdict(
            "C",
            dict(
                self.good,
                oos=wm(
                    pos_weeks_pct=46.0, max_dd_pct=14.0, max_non_pos_streak=8, zero_weeks_pct=40.0
                ),
            ),
            wm(),
            self.ref,
            self.ring,
            diagnostics=diag,
        )
        for code in ("SWAP_DRAG", "FRICTION_DOMINATED", "LOW_ACTIVITY", "MINLOT_GRANULARITY"):
            self.assertIn(code, v["root_causes"])


class RootCauseLogTests(unittest.TestCase):
    def record(self, name, causes=("HOLDOUT_FAIL",)):
        return RootCauseRecord(
            "2026-12-18T00:00:00Z", "R8", name, "FAIL", causes, {"holdout_net_usd": -12.5}, "Drop."
        )

    def test_append_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ROOT_CAUSE_LOG.md"
            path.write_text("# ROOT_CAUSE_LOG\n\nprior entry without newline")
            append_root_cause(path, self.record("C1"))
            first = path.read_text()
            append_root_cause(path, self.record("C2"))
            second = path.read_text()
        self.assertTrue(first.startswith("# ROOT_CAUSE_LOG\n\nprior entry without newline\n### "))
        self.assertTrue(second.startswith(first))
        self.assertIn("| R8 | C2 | FAIL", second)
        payload = [line for line in second.splitlines() if line.startswith("- record: `")][0]
        parsed = json.loads(payload[len("- record: `") : -1])
        self.assertEqual(parsed["candidate"], "C1")
        self.assertEqual(parsed["root_causes"], ["HOLDOUT_FAIL"])

    def test_new_log_gets_header_and_unknown_codes_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "ROOT_CAUSE_LOG.md"
            append_root_cause(path, self.record("C1", ()))
            self.assertTrue(path.read_text().startswith(ROOT_CAUSE_HEADER))
            self.assertIn("root_causes: NONE", path.read_text())
        with self.assertRaises(ValueError):
            self.record("C1", ("MADE_UP",))


class LoaderTests(unittest.TestCase):
    def test_generic_mt5_and_bid_ask_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "a.csv").write_text(
                "time,open,high,low,close,volume\n2024-01-02 00:00,1,2,0.5,1.5,10\n2024-01-02 00:01,1.5,2,1,1.8,3\n"
            )
            (tmp / "b.csv").write_text(
                "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\n2024.01.02\t00:00:00\t1\t2\t0.5\t1.5\t1\n"
            )
            (tmp / "c.csv").write_text(
                "timestamp,bid_open,bid_high,bid_low,bid_close,ask_open,ask_high,ask_low,ask_close\n1704153600000,1,2,0.5,1.5,1.2,2.2,0.7,1.7\n"
            )
            a = runner.read_ohlc_file(tmp / "a.csv")
            b = runner.read_ohlc_file(tmp / "b.csv")
            c = runner.read_ohlc_file(tmp / "c.csv")
            d = runner.read_ohlc_file(tmp / "a.csv", tz="Etc/GMT-2")
        self.assertEqual(len(a), 2)
        self.assertEqual(str(a.index.tz), "UTC")
        self.assertEqual(a.index[0], ts("2024-01-02 00:00"))
        self.assertEqual(b.index[0], ts("2024-01-02 00:00"))
        self.assertAlmostEqual(c.close.iloc[0], 1.6)
        self.assertEqual(c.index[0], ts("2024-01-02 00:00"))
        self.assertEqual(d.index[0], ts("2024-01-01 22:00"))

    def test_discovery_prefers_m1_and_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name in (
                "XAUUSD_M1_2015.csv",
                "XAUUSD_H1.csv",
                "XAUUSD_5751_trades.csv",
                "US500_M1.csv",
                "EURUSD/2015.csv",
                "notes.json",
            ):
                (tmp / name).parent.mkdir(parents=True, exist_ok=True)
                (tmp / name).write_text("x")
            self.assertEqual(
                [p.name for p in runner.discover_files(tmp, "XAUUSD")], ["XAUUSD_M1_2015.csv"]
            )
            self.assertEqual(
                [p.name for p in runner.discover_files(tmp, "SPXUSD")], ["US500_M1.csv"]
            )
            self.assertEqual([p.name for p in runner.discover_files(tmp, "EURUSD")], ["2015.csv"])
            self.assertEqual(runner.discover_files(tmp, "NSXUSD"), [])
            self.assertEqual(runner.discover_files(tmp / "missing", "XAUUSD"), [])

    def test_split_bid_ask_files_average(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "eurusd_bid_m1.csv").write_text(
                "time,open,high,low,close\n2024-01-02 00:00,1,2,0.5,1.5\n"
            )
            (tmp / "eurusd_ask_m1.csv").write_text(
                "time,open,high,low,close\n2024-01-02 00:00,1.2,2.2,0.7,1.7\n"
            )
            frame = runner.read_m1(runner.discover_files(tmp, "EURUSD"))
        self.assertAlmostEqual(frame.close.iloc[0], 1.6)

    def test_external_trades_profit_plus_swap(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.csv"
            path.write_text(
                "open_time,close_time,type,profit,swap,commission\n2024-01-02 01:00,2024-01-03 01:00,buy,10,-0.5,0\n2024-01-01 01:00,2024-01-01 02:00,sell,-3,0,0\n"
            )
            ext = runner.read_external_trades(path)
        self.assertEqual(list(ext.net_usd), [-3.0, 9.5])
        self.assertEqual(list(ext.direction), [-1, 1])


def write_fixture_dir(root: Path, symbols=SYMBOL_FIXTURES, days=150) -> None:
    for symbol, (price, vol, seed) in symbols.items():
        frame = synthetic_m1("2024-01-01", days, price, vol, seed)
        out = frame.reset_index().rename(columns={"index": "time"})
        out["time"] = out["time"].dt.strftime("%Y-%m-%d %H:%M")
        out.to_csv(root / f"{symbol}_M1.csv", index=False, float_format="%.6f")


SPLIT_ARGS = [
    "--split", "holdout=2024-03-15:2024-04-10",
    "--split", "is=2024-04-10:2024-05-08",
    "--split", "oos=2024-05-08:2024-05-30",
]  # fmt: skip


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = cls.root / "data"
        cls.data.mkdir()
        write_fixture_dir(cls.data)
        trades = pd.DataFrame(
            {
                "entry_time": ["2024-03-19 08:00", "2024-04-16 08:00", "2024-05-14 08:00"],
                "exit_time": ["2024-03-19 16:00", "2024-04-17 08:00", "2024-05-15 08:00"],
                "net_usd": [12.0, -8.0, 20.0],
                "direction": ["buy", "sell", "buy"],
            }
        )
        cls.trades = cls.root / "5751.csv"
        trades.to_csv(cls.trades, index=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = runner.main(list(args))
        return code, out.getvalue()

    def test_data_absent_exit_2(self):
        empty = self.root / "empty"
        empty.mkdir()
        output = self.root / "absent-out"
        code, out = self.run_cli("--data-dir", str(empty), "--output", str(output))
        self.assertEqual(code, 2)
        payload = json.loads((output / "DATA_ABSENT.json").read_text())
        self.assertFalse(payload["measured"])
        self.assertIn("EURUSD", payload["missing"])
        self.assertFalse((output / "summary.csv").exists())

    def test_refuses_existing_output(self):
        output = self.root / "exists"
        output.mkdir()
        code, out = self.run_cli("--data-dir", str(self.data), "--output", str(output))
        self.assertEqual(code, 3)
        self.assertIn("refusing to overwrite", out)

    def test_end_to_end_is_complete_and_deterministic(self):
        log = self.root / "ROOT_CAUSE_LOG.md"
        outputs = []
        for i in range(2):
            output = self.root / f"run{i}"
            code, out = self.run_cli(
                "--data-dir", str(self.data), "--xau-5751-trades", str(self.trades),
                "--output", str(output), "--root-cause-log", str(log), *SPLIT_ARGS,
            )  # fmt: skip
            self.assertEqual(code, 0, out)
            outputs.append(output)
        first, second = outputs
        for name in ("COMPLETE", "summary.csv", "weekly_pnl.csv", "verdicts.json", "manifest.json"):
            self.assertTrue((first / name).exists(), name)
        self.assertEqual((first / "summary.csv").read_text(), (second / "summary.csv").read_text())
        summary = pd.read_csv(first / "summary.csv")
        self.assertEqual(set(summary.split), {"holdout", "is", "oos"})
        self.assertIn("R6b_ref", set(summary.variant))
        ref = summary[(summary.variant == "5751_ref") & (summary.split == "is")].iloc[0]
        self.assertAlmostEqual(ref.net_usd, -8.0)
        verdicts = json.loads((first / "verdicts.json").read_text())
        self.assertEqual(
            sorted(v["candidate"] for v in verdicts),
            sorted(
                [
                    "C1_partial50_1p5R_trail2atr",
                    "C1x_partial50_1p5R_trail2atr_ext6",
                    "C2_carry_hold48h",
                    "C3_trend_fxrevert_adx20",
                    "C4_rp_volt_brake4_corr",
                ]
            ),
        )
        for v in verdicts:
            self.assertIn(v["verdict"], ("BEATS_R6B", "ROBUST_NOT_BETTER", "FAIL"))
        manifest = json.loads((first / "manifest.json").read_text())
        self.assertEqual(manifest["live_promotion"], "BLOCKED")
        self.assertIn("r6b_parity", manifest)
        self.assertTrue(any("AUDUSD" in w for w in manifest["warnings"]))
        text = log.read_text()
        self.assertEqual(text.count("| C2_carry_hold48h |"), 2)
        self.assertTrue((first / "trades" / "R6b_ref__oos__base.csv").exists())

    def test_missing_extension_symbol_skips_dependent_variants(self):
        data = self.root / "partial"
        data.mkdir()
        write_fixture_dir(
            data, {k: v for k, v in SYMBOL_FIXTURES.items() if k not in ("AUDUSD",)}, days=150
        )
        output = self.root / "partial-out"
        code, out = self.run_cli(
            "--data-dir",
            str(data),
            "--output",
            str(output),
            "--only",
            "C1_partial50_1p5R_trail2atr",
            "C2_carry_hold48h",
            *SPLIT_ARGS,
        )
        self.assertEqual(code, 0, out)
        manifest = json.loads((output / "manifest.json").read_text())
        self.assertIn("C2_carry_hold48h", manifest["skipped_variants"])
        self.assertIn("AUDUSD", manifest["missing_symbols"])
        self.assertIn("NOT_MEASURED", (output / "ROOT_CAUSE_LOG.md").read_text())

    def test_list_data(self):
        code, out = self.run_cli(
            "--data-dir", str(self.data), "--output", str(self.root / "unused"), "--list-data"
        )
        self.assertEqual(code, 0)
        self.assertIn("XAUUSD_M1.csv", out)


if __name__ == "__main__":
    unittest.main()
