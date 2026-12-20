"""Synthetic R21 execution, admission, and ledger checks. No historical input files."""

from dataclasses import replace
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r21 as r21
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost

MONDAY = pd.Timestamp("2018-06-11", tz="UTC")
XAU = SymbolCost("XAUUSD", 0.2, 0.1, -1.0, 0.0, 100.0)
QUIET = (100, 101, 99, 100)
WIN = (100, 111, 99, 105)
LOSS = (100, 101, 94, 95)


def at(hour):
    return MONDAY + pd.Timedelta(hours=hour)


def fill(rows, *, side=1, track="A", cost=XAU, scenario=BASE, sl=5, tp=10, balance=400):
    return r21.simulate(
        track,
        cost,
        scenario,
        np.array([at(hour).value for hour, _ in rows]),
        np.array([bar for _, bar in rows], dtype=float),
        0,
        side,
        sl,
        tp,
        balance,
        at(240).value,
    )


def trade(entry, exit_hour, net, symbol="5751", risk=0):
    return r21.Trade(at(entry).value, at(exit_hour).value, symbol, 1, net, 0, "TP", risk)


class FillTests(unittest.TestCase):
    def test_cost_inclusive_cap_and_friction_reject_without_resizing(self):
        rows = [(8, WIN)]
        self.assertEqual(fill(rows, sl=40), "cap")
        self.assertEqual(fill(rows, sl=39.5, scenario=STRESS), "cap")
        self.assertAlmostEqual(fill(rows, sl=39.5).risk, 39.9)
        self.assertEqual(fill(rows, sl=2), "friction")
        self.assertEqual(fill(rows, balance=50), "cap")

    def test_weekends_and_late_charged_entries_rejected(self):
        for hour in (5 * 24 + 8, 6 * 24 + 8):
            self.assertEqual(fill([(hour, WIN)], side=-1, track="B"), "session")
        self.assertEqual(fill([(20, WIN)], side=-1), "session")
        self.assertEqual(fill([(20, WIN)], track="B"), "session")

    def test_ambiguous_bar_is_stop_first_and_booked_only_at_close(self):
        for side in (1, -1):
            result = fill([(8, (100, 115, 85, 100))], side=side)
            self.assertEqual((result.reason, result.exit_ns), ("SL", at(9).value))
            self.assertAlmostEqual(result.net, -5.1)

    def test_gap_stop_pays_worse_open_and_target_cannot_improve(self):
        sl = fill([(8, QUIET), (9, (90, 111, 88, 105))])
        self.assertEqual((sl.reason, sl.exit_ns), ("SL_GAP", at(9).value))
        self.assertAlmostEqual(sl.net, -10.4)
        tp = fill([(8, QUIET), (9, (115, 116, 90, 99))])
        self.assertEqual(tp.reason, "TP_GAP")
        self.assertAlmostEqual(tp.net, 10)

    def test_b_break_even_arms_on_next_bar(self):
        result = fill([(8, (100, 108, 99, 106)), (9, (106, 109, 99, 105))], track="B")
        self.assertEqual((result.reason, result.exit_ns), ("BE", at(10).value))
        self.assertAlmostEqual(result.net, -0.1)

    def test_b_only_explicit_zero_rate_may_hold(self):
        for cost, overnight_side in ((XAU, -1), (replace(XAU, swap_long=0, swap_short=-1), 1)):
            rows = [(19, QUIET), (20, QUIET), (24, (100, 111, 88, 100))]
            flat = fill(rows, track="B", side=-overnight_side, cost=cost)
            overnight = fill(rows, track="B", side=overnight_side, cost=cost)
            self.assertEqual((flat.reason, flat.exit_ns), ("TIME", at(20).value))
            self.assertEqual(overnight.exit_ns, at(25).value)
            self.assertEqual(overnight.swap, 0)

    def test_a_exits_at_20_even_on_zero_rate_side(self):
        result = fill([(19, QUIET), (20, WIN)], side=-1)
        self.assertEqual((result.reason, result.exit_ns), ("TIME", at(20).value))
        self.assertAlmostEqual(result.net, -0.4)
        self.assertFalse(result.late_flat)

    def test_missed_wednesday_flat_uses_next_quote_and_charges_triple_swap(self):
        rows = [(48 + 18, QUIET), (48 + 22, (102, 103, 100, 101))]
        for scenario, swap, cost in [(BASE, -3, 0.4), (STRESS, -3.9, 0.6)]:
            result = fill(rows, scenario=scenario)
            self.assertEqual((result.reason, result.exit_ns), ("LATE_TIME", at(70).value))
            self.assertTrue(result.late_flat)
            self.assertAlmostEqual(result.swap, swap)
            self.assertAlmostEqual(result.net, 2 - cost + swap)
            metrics = r21.score([result], MONDAY, at(168))
            self.assertEqual((metrics["late"], metrics["charged"]), (1, 1))

    def test_rollover_counts_exit_but_excludes_entry_and_uses_symbol_calendar(self):
        friday = at(4 * 24 + 21).value
        self.assertEqual(r21.rollovers(friday - 1, friday, 4), 3)
        self.assertEqual(r21.rollovers(friday - 1, friday, 2), 1)
        self.assertEqual(r21.rollovers(friday, friday + 1, 4), 0)


def replay(rows, signal_hours, symbols=("XAUUSD",), end=240):
    market = pd.DataFrame(
        [bar for _, bar in rows],
        index=[at(hour) for hour, _ in rows],
        columns=["open", "high", "low", "close"],
    )
    signals = pd.DataFrame(
        {"side": 1, "sl": 5, "tp": 10}, index=[at(hour) for hour in signal_hours]
    )
    return r21.replay(
        "A",
        dict.fromkeys(symbols, signals),
        dict.fromkeys(symbols, market),
        {symbol: replace(XAU, symbol=symbol) for symbol in symbols},
        BASE,
        MONDAY,
        at(end),
    )


class ReplayTests(unittest.TestCase):
    def test_alphabetical_tie_and_exact_open(self):
        trades, skips = replay([(9, WIN)], [8, 9], symbols=("Z", "A"))
        self.assertEqual([r.symbol for r in trades], ["A"])
        self.assertEqual(skips, {"no_open": 2, "busy_cooldown": 1})

    def test_cooldown_then_weekly_lock_only_after_realized_wins(self):
        rows = [(hour, WIN) for hour in (8, 9, 10, 12, 176)]
        trades, skips = replay(rows, [176, 12, 10, 9, 8])
        self.assertEqual([r.entry_ns for r in trades], [at(h).value for h in (8, 10, 176)])
        self.assertEqual(skips, {"busy_cooldown": 1, "brake": 1})

    def test_loss_halts_utc_day_then_two_losses_halt_week(self):
        hours = [8, 10, 32, 56, 176]
        trades, skips = replay([(h, LOSS) for h in hours], hours)
        self.assertEqual([r.entry_ns for r in trades], [at(h).value for h in (8, 32, 176)])
        self.assertEqual(skips, {"brake": 2})

    def test_terminal_mark_never_reads_a_quote_from_next_window(self):
        for future in (WIN, LOSS):
            trades, _ = replay([(8, QUIET), (9, future)], [8, 9], end=9)
            self.assertEqual(len(trades), 1)
            self.assertEqual((trades[0].reason, trades[0].exit_ns), ("END_MARK", at(9).value - 1))
            self.assertAlmostEqual(trades[0].net, -0.4)


class LedgerTests(unittest.TestCase):
    def test_anchor_net_includes_swap_and_stress_is_per_record(self):
        frame = pd.DataFrame(
            {
                "entry_time": [at(8), at(10)],
                "exit_time": [at(9), at(11)],
                "direction": ["BUY", "SELL"],
                "net_usd": [8.0, -5.0],
                "mult": [2, 1],
                "swap": [-2.0, 0.0],
                "why": ["TP", "SL"],
            }
        )
        self.assertEqual([t.net for t in r21.anchor_trades(frame, BASE)], [8.0, -5.0])
        buy, sell = r21.anchor_trades(frame, STRESS)
        self.assertAlmostEqual(buy.net, 7.18)
        self.assertAlmostEqual(buy.swap, -2.6)
        self.assertAlmostEqual(sell.net, -5.22)
        self.assertEqual((buy.side, sell.side), (1, -1))

    def test_cross_window_ledger_rows_are_rejected_not_clipped(self):
        for row in (trade(-1, 1, 5), trade(8, 168, 50), trade(10, 9, 10)):
            with self.assertRaisesRegex(ValueError, "split leakage"):
                r21.score([row], MONDAY, at(168))

    def test_peak_dd_and_empty_weeks_use_exit_order_and_monday_buckets(self):
        rows = [trade(166, 168, -60), trade(8, 9, 200)]
        metrics = r21.score(rows, MONDAY, at(3 * 168))
        self.assertAlmostEqual(metrics["dd_pct"], 10)
        self.assertAlmostEqual(metrics["pf"], 200 / 60)
        self.assertAlmostEqual(metrics["pos_pct"], 100 / 3)
        self.assertEqual((metrics["weeks"], metrics["empty_weeks"], metrics["dry"]), (3, 1, 2))

    def test_compounding_uses_realized_equity_at_entry_including_anchor(self):
        pending = trade(8, 12, 600)
        overlap = trade(9, 10, 5, "XAUUSD")
        next_trade = trade(12, 13, 10)
        result = r21.compound([next_trade, overlap, pending])
        self.assertEqual(result["end"], 400 + 600 + 5 + 2 * 10)

    def test_compounding_caps_at_eight_and_halves_step_at_12_percent_dd(self):
        rows = [trade(1, 2, 4600), trade(3, 4, -75), trade(5, 6, 10)]
        result = r21.compound(rows)
        self.assertEqual(result["end"], 5000 - 8 * 75 + 4 * 10)
        self.assertAlmostEqual(result["dd_pct"], 12)

    def test_compounding_rejects_over_cap_instead_of_rounding_up(self):
        result = r21.compound([trade(1, 2, 20, "XAUUSD", risk=41)])
        self.assertEqual(result, {"end": 400, "dd_pct": 0, "trades": 0})
