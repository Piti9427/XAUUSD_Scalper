"""Synthetic R23 budget and single-position replay regressions."""

import math
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import harvest_r22 as prior
from scripts.research.loop_tune import harvest_r23_risk as risk
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost

MONDAY = pd.Timestamp("2018-06-11", tz="UTC")
COSTS = {"XAUUSD": SymbolCost("XAUUSD", 0.2, 0.1, -1.0, 0.0, 100.0)}
FLAT = (100, 101, 99, 100)
WIN = (100, 125, 99, 110)
LOSS = (100, 101, 70, 90)


def at(hour):
    return MONDAY + pd.Timedelta(hours=hour)


def order(hour, sl=5.0, tp=10.0, side=1):
    return at(hour).value, "XAUUSD", side, sl, tp


def tapes(bars):
    frame = pd.DataFrame(
        bars.values(),
        index=[at(h) for h in bars],
        columns=["open", "high", "low", "close"],
    )
    return {"XAUUSD": prior.make_tape(frame, MONDAY, at(720))}


class BudgetTests(unittest.TestCase):
    def test_exact_stages_and_recovery(self):
        self.assertEqual(risk.POLICIES, ("linear", "staged", "weekly"))
        for policy in ("staged", "weekly"):
            for balance, rate in [
                (400, 0.06),
                (380.01, 0.06),
                (380, 0.03),
                (360.01, 0.03),
                (360, 0.015),
                (340.01, 0.015),
                (340, 0.01),
                (320, 0.01),
            ]:
                with self.subTest(policy=policy, balance=balance):
                    self.assertAlmostEqual(risk.budget(policy, balance, 400), balance * rate)
            self.assertAlmostEqual(risk.budget(policy, 450, 500), 6.75)
            self.assertAlmostEqual(risk.budget(policy, 500, 500), 30)

    def test_linear_interpolation_and_floor(self):
        for balance, rate in [(400, 0.04), (376, 0.025), (352, 0.01), (320, 0.01)]:
            self.assertAlmostEqual(risk.budget("linear", balance, 400), balance * rate)

    def test_monotone_with_equity_and_hard_planned_loss_limit(self):
        for policy in risk.POLICIES:
            budgets = [risk.budget(policy, b, 400) for b in range(401)]
            self.assertEqual(budgets, sorted(budgets))
            self.assertTrue(all(0 <= value <= i * 0.1 for i, value in enumerate(budgets)))
            self.assertEqual(budgets[313], 1)
            self.assertEqual(budgets[312], 0)
            self.assertEqual(risk.budget(policy, -1, 400), 0)

    def test_invalid_inputs_cannot_fall_back_to_control(self):
        for balance, peak in [(401, 400), (0, 0), (math.nan, 400), (400, math.inf)]:
            with self.assertRaises(ValueError):
                risk.budget("linear", balance, peak)
        with self.assertRaises(ValueError):
            risk.replay([], {}, {}, BASE, "unknown")


class ReplayTests(unittest.TestCase):
    def test_unchanged_control_and_brakes_for_small_trades(self):
        hours = [8, 9, 10, 32, 56, 176, 178, 180]
        orders = [order(h) for h in hours]
        market = tapes({h: LOSS if h < 100 else WIN for h in hours})
        for scenario in (BASE, STRESS):
            expected = prior.replay("B", orders, market, COSTS, scenario, "g6")
            self.assertEqual(expected[1], {"busy_cooldown": 1, "brake": 3})
            for policy in ("g6", *risk.POLICIES):
                self.assertEqual(risk.replay(orders, market, COSTS, scenario, policy), expected)

    def test_skip_oversize_at_minimum_lot_with_stress_included(self):
        orders = [order(8, sl=15.5)]
        market = tapes({8: WIN})
        rows, _ = risk.replay(orders, market, COSTS, BASE, "linear")
        self.assertAlmostEqual(rows[0].risk, 15.9)
        self.assertEqual(risk.replay(orders, market, COSTS, STRESS, "linear"), ([], {"cap": 1}))
        self.assertEqual(len(risk.replay(orders, market, COSTS, STRESS, "g6")[0]), 1)

    def test_no_future_outcome_used_while_open_or_during_cooldown(self):
        for future in (WIN, LOSS):
            orders = [order(h) for h in (8, 9, 10, 11, 11.5)]
            market = tapes({8: FLAT, 9: FLAT, 10: future, 11.5: WIN})
            with patch.object(risk, "budget", wraps=risk.budget) as reserve:
                rows, skips = risk.replay(orders, market, COSTS, BASE, "linear")
            self.assertEqual(reserve.call_args_list[0].args, ("linear", 400, 400))
            self.assertEqual(skips["busy_cooldown"], 3)
            self.assertEqual(rows[0].exit_ns, at(11).value)
            if future == WIN:
                self.assertEqual(reserve.call_args_list[1].args, ("linear", 410, 410))
                self.assertEqual(rows[1].entry_ns, at(11.5).value)
            else:
                self.assertEqual(reserve.call_count, 1)
                self.assertEqual(skips["brake"], 1)

    def test_risk_restored_after_recovery_without_resizing(self):
        market = tapes({8: LOSS, 32: WIN, 34: WIN, 36: WIN})
        orders = [order(8, 19.9), order(32, 12), order(34), order(36, 12)]
        rows, skips = risk.replay(orders, market, COSTS, BASE, "staged")
        self.assertEqual(skips, {"cap": 1})
        self.assertEqual([t.entry_ns for t in rows], [at(h).value for h in (8, 34, 36)])
        self.assertAlmostEqual(rows[-1].risk, 12.4)

    def test_new_peak_retained_across_weeks(self):
        market = tapes({8: WIN, 176: LOSS, 200: WIN})
        orders = [order(8, tp=15), order(176, 21), order(200, 13)]
        rows, skips = risk.replay(orders, market, COSTS, BASE, "staged")
        self.assertEqual(len(rows), 2)
        self.assertEqual(skips, {"cap": 1})

    def test_weekly_uses_carried_exit_week_at_exact_five_percent(self):
        market = tapes({112: FLAT, 176: (119.6, 121, 119, 120), 178: WIN, 200: WIN, 344: WIN})
        orders = [order(112, side=-1), order(178), order(200), order(344)]
        rows, skips = risk.replay(orders, market, COSTS, BASE, "weekly")
        self.assertAlmostEqual(rows[0].net, -20)
        self.assertEqual(rows[0].exit_ns, at(176).value)
        self.assertEqual(skips, {"brake": 1, "weekly_dd": 1})
        self.assertEqual(rows[1].entry_ns, at(344).value)
        staged, _ = risk.replay(orders, market, COSTS, BASE, "staged")
        self.assertEqual(staged[1].entry_ns, at(200).value)

    def test_first_positive_exit_also_counts_when_still_underwater(self):
        market = tapes({8: FLAT, 9: (65, 66, 64, 65), 176: WIN, 178: WIN})
        orders = [order(8), order(176), order(178)]
        rows, skips = risk.replay(orders, market, COSTS, BASE, "weekly")
        self.assertEqual([t.reason for t in rows], ["SL_GAP", "TP"])
        self.assertEqual(skips, {"weekly_dd": 1})


if __name__ == "__main__":
    unittest.main()
