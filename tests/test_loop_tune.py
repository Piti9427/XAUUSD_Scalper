"""Loop-tune contracts. Synthetic bars only; no pinned-cache download."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.loop_tune.cost_policy import (
    BUY_SWAP_BASE_B,
    COST_POLICY,
    POINT_SIZE,
    Policy,
    scenario,
    swap_usd,
)
from scripts.research.loop_tune.gates import choose, median_year_net, neighbor_pass, research_gate
from scripts.research.loop_tune.preregister import (
    COST_HASH,
    GRID_HASH,
    ITERATION_ID,
    SPECS,
    WINDOWS,
    assert_valid_extension,
    SPEC_BY_NAME,
    grid_payload,
    selectable,
    sha256_payload,
)
from scripts.research.loop_tune.pipeline import router_intents_for, run_window, selection_record
from scripts.research.loop_tune.report import comparison_row
from scripts.research.loop_tune.run import execute, main
from scripts.research.loop_tune.signals import (
    Intent,
    add_features,
    intents_for_spec,
    intents_from_frame,
    resample_mid,
    route_intents,
)
from scripts.research.loop_tune.simulate import simulate, size_position
from scripts.research.loop_tune.source_pin import SOURCE_REVISION, verify_source_file
from scripts.research.loop_tune.windows import TRAIN_YEARS, assert_selection_years
from scripts.research.loop_tune.preregister import Spec as GridSpec
from scripts.research.shadow_monitor import FROZEN_CODE_SHA256


def m1_frame(start, rows):
    index = pd.date_range(start, periods=len(rows), freq="min", tz="UTC")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index)


def flat(price, n=1):
    return [[price, price, price, price] for _ in range(n)]


class PolicyTests(unittest.TestCase):
    def test_cheaper_policy_and_scenario_are_refused(self):
        with self.assertRaises(ValueError):
            Policy(start_equity=1000)
        with self.assertRaises(ValueError):
            scenario("base_4760").__class__("loose", 0.20, -100.0)
        with self.assertRaises(ValueError):
            from scripts.research.loop_tune.cost_policy import CostScenario

            CostScenario("base_4760", 0.24, -100.0)

    def test_swap_sign_and_sell_pin(self):
        cost = swap_usd(100, 1, 1, scenario("base_4760"))
        self.assertAlmostEqual(cost, 100 * BUY_SWAP_BASE_B * POINT_SIZE)
        self.assertLess(cost, 0)
        self.assertEqual(swap_usd(100, 2, -1, scenario("stress_joint")), 0.0)

    def test_execution_review_cannot_be_passed(self):
        from scripts.research.loop_tune.cost_policy import execution_review

        verdict = execution_review()
        self.assertEqual(verdict["execution_review"], "INCONCLUSIVE")
        self.assertEqual(verdict["live_promotion"], "BLOCKED")
        self.assertIn("no_order_send", verdict["reasons"])


class GridTests(unittest.TestCase):
    def test_grid_hash_and_families_are_frozen(self):
        self.assertEqual(GRID_HASH, sha256_payload(grid_payload()))
        self.assertEqual(len(GRID_HASH), 64)
        families = {spec.family for spec in SPECS}
        self.assertEqual(families, {"trend", "range", "compression"})
        for family in families:
            self.assertTrue(selectable(family))
        for spec in SPECS:
            for neighbor in spec.neighbors:
                self.assertIn(neighbor, {item.name for item in SPECS})

    def test_extension_cannot_move_costs_or_windows(self):
        windows = {key: list(value) for key, value in WINDOWS.items()}
        assert_valid_extension(
            child_id="iter1",
            parent_hash=GRID_HASH,
            cost_hash=COST_HASH,
            windows=windows,
        )
        with self.assertRaises(ValueError):
            assert_valid_extension(
                child_id=ITERATION_ID,
                parent_hash=GRID_HASH,
                cost_hash=COST_HASH,
                windows=windows,
            )
        with self.assertRaises(ValueError):
            assert_valid_extension(
                child_id="iter1",
                parent_hash="0" * 64,
                cost_hash=COST_HASH,
                windows=windows,
            )

    def test_source_pin_matches_market_data_lab_and_frozen_research_bytes(self):
        self.assertEqual(SOURCE_REVISION, "922f83a60cc574e7395fb27397077288055a1ef6")
        root = Path("scripts/research")
        for name, digest in FROZEN_CODE_SHA256.items():
            got = hashlib.sha256((root / name).read_bytes()).hexdigest()
            self.assertEqual(got, digest, name)

    def test_source_file_hash_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "xauusd_bid_m1_2015_01.csv"
            raw = b"timestamp,open,high,low,close\n1,2,3,1,2\n"
            path.write_bytes(raw)
            meta = {
                "file": path.name,
                "url": f"https://example.test/{SOURCE_REVISION}/xauusd/bid/m1/{path.name}",
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
            path.with_suffix(".source.json").write_text(json.dumps(meta))
            self.assertEqual(verify_source_file(path)["sha256"], meta["sha256"])
            path.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                verify_source_file(path)


class SelectionTests(unittest.TestCase):
    def _row(self, name, median, net=1.0, pf=1.2, trades=10, dd=5.0):
        return {
            "name": name,
            "median_year_net": median,
            "net_usd": net,
            "pf": pf,
            "trades": trades,
            "max_dd_usd": dd,
        }

    def test_oos_and_holdout_fields_do_not_change_the_winner(self):
        train_winner = self._row("b", 2.0)
        weaker = self._row("a", 1.0)
        weaker["oos_net"] = 1e9
        weaker["holdout_net"] = 1e9
        weaker["nets_by_year"] = {"2020": 1e9, "2021": 1e9}
        picked = choose([weaker, train_winner], TRAIN_YEARS)
        self.assertEqual(picked["name"], "b")
        with self.assertRaises(ValueError):
            choose([train_winner], (2021, 2022, 2023, 2024, 2025, 2026))
        with self.assertRaises(ValueError):
            assert_selection_years((2011, 2012, 2013, 2014))

    def test_2020_does_not_change_train_median(self):
        nets = {2015: 1.0, 2016: 1.0, 2017: 1.0, 2018: 1.0, 2019: 1.0, 2020: 100.0}
        self.assertEqual(median_year_net(nets), 1.0)

    def test_neighbor_majority_is_strict(self):
        good = {"net_usd": 1.0, "pf": 1.1}
        bad = {"net_usd": -1.0, "pf": 0.5}
        self.assertFalse(neighbor_pass([good, bad]))
        self.assertTrue(neighbor_pass([good, good, bad]))
        self.assertFalse(neighbor_pass([]))

    def test_gate_fails_closed_without_scenarios(self):
        verdict = research_gate(
            oos_rows={},
            holdout_rows={},
            wf_year_nets=[1, 1, -1],
            neighbor_ok=True,
            stress_rows={},
        )
        self.assertEqual(verdict["research_gate"], "FAIL")
        self.assertEqual(verdict["live_promotion"], "BLOCKED")
        self.assertIn("oos_base_4760_missing", verdict["reasons"])


class SignalTests(unittest.TestCase):
    def test_donchian_is_causal_and_regime_filter_blocks(self):
        index = pd.date_range("2020-01-01", periods=6, freq="240min", tz="UTC")
        close = [9.5, 10.5, 11.5, 12.5, 13.5, 19.5]
        frame = pd.DataFrame(
            {
                "open": close,
                "high": [10, 11, 12, 13, 14, 20],
                "low": [9, 10, 11, 12, 13, 19],
                "close": close,
                "atr": [1.0] * 6,
                "efficiency": [0.1] * 6,
            },
            index=index,
        )
        spec = GridSpec(
            "probe",
            "trend",
            "donchian",
            240,
            {"lookback": 3, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": None},
            (),
        )
        full = intents_from_frame(spec, frame)
        prefix = intents_from_frame(spec, frame.iloc[:5])
        self.assertTrue(full)
        self.assertEqual(
            [item.available_time for item in prefix],
            [
                item.available_time
                for item in full
                if item.available_time <= index[4] + pd.Timedelta(minutes=240)
            ],
        )
        blocked = GridSpec(
            "blocked",
            "trend",
            "donchian",
            240,
            {"lookback": 3, "atr_mult": 2.0, "rr": 2.0, "efficiency_min": 0.35},
            (),
        )
        self.assertEqual(intents_from_frame(blocked, frame), [])

    def test_incomplete_hour_is_dropped(self):
        index = pd.date_range("2020-01-01", periods=59, freq="min", tz="UTC")
        price = pd.Series(2000.0, index=index)
        bid = pd.DataFrame(
            {"bid_open": price, "bid_high": price, "bid_low": price, "bid_close": price}
        )
        self.assertTrue(resample_mid(bid, 60).empty)
        index60 = pd.date_range("2020-01-01", periods=60, freq="min", tz="UTC")
        price60 = pd.Series(2000.0, index=index60)
        bid60 = pd.DataFrame(
            {
                "bid_open": price60,
                "bid_high": price60 + 0.1,
                "bid_low": price60 - 0.1,
                "bid_close": price60,
            }
        )
        bars = resample_mid(bid60, 60)
        self.assertEqual(len(bars), 1)
        featured = add_features(bars)
        self.assertIn("atr", featured.columns)

    def test_router_does_not_fall_through_a_trend_regime(self):
        h4_index = pd.date_range("2020-01-01", periods=2, freq="240min", tz="UTC")
        h4 = pd.DataFrame({"efficiency": [0.9, 0.1]}, index=h4_index)
        trend_time = h4_index[0] + pd.Timedelta(minutes=240)
        trend = [Intent(trend_time, 1, 1.0, 2.0, "trend")]
        other = [Intent(trend_time, -1, 1.0, 1.0, "range")]
        squeeze = [Intent(trend_time, 1, 1.0, 2.0, "squeeze")]
        routed = route_intents(trend, squeeze, other, h4)
        self.assertEqual([item.spec_name for item in routed], ["router_v1"])
        self.assertEqual(routed[0].direction, 1)
        h4_quiet = h4.copy()
        h4_quiet["efficiency"] = [0.1, 0.1]
        quiet = route_intents([], squeeze, other, h4_quiet)
        self.assertEqual(quiet[0].direction, 1)
        only_range = route_intents([], [], other, h4_quiet)
        self.assertEqual(only_range[0].direction, -1)
        no_fallthrough = route_intents([], [], other, h4)
        self.assertEqual(no_fallthrough, [])

    def test_h1_trend_winner_cannot_trade_off_an_h4_close(self):
        # Hourly index starts at 01:00 so most H1 closes are not H4 closes.
        index = pd.date_range("2020-01-01 01:00", periods=120, freq="60min", tz="UTC")
        close = np.concatenate([np.full(60, 2000.0), np.linspace(2000.0, 2200.0, 60)])
        h1 = add_features(
            pd.DataFrame(
                {
                    "open": np.r_[close[0], close[:-1]],
                    "high": close + 1.0,
                    "low": close - 1.0,
                    "close": close,
                },
                index=index,
            )
        )
        h4_index = pd.date_range("2019-12-31", periods=40, freq="240min", tz="UTC")
        h4 = pd.DataFrame(
            {
                "open": 2000.0,
                "high": 2001.0,
                "low": 1999.0,
                "close": 2000.0,
                "atr": 1.0,
                "efficiency": 0.9,
                "rsi": 50.0,
            },
            index=h4_index,
        )
        frames = {60: h1, 240: h4}
        h1_spec = SPEC_BY_NAME["trend_h1_ema20_50_eff35"]
        raw = intents_for_spec(h1_spec, frames)
        off_close = [
            item for item in raw if item.available_time != item.available_time.floor("240min")
        ]
        self.assertTrue(off_close)
        routed = router_intents_for(
            frames,
            "trend_h1_ema20_50_eff35",
            "range_h1_sma20_ext15",
            "squeeze_h1_r07_n20",
        )
        routed_times = {item.available_time for item in routed}
        self.assertTrue(routed_times.isdisjoint(item.available_time for item in off_close))
        # Same clock, called directly: trend regime does not take the off-close intent.
        direct = route_intents(
            [Intent(off_close[0].available_time, 1, 1.0, 2.0, h1_spec.name)],
            [],
            [],
            h4,
        )
        self.assertEqual(direct, [])

    def test_h4_trend_signal_still_routes_on_its_close(self):
        h4_index = pd.date_range("2020-01-01", periods=1, freq="240min", tz="UTC")
        h4 = pd.DataFrame({"efficiency": [0.9]}, index=h4_index)
        close = h4_index[0] + pd.Timedelta(minutes=240)
        routed = route_intents([Intent(close, 1, 1.0, 2.0, "trend_h4")], [], [], h4)
        self.assertEqual(len(routed), 1)
        self.assertEqual(routed[0].available_time, close)


class SimulatorTests(unittest.TestCase):
    def test_long_tp_has_no_exit_slippage_and_sl_does(self):
        start = "2020-06-01 00:00"
        # Bar 0 flat, bar 1 reaches the long target on bid.
        rows = flat(2000, 1) + [[2000, 2001.5, 2000, 2001]]
        book = m1_frame(start, rows)
        window_end = book.index[-1] + pd.Timedelta(minutes=1)
        intent = Intent(book.index[0], 1, 1.0, 1.0, "tp")
        result = simulate(book, [intent], scenario("base_4760"), book.index[0], window_end)
        trade = result.trades[0]
        self.assertEqual(trade["reason"], "TP")
        self.assertAlmostEqual(trade["exit"], trade["target"])
        self.assertAlmostEqual(trade["entry"], 2000 + 0.12 + 0.10)
        self.assertAlmostEqual(trade["net"], (trade["exit"] - trade["entry"]) * trade["oz"])
        self.assertGreater(trade["net"], 0)
        self.assertLessEqual(
            trade["oz"] * (1.0 + COST_POLICY.slippage_stop_or_time),
            COST_POLICY.start_equity * COST_POLICY.risk_cap + 1e-6,
        )

        sl_rows = flat(2000, 1) + [[2000, 2000, 1990, 1995]]
        sl_book = m1_frame(start, sl_rows)
        sl_end = sl_book.index[-1] + pd.Timedelta(minutes=1)
        sl = simulate(
            sl_book,
            [Intent(sl_book.index[0], 1, 2.0, 2.0, "sl")],
            scenario("base_4760"),
            sl_book.index[0],
            sl_end,
        ).trades[0]
        self.assertEqual(sl["reason"], "SL")
        self.assertAlmostEqual(sl["exit"], sl["stop"] - COST_POLICY.slippage_stop_or_time)

    def test_same_bar_stop_beats_target_and_gap_tp_does_not_improve(self):
        start = "2020-06-01 00:00"
        rows = flat(2000, 1) + [[2000, 2010, 1990, 2000]]
        book = m1_frame(start, rows)
        end = book.index[-1] + pd.Timedelta(minutes=1)
        trade = simulate(
            book,
            [Intent(book.index[0], 1, 1.0, 1.0, "both")],
            scenario("base_4760"),
            book.index[0],
            end,
        ).trades[0]
        self.assertEqual(trade["reason"], "SL")
        gap_rows = flat(2000, 1) + [[2002, 2002, 2002, 2002]]
        gap = m1_frame(start, gap_rows)
        gap_end = gap.index[-1] + pd.Timedelta(minutes=1)
        opened = simulate(
            gap,
            [Intent(gap.index[0], 1, 1.0, 1.0, "gap")],
            scenario("base_4760"),
            gap.index[0],
            gap_end,
        ).trades[0]
        self.assertEqual(opened["reason"], "TP_OPEN")
        self.assertAlmostEqual(opened["exit"], opened["target"])

    def test_buy_swap_and_daily_stop_and_sell_swap_zero(self):
        start = pd.Timestamp("2020-01-01 12:00", tz="UTC")
        later = pd.Timestamp("2020-01-02 00:00", tz="UTC")
        end = later + pd.Timedelta(minutes=1)
        book = pd.DataFrame(
            {
                "open": [2000.0, 2000.0],
                "high": [2000.0, 2000.0],
                "low": [2000.0, 2000.0],
                "close": [2000.0, 2000.0],
            },
            index=pd.DatetimeIndex([start, later]),
        )
        trade = simulate(
            book,
            [Intent(start, 1, 0.4, 3.0, "swap")],
            scenario("base_4760"),
            start,
            end,
        ).trades[0]
        self.assertEqual(trade["reason"], "DAILY_STOP")
        self.assertAlmostEqual(trade["swap"], trade["oz"] * BUY_SWAP_BASE_B * POINT_SIZE)
        self.assertLess(trade["net"], 0)
        sell = simulate(
            book,
            [Intent(start, -1, 0.4, 3.0, "sell")],
            scenario("base_4760"),
            start,
            end,
        ).trades[0]
        self.assertEqual(sell["swap"], 0.0)

    def test_daily_stop_halts_the_day_when_the_trade_is_still_green(self):
        # Long at 2000, prior close 2005, next open 2002. Marked equity is
        # through the 10% day stop while the fill is still above entry.
        start = pd.Timestamp("2020-01-01 12:00", tz="UTC")
        prior_close = pd.Timestamp("2020-01-01 23:59", tz="UTC")
        next_open = pd.Timestamp("2020-01-02 00:00", tz="UTC")
        later = next_open + pd.Timedelta(minutes=31)
        end = later + pd.Timedelta(minutes=1)
        stamps = [start, prior_close, next_open, later]
        book = pd.DataFrame(
            {
                "open": [2000.0, 2005.0, 2002.0, 2002.0],
                "high": [2005.0, 2005.0, 2002.0, 2002.0],
                "low": [2000.0, 2005.0, 2002.0, 2002.0],
                "close": [2005.0, 2005.0, 2002.0, 2002.0],
            },
            index=pd.DatetimeIndex(stamps),
        )
        result = simulate(
            book,
            [
                Intent(start, 1, 2.0, 3.0, "first"),
                Intent(later, 1, 2.0, 3.0, "same_day"),
            ],
            scenario("base_4760"),
            start,
            end,
        )
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade["reason"], "DAILY_STOP")
        self.assertGreater(trade["net"], 0)
        self.assertAlmostEqual(trade["net"], 20.596, places=3)

    def test_f3_cooldown_and_post_loss_wait(self):
        # Loss at 16:10, same-day reentry blocked, next day before 480 minutes blocked.
        times = [
            pd.Timestamp("2020-01-01 16:00", tz="UTC"),
            pd.Timestamp("2020-01-01 16:10", tz="UTC"),
            pd.Timestamp("2020-01-01 16:50", tz="UTC"),
            pd.Timestamp("2020-01-02 00:00", tz="UTC"),
            pd.Timestamp("2020-01-02 00:10", tz="UTC"),
        ]
        prices = [2000.0, 1990.0, 2000.0, 2000.0, 2000.0]
        book = pd.DataFrame(
            {"open": prices, "high": prices, "low": prices, "close": prices},
            index=pd.DatetimeIndex(times),
        )
        # The 16:10 bar is a gap through the stop because its open is already 1990.
        intents = [
            Intent(times[0], 1, 2.0, 2.0, "first"),
            Intent(times[2], 1, 2.0, 2.0, "same_day"),
            Intent(times[3], 1, 2.0, 2.0, "too_soon"),
            Intent(times[4], 1, 2.0, 2.0, "allowed"),
        ]
        result = simulate(
            book, intents, scenario("base_4760"), times[0], times[-1] + pd.Timedelta(minutes=1)
        )
        self.assertEqual([trade["entry_time"] for trade in result.trades], [times[0], times[4]])
        self.assertLess(result.trades[0]["net"], 0)

    def test_win_cooldown_and_overlapping_intent(self):
        times = pd.date_range("2020-06-01", periods=40, freq="min", tz="UTC")
        prices = np.full(len(times), 2000.0)
        highs = prices.copy()
        highs[5] = 2001.5
        book = pd.DataFrame(
            {"open": prices, "high": highs, "low": prices, "close": prices},
            index=times,
        )
        intents = [
            Intent(times[0], 1, 1.0, 1.0, "win"),
            Intent(times[10], 1, 1.0, 1.0, "during"),
            Intent(times[34], 1, 1.0, 1.0, "early"),
            Intent(times[35], 1, 1.0, 1.0, "cooldown_done"),
        ]
        result = simulate(
            book, intents, scenario("base_4760"), times[0], times[-1] + pd.Timedelta(minutes=1)
        )
        self.assertEqual(result.trades[0]["reason"], "TP")
        self.assertEqual(
            [trade["entry_time"] for trade in result.trades],
            [times[0], times[35]],
        )

    def test_lot_below_minimum_is_rejected(self):
        self.assertIsNone(size_position(400, 100))
        sized = size_position(400, 1)
        self.assertIsNotNone(sized)
        lots, oz = sized
        self.assertGreaterEqual(lots, 0.01)
        self.assertAlmostEqual(oz, lots * 100)

    def test_account_resets_at_the_window_start(self):
        book = m1_frame("2020-06-01", flat(2000, 3))
        end = book.index[-1] + pd.Timedelta(minutes=1)
        result = simulate(book, [], scenario("base_4760"), book.index[0], end)
        self.assertEqual(result.trades, [])
        self.assertEqual(result.ending_equity, 400)
        self.assertAlmostEqual(result.longest_flat_days, 3 / 1440)


class RunTests(unittest.TestCase):
    def test_missing_cache_writes_no_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = execute(root / "cache", root / "out")
            self.assertEqual(payload["status"], "DATA_ABSENT")
            self.assertEqual(payload["exit_code"], 2)
            text = (root / "out" / "DATA_ABSENT.json").read_text()
            body = json.loads(text)
            for key in ("trades", "win_rate", "pf", "net_usd", "max_dd_usd"):
                self.assertNotIn(key, body)
            self.assertFalse((root / "out" / "comparison.csv").exists())
            self.assertFalse((root / "out" / "COMPLETE").exists())

    def test_empty_train_window_is_a_real_zero_not_a_skipped_run(self):
        start = pd.Timestamp("2015-01-01", tz="UTC")
        endbar = pd.Timestamp("2019-12-31 23:59", tz="UTC")
        book = pd.DataFrame(
            {
                "open": [2000.0, 2000.0],
                "high": [2000.0, 2000.0],
                "low": [2000.0, 2000.0],
                "close": [2000.0, 2000.0],
            },
            index=pd.DatetimeIndex([start, endbar]),
        )
        result = run_window(book, [], "base_4760", "train")
        record = selection_record("trend_h4_donchian55", result)
        self.assertEqual(record["trades"], 0)
        self.assertIsNone(record["pf"])
        self.assertIsNone(record["win_rate"])
        self.assertEqual(record["net_usd"], 0.0)
        row = comparison_row(
            "trend",
            record["name"],
            "is_train",
            "base_4760",
            {**record, "measured": True},
        )
        self.assertTrue(row["measured"])
        self.assertEqual(row["trades"], 0)

    def test_bad_pin_does_not_measure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "cache"
            cache.mkdir()
            from scripts.research.loop_tune.source_pin import expected_names

            for name in expected_names(range(2010, 2027)):
                path = cache / name
                path.write_bytes(b"timestamp,open,high,low,close\n")
                meta = {
                    "file": name,
                    "url": "https://example.test/not-the-pin/file.csv",
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
                path.with_suffix(".source.json").write_text(json.dumps(meta))
            payload = execute(cache, root / "out")
            self.assertEqual(payload["status"], "SOURCE_PIN_FAIL")
            self.assertEqual(payload["exit_code"], 3)
            self.assertFalse((root / "out" / "comparison.csv").exists())

    def test_cli_has_no_cost_or_window_bypass(self):
        with self.assertRaises(SystemExit):
            main(["--cache", "x", "--output", "y", "--ignore-cost"])
        with self.assertRaises(ValueError):
            comparison_row("trend", "x", "oos", "base_4760", {"measured": False})


if __name__ == "__main__":
    unittest.main()
