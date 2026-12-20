"""Synthetic execution checks for weekly harvest R22, without historical prices."""

import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r22 as r22
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost

MONDAY = pd.Timestamp("2018-06-11", tz="UTC")
XAU = SymbolCost("XAUUSD", 0.2, 0.1, -1.0, 0.0, 100.0)
QUIET = (100, 101, 99, 100)
WIN = (100, 111, 99, 105)
LOSS = (100, 101, 94, 95)


def at(hour, minute=0):
    return MONDAY + pd.Timedelta(hours=hour, minutes=minute)


def tape(rows, *, minutes=False, end=at(240)):
    frame = pd.DataFrame(
        [bar for _, bar in rows],
        index=[t for t, _ in rows],
        columns=["open", "high", "low", "close"],
    )
    return r22.make_tape(frame, MONDAY, end, minutes=minutes)


def fill(prices, when, *, track="A", side=1, sl=5, tp=10, scenario=BASE, allowance=40):
    return r22.fill(track, when.value, side, sl, tp, prices, XAU, scenario, 400, allowance)


def replay(prices, hours, policy, *, track="A"):
    candidates = [(t.value, "XAUUSD", 1, 5, 10) for t in hours]
    return r22.replay(track, candidates, {"XAUUSD": prices}, {"XAUUSD": XAU}, BASE, policy)


class OrderTests(unittest.TestCase):
    def test_delayed_rules_use_original_distances_and_only_in_window_orders(self):
        f = pd.DataFrame(
            {
                "hold": 1,
                "retest": -1,
                "strength": 1,
                "moderate": -1,
                "sl": 20.0,
                "tp": 40.0,
                "delayed_sl": 5.0,
                "delayed_tp": 10.0,
            },
            index=[at(-1), at(8), at(9)],
        )
        for rule, side in (("hold", 1), ("retest", -1), ("strength", 1), ("moderate", -1)):
            distances = (5, 10) if rule in ("hold", "retest") else (20, 40)
            result = r22.orders({"Z": f, "A": f}, rule, at(8), at(9))
            self.assertEqual(result, [(at(8).value, sym, side, *distances) for sym in ("A", "Z")])
        f.loc[at(8), "delayed_sl"] = np.nan
        with self.assertRaisesRegex(ValueError, "invalid R22 order"):
            r22.orders({"A": f}, "hold", at(8), at(9))

    def test_budget_throttle_uses_relative_peak_and_inclusive_boundary(self):
        self.assertEqual(r22.budget("g6", 475, 500), 47.5)
        self.assertEqual(r22.budget("tight", 475, 500), 4.75)
        self.assertAlmostEqual(r22.budget("tight", 476, 500), 9.52)
        with self.assertRaisesRegex(ValueError, "unknown policy"):
            r22.budget("unknown", 400, 400)

    def test_friction_and_both_caps_include_costs(self):
        prices = tape([(at(8), WIN)])
        self.assertEqual(fill(prices, at(8), sl=2), "friction")
        self.assertEqual(fill(prices, at(8), sl=40, allowance=1000), "cap")
        self.assertEqual(fill(prices, at(8), sl=7.5, allowance=8, scenario=STRESS), "cap")
        self.assertAlmostEqual(fill(prices, at(8), sl=7.5, allowance=8).risk, 7.9)


class FillTests(unittest.TestCase):
    def test_strict_flat_for_a_and_paying_b_only(self):
        prices = tape([(at(15), QUIET), (at(16), WIN)])
        for track, side in (("A", 1), ("A", -1), ("B", 1)):
            result = fill(prices, at(15), track=track, side=side)
            self.assertEqual((result.reason, result.exit_ns), ("TIME", at(16).value))
            self.assertFalse(result.late_flat)
            self.assertAlmostEqual(result.net, -0.4)
            self.assertEqual(fill(prices, at(16), track=track, side=side), "session")
        self.assertEqual(fill(prices, at(16), track="B", side=-1).reason, "SL")

    def test_zero_swap_b_holds_at_most_seven_days_with_regular_closes(self):
        prices = tape([(at(8), QUIET), (at(175), QUIET), (at(176), WIN)])
        result = fill(prices, at(8), track="B", side=-1)
        self.assertEqual((result.reason, result.exit_ns, result.swap), ("TIME", at(176).value, 0))
        self.assertEqual(fill(prices, at(128), track="B", side=-1), "session")

    def test_missing_exact_minute_open_never_fills_on_later_quote(self):
        prices = tape([(at(8, 1), WIN)], minutes=True)
        self.assertEqual(fill(prices, at(8)), "no_open")

    def test_missing_flat_uses_observed_quote_and_charges_stressed_triple(self):
        # Wednesday, no 15:59 close. The next observed open is at rollover.
        prices = tape([(at(63, 58), QUIET), (at(69), (102, 103, 99, 100))], minutes=True)
        for scenario, swap, cost in ((BASE, -3, 0.4), (STRESS, -3.9, 0.6)):
            result = fill(prices, at(63, 58), scenario=scenario)
            self.assertEqual((result.exit_ns, result.reason), (at(69).value, "LATE_TIME"))
            self.assertTrue(result.late_flat)
            self.assertAlmostEqual(result.swap, swap)
            self.assertAlmostEqual(result.net, 2 - cost + swap)

    def test_minute_break_even_arms_at_next_hour_not_next_minute(self):
        prices = tape(
            [
                (at(8), (100, 108, 99, 107)),
                (at(8, 1), (107, 108, 99, 105)),
                (at(9), (105, 108, 99, 101)),
            ],
            minutes=True,
        )
        result = fill(prices, at(8), track="B")
        self.assertEqual((result.reason, result.exit_ns), ("BE", at(9, 1).value))
        self.assertAlmostEqual(result.net, -0.1)

    def test_ambiguous_intrabar_stop_precedes_target_and_settles_at_bar_close(self):
        for side in (1, -1):
            for minutes, close in ((True, at(8, 1)), (False, at(9))):
                prices = tape([(at(8), (100, 115, 85, 100))], minutes=minutes)
                result = fill(prices, at(8), side=side)
                self.assertEqual((result.reason, result.exit_ns), ("SL", close.value))
                self.assertAlmostEqual(result.net, -5.1)

    def test_minute_stop_gap_charges_slip_and_target_gap_has_no_improvement(self):
        for bid, reason, net in ((90, "SL_GAP", -10.4), (115, "TP_GAP", 10)):
            prices = tape([(at(8), QUIET), (at(8, 7), (bid, 116, 89, 100))], minutes=True)
            result = fill(prices, at(8))
            self.assertEqual((result.exit_ns, result.reason), (at(8, 7).value, reason))
            self.assertAlmostEqual(result.net, net)

    def test_terminal_mark_excludes_both_sides_of_window(self):
        for future in (WIN, LOSS):
            prices = tape([(at(-1), WIN), (at(8), QUIET), (at(9), future)], end=at(9))
            self.assertEqual(prices.times.tolist(), [at(8).value])
            result = fill(prices, at(8))
            self.assertEqual((result.reason, result.exit_ns), ("END_MARK", at(9).value - 1))
            self.assertAlmostEqual(result.net, -0.4)


class PolicyTests(unittest.TestCase):
    def test_daily_halt_then_one_or_two_losses_per_week(self):
        hours = [at(h) for h in (8, 10, 32, 56, 176)]
        prices = tape([(t, LOSS) for t in hours])
        for policy, entered in (("g6", [8, 32, 176]), ("tight", [8, 176])):
            ledger, skips = replay(prices, hours, policy)
            self.assertEqual([r.entry_ns for r in ledger], [at(h).value for h in entered])
            self.assertEqual(skips, {"brake": len(hours) - len(entered)})

    def test_cooldown_includes_29_minutes_then_profit_lock_both_policies(self):
        hours = [at(8), at(8, 30), at(8, 31), at(10), at(176)]
        prices = tape([(t, WIN) for t in hours], minutes=True)
        for policy in r22.POLICIES:
            ledger, skips = replay(prices, hours, policy)
            self.assertEqual([r.entry_ns for r in ledger], [hours[i].value for i in (0, 2, 4)])
            self.assertEqual(skips, {"busy_cooldown": 1, "brake": 1})

    def test_peak_dd_throttle_persists_across_weeks(self):
        prices = tape([(at(8), QUIET), (at(9), (80, 81, 79, 80)), (at(176), WIN)])
        ledger, skips = replay(prices, [at(8), at(176)], "tight")
        self.assertEqual(len(ledger), 1)
        self.assertAlmostEqual(ledger[0].net, -20.4)
        self.assertEqual(skips, {"cap": 1})

    def test_daily_stop_after_giving_back_overnight_gain_halts_even_when_net_positive(self):
        prices = tape(
            [
                (at(23), (100, 101, 48, 48)),
                (at(24), (48, 96, 47, 95)),
                (at(26), WIN),
                (at(50), WIN),
            ]
        )
        orders = [(at(23).value, "XAUUSD", -1, 38, 76)]
        orders.extend((at(h).value, "XAUUSD", 1, 5, 10) for h in (26, 50))
        ledger, skips = r22.replay("B", orders, {"XAUUSD": prices}, {"XAUUSD": XAU}, BASE, "g6")
        self.assertEqual([r.reason for r in ledger], ["DAILY", "TP"])
        self.assertGreater(ledger[0].net, 0)
        self.assertEqual(skips, {"brake": 1})
