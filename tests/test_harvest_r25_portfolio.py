"""Synthetic R25 single-position research portfolio and realized-cash checks."""

from dataclasses import replace
import math
import unittest

from scripts.research.loop_tune import harvest_r25_portfolio as portfolio
from scripts.research.loop_tune.harvest_r21 import Trade
from scripts.research.loop_tune.harvest_r24_risk import budget
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS
from tests.test_harvest_r23_risk import COSTS, FLAT, LOSS, WIN, at, order, tapes


def anchor(hour, net, exit_hour=None):
    end = hour + 1 if exit_hour is None else exit_hour
    return Trade(at(hour).value, at(end).value, "5751", 1, net, 0.0, "CLOSE")


def simulate(bars, *, h4=(), intra=(), anchors=(), scenario=BASE, policy="gentle", pace="daily"):
    trace = []
    rows, skips = portfolio.replay(
        h4,
        intra,
        tapes(bars),
        COSTS,
        scenario,
        policy,
        pace,
        anchors,
        {trade.entry_ns: 12.0 for trade in anchors},
        trace=trace,
    )
    return rows, skips, trace


def entries(rows):
    return [(leg, trade.entry_ns) for leg, trade in rows]


class SinglePositionTests(unittest.TestCase):
    def test_tie_priority_and_trace(self):
        for anchors, winner in (([anchor(8, 5)], "native"), ([], "h4")):
            rows, skips, trace = simulate(
                {8: WIN}, h4=[order(8)], intra=[order(8)], anchors=anchors
            )
            self.assertEqual(entries(rows), [(winner, at(8).value)])
            self.assertEqual(sum(skips.values()), len(anchors) + 1)
            self.assertEqual([r["leg"] for r in trace if r["decision"] == "filled"], [winner])
            for field in ("when", "symbol", "leg", "balance", "peak", "allowance", "decision"):
                self.assertIn(field, trace[0])

    def test_unknown_nonpositive_or_excessive_native_risk_never_enters(self):
        original = anchor(8, 100)
        for risk in (None, {}, 0.0, -1.0, math.nan, math.inf, 41.0):
            with self.subTest(risk=risk):
                risks = (
                    risk if risk is None or isinstance(risk, dict) else {original.entry_ns: risk}
                )
                rows, skips = portfolio.replay(
                    [], [], {}, COSTS, BASE, "gentle", "daily", [original], risks
                )
                self.assertEqual(rows, [])
                self.assertEqual(sum(skips.values()), 1)

    def test_anchor_does_not_preempt_open_h4_and_cooldown_includes_all_legs(self):
        bars = {8: FLAT, 9: WIN, 10.25: WIN, 10.5: WIN}
        rows, skips, _ = simulate(
            bars,
            h4=[order(8), order(10.5)],
            intra=[order(10.25)],
            anchors=[anchor(9, 100), anchor(10, 100)],
        )
        self.assertEqual(entries(rows), [("h4", at(8).value), ("h4", at(10.5).value)])
        self.assertEqual(sum(skips.values()), 3)

    def test_future_anchor_pnl_never_selects_earlier_or_busy_orders(self):
        original = anchor(8, 2, 12)
        prefixes = []
        for net in (2, -8):
            rows, _, trace = simulate(
                {6: WIN, 9: WIN, 11: WIN, 12.5: WIN},
                h4=[order(6), order(9), order(12.5)],
                intra=[order(11)],
                anchors=[replace(original, net=net)],
            )
            prefixes.append([r for r in trace if r["when"] < at(12).value])
            self.assertEqual(entries(rows[:2]), [("h4", at(6).value), ("native", at(8).value)])
            self.assertEqual(len(rows), 3 if net > 0 else 2)
        self.assertEqual(prefixes[0], prefixes[1])

    def test_replay_uses_realized_peak_and_registered_ramps(self):
        for policy in ("gentle", "balanced"):
            rows, _, trace = simulate(
                {32: WIN}, h4=[order(32)], anchors=[anchor(8, -10)], policy=policy
            )
            self.assertEqual(len(rows), 2)
            self.assertEqual((trace[-1]["balance"], trace[-1]["peak"]), (390.0, 400.0))
            self.assertAlmostEqual(trace[-1]["allowance"], budget(policy, 390, 400, 390, 400))


class BrakeTests(unittest.TestCase):
    def test_loss_day_then_two_loss_week_halts_every_leg_until_reset(self):
        rows, _, _ = simulate(
            {8: LOSS, 11: WIN, 56: WIN, 176: WIN},
            h4=[order(8), order(56)],
            intra=[order(11), order(176)],
            anchors=[anchor(10, 5), anchor(32, -2), anchor(80, 5)],
        )
        self.assertEqual(
            entries(rows),
            [("h4", at(8).value), ("native", at(32).value), ("intraday", at(176).value)],
        )

    def test_profit_lock_reaches_fifteen_then_resets(self):
        rows, _, _ = simulate(
            {10: WIN, 12: WIN, 176: WIN},
            h4=[order(10), order(12), order(176)],
            anchors=[anchor(8, 5), anchor(32, 1)],
        )
        self.assertEqual(
            entries(rows),
            [("native", at(8).value), ("h4", at(10).value), ("h4", at(176).value)],
        )

    def test_intraday_only_stops_above_half_cent(self):
        for pace in ("daily", "weekly"):
            for net in (0.005, 0.0051):
                rows, _, _ = simulate(
                    {10: WIN}, intra=[order(10)], anchors=[anchor(8, net)], pace=pace
                )
                self.assertEqual(len(rows), 2 if net == 0.005 else 1)

    def test_intraday_pacing_counts_fills_and_allows_fresh_week(self):
        # After the first intraday win the book still trails by $5 that week.
        for pace, filled in (("daily", [32, 56, 176]), ("weekly", [32, 176])):
            rows, _, _ = simulate(
                {h: WIN for h in (32, 34, 56, 176)},
                intra=[order(h, tp=5) for h in (31, 32, 34, 56, 176)],
                anchors=[anchor(8, -10)],
                pace=pace,
            )
            self.assertEqual(entries(rows[1:]), [("intraday", at(h).value) for h in filled])

    def test_cost_stress_changes_admission_and_charges_missing_flat_swap(self):
        for scenario, admitted, swap, friction in ((BASE, 1, -3, 0.4), (STRESS, 0, -3.9, 0.6)):
            rows, _, _ = simulate({8: WIN}, h4=[order(8, sl=23.5)], scenario=scenario)
            self.assertEqual(len(rows), admitted)
            # Wed 14:00 to 21:00 UTC. The 16:00 exit quote is missing.
            rows, _, _ = simulate({62: FLAT, 69: FLAT}, intra=[order(62)], scenario=scenario)
            self.assertEqual(len(rows), 1)
            trade = rows[0][1]
            self.assertTrue(trade.late_flat)
            self.assertAlmostEqual(trade.swap, swap)
            self.assertAlmostEqual(trade.net, swap - friction)
