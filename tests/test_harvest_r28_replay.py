"""Synthetic exact parity for repeated R28 standalone paths against R26."""

from dataclasses import replace
import unittest

from scripts.research.loop_tune import harvest_r26_risk as reference
from scripts.research.loop_tune.harvest_r28_replay import Replay
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost
from tests.test_harvest_r23_risk import FLAT, LOSS, WIN, at, tapes

EUR, JPY = "EURUSD", "USDJPY"
COSTS = {
    EUR: SymbolCost(EUR, 0.2, 0.1, -1, 0, 100),
    JPY: SymbolCost(JPY, 0.2, 0.1, 0, -0.5, 10000, quote="JPY"),
}


def order(h, sym=EUR, sl=5.0, side=1, tp=10.0):
    return at(h).value, sym, side, sl, tp


def market(bars):
    return dict.fromkeys(COSTS, tapes(bars)["XAUUSD"])


class ReplayTests(unittest.TestCase):
    def parity(self, data, paths):
        for scenario in (BASE, STRESS):
            engine = Replay(data, COSTS, scenario)
            for pace in ("daily", "weekly"):
                for path in paths + paths[::-1]:
                    expected = reference.replay(path, data, COSTS, scenario, pace)
                    self.assertEqual(engine.replay(iter(path), pace), expected)

    def test_caps_rechecked_in_both_directions(self):
        data = market({8: LOSS, 176: WIN, 344: WIN, 512: LOSS})
        # A cached 12 USD risk passes at the initial peak but fails after a loss.
        target = order(176, sl=11.6)
        first, after_loss = [target], [order(8), target]
        self.parity(data, [first, after_loss, after_loss + [order(344), order(512)]])
        self.parity(data, [after_loss, first])
        replay = Replay(data, COSTS, BASE)
        self.assertEqual(replay.replay(first, "daily")[1], {})
        self.assertEqual(replay.replay(after_loss, "daily")[1], {"intraday/cap": 1})

    def test_same_time_conflict_cooldown_gap_and_weekly_brakes(self):
        conflict = (100, 150, 50, 100)
        data = market(
            {
                8: conflict,
                9: WIN,
                10: WIN,
                32: FLAT,
                33: LOSS,
                56: WIN,
                176: FLAT,
                177: (70, 71, 69, 70),
                200: WIN,
                344: WIN,
            }
        )
        path = [
            order(8),
            order(8, JPY),
            order(9),
            order(10),
            order(32),
            order(56),
            order(176),
            order(200),
            order(344),
        ]
        self.parity(data, [path, path[1:], path[4:], [order(8, JPY, side=-1), order(32)]])
        rows, skips = Replay(data, COSTS, BASE).replay(path, "daily")
        self.assertEqual(rows[0][1].reason, "SL")
        self.assertEqual(skips["intraday/busy_cooldown"], 2)
        self.assertIn("SL_GAP", [t.reason for _, t in rows])

    def test_late_time_swap_and_entry_rejections(self):
        data = market({8: FLAT, 32: FLAT, 55: WIN, 176: FLAT, 178: FLAT, 183: FLAT})
        path = [order(7), order(8, sl=1), order(8, JPY, side=-1), order(32), order(55), order(176)]
        self.parity(data, [path, path[1:], path[3:], [order(16), order(176, JPY, side=-1)]])
        rows, skips = Replay(data, COSTS, STRESS).replay(path, "daily")
        self.assertTrue(rows[0][1].late_flat)
        self.assertEqual(rows[0][1].swap, -0.65)
        self.assertEqual(skips["intraday/no_open"], 1)
        self.assertEqual(skips["intraday/friction"], 1)

    def test_snapshot_isolation_and_invalid_inputs(self):
        data = market({8: WIN, 32: LOSS})
        data[EUR] = replace(data[EUR], ohlc=data[EUR].ohlc.copy())
        replay = Replay(data, COSTS, BASE)
        data[EUR].ohlc[0] = LOSS
        self.assertEqual(replay.replay([order(8)], "weekly")[0][0][1].reason, "TP")
        with self.assertRaisesRegex(ValueError, "chronological"):
            replay.replay([order(32), order(8)], "daily")
        with self.assertRaisesRegex(ValueError, "unverified"):
            Replay(data, {EUR: replace(COSTS[EUR], verified=False)}, BASE).replay(
                [order(8)], "daily"
            )
        with self.assertRaisesRegex(ValueError, "pace"):
            replay.replay([], "unknown")
        with self.assertRaisesRegex(ValueError, "OHLC"):
            Replay(market({8: (100, 101, 99, 1)}), COSTS, BASE)
