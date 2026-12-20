"""Synthetic R24 portfolio budgets and point-in-time realization of the frozen anchor."""

import unittest

from scripts.research.loop_tune import harvest_r22 as prior
from scripts.research.loop_tune import harvest_r24_risk as risk
from scripts.research.loop_tune.harvest_r21 import Trade
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS
from tests.test_harvest_r23_risk import COSTS, FLAT, LOSS, WIN, at, order, tapes

RAMPS = {"gentle": (0.025, 0.22), "balanced": (0.015, 0.18), "early": (0.01, 0.14)}


def anchor(hour, net):
    return Trade(at(hour - 0.1).value, at(hour).value, "5751", 1, net, 0.0, "CLOSE")


def simulate(orders, bars, anchors=(), policy="balanced", scenario=BASE):
    trace = []
    rows, skips = risk.replay(orders, tapes(bars), COSTS, scenario, policy, anchors, trace=trace)
    return rows, skips, trace


class BudgetTests(unittest.TestCase):
    def test_combined_drawdown_linear_ramps_and_floors(self):
        for policy, (floor, threshold) in RAMPS.items():
            for dd in (0, threshold / 2, threshold - 1e-6, threshold, threshold + 1e-6, 0.21):
                with self.subTest(policy=policy, dd=dd):
                    # Large combined equity makes the ramp visible up to the hard room limit.
                    equity = 1000 * (1 - dd)
                    rate = 0.06 + (floor - 0.06) * min(1, dd / threshold)
                    expected = min(400 * rate, max(0, equity - 780))
                    self.assertAlmostEqual(risk.budget(policy, 400, 400, equity, 1000), expected)

    def test_normalize_by_smaller_book_without_spending_anchor_gains(self):
        for policy in RAMPS:
            self.assertAlmostEqual(risk.budget(policy, 400, 400, 4000, 4000), 24)
            self.assertAlmostEqual(risk.budget(policy, 800, 800, 400, 400), 24)
            # The ramp sees combined DD, not standalone DD.
            self.assertAlmostEqual(risk.budget(policy, 360, 400, 450, 450), 21.6)
            for b, c in ((400, 400), (401, 500), (600, 410)):
                self.assertLessEqual(risk.budget(policy, b, b, c, c), 0.1 * min(b, c))

    def test_each_book_independently_limits_22_percent_planned_room(self):
        for policy in RAMPS:
            for balance, room in ((313, 1), (312, 0), (300, 0)):
                self.assertAlmostEqual(risk.budget(policy, balance, 400, 500, 500), room)
                self.assertAlmostEqual(risk.budget(policy, 500, 500, balance, 400), room)


class PortfolioTests(unittest.TestCase):
    def test_anchor_exit_at_order_time_invisible_until_next_order(self):
        orders = [order(8, sl=20), order(10)]
        rows, skips, trace = simulate(orders, {8: WIN, 10: WIN}, [anchor(8, -80)])
        self.assertEqual([r.entry_ns for r in rows], [at(8).value])
        self.assertEqual(skips, {"cap": 1})
        self.assertEqual(trace[0]["combined"], 400)
        self.assertEqual(trace[0]["allowance"], 24)
        self.assertEqual(trace[1]["balance"], 410)
        self.assertEqual(trace[1]["combined"], 330)
        self.assertEqual(trace[1]["combined_peak"], 400)

    def test_deleting_or_perturbing_future_anchor_outcomes_preserves_prefix(self):
        orders = [order(8), order(10)]
        bars = {8: WIN, 10: WIN}
        prefix = [anchor(7, -12)]
        expected = simulate(orders, bars, prefix)
        for factor in (0.65, 1.35, -1):
            suffix = [anchor(10, -90 * factor), anchor(12, 120 * factor)]
            self.assertEqual(simulate(orders, bars, prefix + suffix), expected)

    def test_equal_exits_apply_5751_first_then_b_for_portfolio_peak(self):
        # At 09:00, +40 (5751) precedes -5.1 (XAUUSD) by symbol.
        _, _, trace = simulate([order(8), order(32)], {8: LOSS, 32: WIN}, [anchor(9, 40)])
        self.assertEqual(trace[1]["peak"], 400)
        self.assertAlmostEqual(trace[1]["balance"], 394.9)
        self.assertAlmostEqual(trace[1]["combined"], 434.9)
        self.assertEqual(trace[1]["combined_peak"], 440)

    def test_merge_exits_in_time_order_between_sparse_b_orders(self):
        # +40 anchor, -20 anchor, +10 B, -15 anchor. Peak must include the first gain.
        anchors = [anchor(9, 40), anchor(10, -20), anchor(12, -15)]
        _, _, trace = simulate([order(8), order(14)], {8: FLAT, 9: FLAT, 10: WIN, 14: WIN}, anchors)
        self.assertEqual(trace[1]["combined_peak"], 440)
        self.assertEqual(trace[1]["combined"], 415)
        self.assertEqual(trace[1]["peak"], 410)

    def test_busy_and_cooldown_hide_b_outcome_until_first_eligible_time(self):
        orders = [order(h) for h in (8, 9, 10, 11, 11.25, 11.5)]
        first = []
        for future in (WIN, LOSS):
            rows, skips, trace = simulate(orders, {8: FLAT, 9: FLAT, 10: future, 11.5: WIN})
            first.append(trace[0])
            self.assertEqual(rows[0].exit_ns, at(11).value)
            self.assertEqual(skips["busy_cooldown"], 4)
            self.assertEqual(trace[0]["symbol"], "XAUUSD")
            self.assertEqual(trace[0]["balance"], 400)
            if future == WIN:
                self.assertEqual(trace[1]["when"], at(11.5).value)
                self.assertEqual(trace[1]["balance"], 410)
                self.assertEqual(trace[1]["combined"], 410)
            else:
                self.assertEqual(len(trace), 1)
                self.assertEqual(skips["brake"], 1)
        self.assertEqual(first[0], first[1])

    def test_anchor_gain_does_not_fund_oversized_b_order_or_change_b_brakes(self):
        for policy in RAMPS:
            rows, skips, trace = simulate(
                [order(8, sl=41), order(10)], {8: WIN, 10: WIN}, [anchor(7, 3600)], policy
            )
            self.assertEqual([r.entry_ns for r in rows], [at(10).value])
            self.assertEqual(skips, {"cap": 1})
            self.assertEqual(trace[0]["combined"], 4000)
            self.assertEqual(trace[0]["allowance"], 24)

    def test_preserve_daily_halt_two_loss_weekly_brake_profit_lock_and_stress(self):
        hours = [8, 9, 10, 32, 56, 176, 178, 180]
        orders = [order(h) for h in hours]
        bars = {h: LOSS if h < 100 else WIN for h in hours}
        for scenario in (BASE, STRESS):
            expected = prior.replay("B", orders, tapes(bars), COSTS, scenario, "g6")
            self.assertEqual(expected[1], {"busy_cooldown": 1, "brake": 3})
            for policy in RAMPS:
                rows, skips, trace = simulate(orders, bars, policy=policy, scenario=scenario)
                self.assertEqual((rows, skips), expected)
                self.assertEqual([x["when"] for x in trace], [r.entry_ns for r in rows])


if __name__ == "__main__":
    unittest.main()
