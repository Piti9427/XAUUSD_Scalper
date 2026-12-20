"""Synthetic R26 reserve, single-position, execution and pacing tests."""

from dataclasses import replace
import math
import unittest

from scripts.research.loop_tune import harvest_r26_risk as risk
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS
from tests.test_harvest_r23_risk import COSTS, FLAT, LOSS, WIN, at, order, tapes
from tests.test_harvest_r25_portfolio import anchor, entries


def simulate(bars, orders, anchors=(), *, pace="daily", planned=8, scenario=BASE):
    trace = []
    amounts = {t.entry_ns: planned for t in anchors}
    rows, skips = risk.replay(
        orders, tapes(bars), COSTS, scenario, pace, anchors, amounts, trace=trace
    )
    return rows, skips, trace


class BudgetTests(unittest.TestCase):
    def test_ramp_uses_account_drawdown_and_smaller_realized_balance(self):
        for balance, expected in [(400, 0.04), (376, 0.025), (352, 0.01), (348, 0.01)]:
            self.assertAlmostEqual(risk.budget(balance, 400, 500, 500), expected * balance / 1.25)
        self.assertAlmostEqual(risk.budget(600, 600, 380, 400), 0.04 * 380 / 1.25)
        self.assertAlmostEqual(risk.budget(470, 500, 400, 400), 0.025 * 400 / 1.25)

    def test_reserve_applies_to_both_rooms_and_stops_at_fifteen_percent(self):
        for cash, expected in [(341, 0.8), (340, 0), (339, 0), (-1, 0)]:
            self.assertAlmostEqual(risk.budget(cash, 400, 400, 400), expected)
            self.assertAlmostEqual(risk.budget(400, 400, cash, 400), expected)
        for cash, peak in [(401, 400), (400, 0), (math.nan, 400), (400, math.inf)]:
            with self.assertRaises(ValueError):
                risk.budget(400, 400, cash, peak)

    def test_native_reserve_is_checked_but_not_stored(self):
        t = anchor(8, 10)
        for amount in (None, math.nan, math.inf, -1, 0, 12.81, 12.8):
            rows, skips, trace = simulate({8: WIN}, [order(8)], [t], planned=amount)
            self.assertEqual(trace[0]["allowance"], 12.8)
            if amount == 12.8:
                self.assertEqual(rows, [("native", replace(t, risk=12.8))])
                self.assertEqual(skips, {"intraday/busy_cooldown": 1})
            else:
                self.assertEqual(entries(rows), [("intraday", at(8).value)])
                self.assertEqual(
                    skips, {"native/cap" if amount == 12.81 else "native/unknown_risk": 1}
                )

    def test_stressed_friction_is_included_before_reserve(self):
        rows, _, trace = simulate({8: WIN}, [order(8, sl=12.3)])
        self.assertAlmostEqual(rows[0][1].risk, 12.7)
        self.assertEqual(trace[0]["decision"], "filled")
        rows, skips, _ = simulate({8: WIN}, [order(8, sl=12.3)], scenario=STRESS)
        self.assertEqual((rows, skips), ([], {"intraday/cap": 1}))


class ReplayTests(unittest.TestCase):
    def test_native_first_and_no_outcome_until_exact_cooldown(self):
        prefixes = []
        for net in (0, -20):
            rows, skips, trace = simulate(
                {10.5: WIN}, [order(h) for h in (8, 9, 10, 10.25, 10.5)], [anchor(8, net, 10)]
            )
            self.assertEqual(skips["intraday/busy_cooldown"], 4)
            prefixes.append(trace[0])
            self.assertEqual(entries(rows)[0], ("native", at(8).value))
            if net == 0:
                self.assertEqual(entries(rows)[1], ("intraday", at(10.5).value))
            else:
                self.assertEqual(skips["intraday/brake"], 1)
                self.assertEqual(len(trace), 1)
        self.assertEqual(prefixes[0], prefixes[1])

    def test_native_drawdown_cannot_resume_after_hard_room_is_exhausted(self):
        rows, skips, trace = simulate(
            {176: WIN, 344: WIN},
            [order(176), order(344)],
            [anchor(8, -60), anchor(200, 1000)],
            planned=1,
        )
        self.assertEqual(entries(rows), [("native", at(8).value)])
        self.assertEqual(skips, {"intraday/cap": 2, "native/cap": 1})
        self.assertTrue(all(r["allowance"] == 0 for r in trace[1:]))

    def test_sleeve_drawdown_cannot_be_refunded_by_native(self):
        rows, skips, trace = simulate(
            {176: FLAT, 177: (39, 40, 38, 39), 512: WIN},
            [order(176), order(512)],
            [anchor(8, 100), anchor(344, 500)],
            planned=1,
        )
        self.assertEqual(entries(rows)[-1], ("native", at(344).value))
        self.assertEqual(skips, {"intraday/cap": 1})
        self.assertLess(trace[-1]["sleeve"], 340)
        self.assertGreater(trace[-1]["balance"], 900)
        self.assertEqual(trace[-1]["allowance"], 0)

    def test_brakes_and_pacing_reset_and_only_fills_use_slots(self):
        for pace, expected in (("daily", [32, 56, 176]), ("weekly", [32, 176])):
            rows, skips, _ = simulate(
                {h: WIN for h in (32, 34, 56, 176)},
                [order(h, tp=5) for h in (31, 32, 34, 56, 176)],
                [anchor(8, -10)],
                pace=pace,
            )
            self.assertEqual(entries(rows[1:]), [("intraday", at(h).value) for h in expected])
            self.assertEqual(skips["intraday/no_open"], 1)
        rows, skips, _ = simulate(
            {8: LOSS, 56: WIN, 176: WIN},
            [order(8), order(56), order(176)],
            [anchor(10, 10), anchor(32, -5), anchor(80, 5)],
        )
        self.assertEqual(
            entries(rows),
            [("intraday", at(8).value), ("native", at(32).value), ("intraday", at(176).value)],
        )
        self.assertEqual(skips, {"native/brake": 2, "intraday/brake": 1})

    def test_profit_pacing_for_h1_only_then_all_locks_at_fifteen(self):
        for net in (0.005, 0.0051, 15):
            rows, _, _ = simulate({10: WIN}, [order(10)], [anchor(8, net), anchor(32, 1)])
            self.assertEqual(len(rows), 3 if net == 0.005 else 2 if net < 15 else 1)

    def test_no_h4_overnight_exception_and_no_unverified_symbols(self):
        rows, skips, _ = simulate({15: FLAT}, [order(15, side=-1)])
        self.assertEqual(rows[0][1].reason, "TIME")
        self.assertFalse(skips)
        with self.assertRaisesRegex(ValueError, "unverified"):
            risk.replay(
                [order(8)],
                tapes({8: WIN}),
                {"XAUUSD": replace(COSTS["XAUUSD"], verified=False)},
                BASE,
                "daily",
            )
        with self.assertRaises(ValueError):
            risk.replay([], {}, COSTS, BASE, "unknown")


if __name__ == "__main__":
    unittest.main()
