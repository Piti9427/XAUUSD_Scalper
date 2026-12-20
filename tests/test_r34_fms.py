"""R34 FMS regression tests. Generated prices and surprises only."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_native as N
from scripts.research.loop_tune import r34_fms as B
from scripts.research.loop_tune.r34_events import Event


START = pd.Timestamp("2018-06-13 18:00", tz="UTC")  # Wednesday
M = B.F.MINUTE


def fixture(start=START, count=2000, atr=2.5):
    index = pd.date_range(start, freq="min", periods=count)
    px = 1010 + np.sin(np.arange(count) / 100) * 3
    m = pd.DataFrame(dict(open=px, high=px + 0.05, low=px - 0.05, close=px), index=index)
    f = pd.DataFrame({"atr": atr}, index=index[::15])
    return m, f


def event(offset=0, x=0.01, kind="scheduled", start=START):
    at = start + pd.Timedelta(minutes=offset)
    return Event(
        kind,
        at.tz_convert("America/New_York"),
        at.value,
        x,
        0.0 if kind == "minutes" else -x,
        x / 2,
    )


def orders(tape, events, cid=0, scale=1.0, seed=None):
    return B.orders_and_fills(tape, events, cid, scale, seed)[0]


class FmsOrders(unittest.TestCase):
    def test_grid_and_sets(self):
        self.assertEqual(len(B.configs()), 144)
        self.assertEqual(len(set(B.configs())), 144)
        self.assertEqual({cfg.tp for cfg in B.configs()}, {1.5, 1e9})
        events = [
            event(),
            event(30, -0.005, "unscheduled"),
            event(60, 0.02, "minutes"),
            event(90, 0.02, "CPI"),
            event(120, 0.02, "NFP"),
            event(start=pd.Timestamp("2020-03-15 21:00", tz="UTC")),
        ]
        self.assertEqual(B._fomc_indices(events), [0, 1, 2])
        tape = B.market(*fixture())
        self.assertEqual(orders(tape, events)["side"].tolist(), [-1, 1])
        self.assertEqual(orders(tape, events, 72)["side"].tolist(), [-1, 1, -1])
        np.testing.assert_array_equal(orders(tape, events, 24), orders(tape, events, 96))

    def test_threshold_rounded_before_comparison_and_not_scaled(self):
        tape = B.market(*fixture())
        events = [
            event(i * 15, z)
            for i, z in enumerate([0.0000004, -0.0000006, 0.0099994, 0.0099996, -0.01])
        ]
        self.assertEqual(orders(tape, events)["side"].tolist(), [1, -1, -1, 1])
        for scale in B.S.SCALES:
            o = orders(tape, events, 12, scale)
            self.assertEqual(o["side"].tolist(), [-1, 1])
            self.assertAlmostEqual(o["sl"][0], 5 * scale)
            self.assertEqual(o["tp"][0], 1.5)
            self.assertEqual(o["hold"][0], B.F.HOUR)

    def test_strict_decision_inclusive_deadline_and_no_retry(self):
        m, f = fixture()
        # T+20 is itself a bar close, so the earliest legal decision is :45.
        events = [event(10)]
        for drop, offsets in (([], [45]), ([2], [60]), ([2, 3], [])):
            tape = B.market(m, f.drop(f.index[drop]))
            self.assertEqual(
                orders(tape, events)["decision"].tolist(), [START.value + k * M for k in offsets]
            )
        for bad in (np.nan, np.inf, 0.0, -1.0, 1.0):
            f.iloc[2, 0] = bad
            self.assertEqual(len(orders(B.market(m, f), events)), 0)

    def test_utc_bans_friday_and_end_cutoff(self):
        for stamp, count in (
            ("2018-06-13 20:30", 0),
            ("2018-06-13 20:15", 1),
            ("2018-06-15 17:30", 0),
            ("2018-06-15 17:15", 1),
            ("2018-06-16 14:00", 0),
            ("2020-12-31 20:15", 0),
            ("2020-12-31 20:00", 1),
        ):
            start = pd.Timestamp(stamp, tz="UTC")
            tape = B.market(*fixture(start, 60))
            self.assertEqual(len(orders(tape, [event(start=start)])), count, stamp)

    def test_quote_and_swap(self):
        m, f = fixture()
        for gap, quoted in ((1, True), (2, False)):
            tape = B.market(m.drop(m.index[30 : 30 + gap]), f)
            o, paths = B.orders_and_fills(tape, [event(x=-0.01)], 4, 1.0)
            self.assertEqual(paths[3][0] >= 0, quoted)
            if quoted:
                self.assertEqual(paths[0][0], START.value + 31 * M)
                self.assertAlmostEqual(paths[5][0], 3 * B.F.SWAP_BUY)
                base, stress = (B.R.evaluate(o, paths, 1, k)[0] for k in B.R.COSTS)
                self.assertAlmostEqual(stress[2], base[2] - 0.22 - 0.3 * abs(paths[5][0]))

    def test_joint_absolute_side_preserves_orders(self):
        tape = B.market(*fixture())
        events = [event(), event(90, -0.02)]
        real = orders(tape, events)
        for seed in range(3435, 3445):
            x = orders(tape, events, seed=seed)
            expected = real.copy()
            expected["side"] = B.R.placebo_side(seed, real["decision"])
            np.testing.assert_array_equal(x, expected)

    def test_order_prefix_ignores_future_surprises_and_entry_bar_prices(self):
        m, _ = fixture(START - pd.Timedelta(days=1))
        m["high"] += 2.0
        m["low"] -= 2.0
        decision = START + pd.Timedelta(minutes=30)

        def prefix(prices, second):
            features = N.features(N._bars(prices), strict=False)
            o = orders(B.market(prices, features), [event(), event(20, second)])
            return o[o["decision"] <= decision.value]

        real = prefix(m, 0.01)
        self.assertEqual(len(real), 1)
        # T+20 of the second event is still in the future. This M1 open can
        # affect execution but must never influence the order at the same time.
        m.loc[decision:] *= 1.25
        np.testing.assert_array_equal(prefix(m, -0.01), real)
        np.testing.assert_array_equal(prefix(m[m.index < decision], 0.0), real)


class FmsSelection(unittest.TestCase):
    def test_late_path_aborts_real_and_placebo_before_scoring(self):
        tape = B.market(*fixture(count=50))
        with TemporaryDirectory() as out, self.assertRaisesRegex(ValueError, "late"):
            B._direct(tape, [event()], Path(out))
        with self.assertRaisesRegex(ValueError, "late"):
            B._draw_books(tape, [event(300)], np.array([[event().tape_ns]]))

    def test_full_grid_and_both_placebo_populations(self):
        # Alternating Wednesdays offer a second set of synthetic decision dates.
        # A duplicate date draw is deliberate here: it must not be deduplicated.
        dates = pd.date_range("2016-01-06 18:00", periods=202, freq="W-WED", tz="UTC")
        kinds = ["scheduled"] * 47 + ["unscheduled"] * 6 + ["minutes"] * 48
        sample = [
            event(start=d, kind=k, x=0.012 if i % 2 else -0.01)
            for i, (d, k) in enumerate(zip(dates[::2], kinds, strict=True))
        ]
        shuffled = np.tile(dates[1::2].as_unit("ns").asi8, (1000, 1))
        idx = (dates.as_unit("ns").asi8[:, None] + np.arange(105) * 15 * M).ravel()
        opens = pd.to_datetime(idx, unit="ns", utc=True)
        prices = pd.DataFrame(1000.0, index=opens, columns=["open", "high", "low", "close"])
        features = pd.DataFrame({"atr": 2.5}, index=opens)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = B.run(prices, features, sample, shuffled, out)
            json.dumps(result, allow_nan=False)
            grid = pd.read_csv(out / "fms_screen.csv")
            self.assertEqual(len(grid), 144 * 5 * 2 * 2 * 2)
            self.assertFalse(grid.duplicated(["config", "scale", "mult", "cost", "cap"]).any())
            self.assertTrue((grid.swap < 0).any())
            counts = pd.read_csv(out / "fms_placebo.csv").kind.value_counts().to_dict()
            self.assertEqual(counts, {"real": 1, "sign": 1000, "date": 1000})
            self.assertFalse(result["k1"]["pass"])
            self.assertEqual(result["joint_candidates"], [])

    def test_cached_books_match_direct_replays_including_both_placebos(self):
        tape = B.market(*fixture(count=3200))
        events = [event(75, -0.02), event(0, 0.012, "minutes"), event(150, 0.005)]
        new_dates = np.array([[event(i).tape_ns for i in (1440, 1485, 0)]])
        cached = B._draw_books(tape, events, new_dates)
        coins = B._signs(1, len(events))[0]
        flipped = [
            replace(e, UST2Y=e.UST2Y * s, MP1=e.MP1 * s, ED4=e.ED4 * s)
            for e, s in zip(events, coins)
        ]
        shifted = [replace(e, tape_ns=t) for e, t in zip(events, new_dates[0])]
        for draw, sample in enumerate([events, flipped, shifted]):
            for cid in (0, 4, 25, 63, 72, 85, 120, 143):
                row = cached.iloc[draw * 144 + cid]
                for scale in B.S.SCALES:
                    o, r = B.orders_and_fills(tape, sample, cid, scale)
                    for cost in B.R.COSTS:
                        direct, _ = B.R.evaluate(o, r, 1, cost)
                        for name in B.S1_FIELDS:
                            key = name, f"{cost}_{scale:.2f}"
                            if key in row:
                                self.assertEqual(row[key], direct[B.R.FIELDS.index(name)])

    def test_k1_requires_six_strict_wins_and_uses_990th(self):
        stats = pd.DataFrame(
            {
                "kind": ["real"] + ["sign"] * 1000 + ["date"] * 1000,
                "s1": [2] + [1] * 2000,
                "center_share": [0.5] + [0.4] * 2000,
                "best_min_net": [990.0] + list(range(1000)) * 2,
            }
        )
        result = B._cutoffs(stats)
        self.assertTrue(result["pass"])
        self.assertEqual(result["date"]["p99"]["best_min_net"], 989.0)
        for name in B.STATS:
            for kind in ("sign", "date"):
                copy = stats.copy()
                copy.loc[copy.kind == kind, name] = stats.at[0, name]
                self.assertFalse(B._cutoffs(copy)["pass"])
        with self.assertRaises(ValueError):
            B._cutoffs(stats.iloc[:-1])

    def test_e1_is_per_config_and_retests_s1_at_mult2(self):
        rows = []
        for cid in range(4):
            for mult in B.R.MULTS:
                for cost in B.R.COSTS:
                    for scale in B.S.SCALES:
                        taken = 59 if (cid, mult) in ((0, 1), (1, 2)) else 60
                        net = 196.41 if cost == "base" else 210.18
                        if mult == 1 or cid == 2:
                            net -= 0.01
                        rows.append(
                            dict(
                                config=cid,
                                mult=mult,
                                cost=cost,
                                scale=scale,
                                taken=taken,
                                net=net,
                                early=10.0,
                                recent=net - 10.0,
                                late=0,
                                pos_weeks=10,
                                dd_pct=15.0,
                            )
                        )
        wide = B.A.wide(pd.DataFrame(rows))
        self.assertEqual(B._selection(wide, False)[1], [])
        self.assertEqual(B._selection(wide, True)[1], [(3, 2)])
