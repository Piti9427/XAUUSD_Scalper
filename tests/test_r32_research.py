"""R32 unit, parity and causality tests. Synthetic data plus small real IS samples."""

import os
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r22 as r22
from scripts.research.loop_tune import r32_causality as C
from scripts.research.loop_tune import r32_fill as F
from scripts.research.loop_tune import r32_signals as S
from scripts.research.loop_tune.harvest_r21 import DAY, HOUR
from scripts.research.loop_tune.weekly_challengers import BASE, STRESS, SymbolCost, split_bounds

KIT = Path(__file__).resolve().parents[1].parent / "c22-weekly-loop-tune"


def synthetic(seed=0, start="2015-01-05", hours=24 * 60, drop=()):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=hours, freq="h", tz="UTC")
    idx = idx[(idx.weekday < 5)]
    frames = {}
    for k, base in zip(S.INPUTS, (1.1, 110.0, 1.3, 0.7, 1200.0)):
        r = rng.normal(0, 0.0015, len(idx)).cumsum()
        c = base * np.exp(r)
        o = np.r_[c[0], c[:-1]]
        h = np.maximum(o, c) * (1 + rng.uniform(0, 0.001, len(idx)))
        low = np.minimum(o, c) * (1 - rng.uniform(0, 0.001, len(idx)))
        f = pd.DataFrame({"open": o, "high": h, "low": low, "close": c}, index=idx.as_unit("ns"))
        if k in drop:
            f = f.drop(f.index[100:130])
        frames[k] = f
    return frames


class TestGrid(unittest.TestCase):
    def test_exact_size(self):
        cf = S.configs()
        self.assertEqual(len(cf), 7695)
        counts = pd.Series([c.family for c in cf]).value_counts().to_dict()
        self.assertEqual(
            counts, {"CS": 3888, "GLD": 1458, "TPD": 729, "OXT": 648, "PDS": 486, "ASR": 486}
        )
        self.assertEqual(len({c.key for c in cf}), 7695)

    def test_scaling(self):
        p = S.scaled((("L", 3), ("thr", 1.0), ("mode", "mom")), 0.8)
        self.assertEqual(p, {"L": 2, "thr": 0.8, "mode": "mom"})
        self.assertEqual(S.scaled((("N", 50),), 1.2)["N"], 60)


class TestRollovers(unittest.TestCase):
    def test_matches_reference(self):
        from scripts.research.loop_tune.harvest_r21 import rollovers

        t0 = pd.Timestamp("2016-03-01", tz="UTC").value
        for a in range(0, 24 * 9, 5):
            for b in range(a, a + 24 * 9, 7):
                self.assertEqual(
                    F.rollovers(t0 + a * HOUR, t0 + b * HOUR, 2),
                    rollovers(t0 + a * HOUR, t0 + b * HOUR, 2),
                )


class TestFillParity(unittest.TestCase):
    def test_synthetic_parity_all_branches(self):
        frames = synthetic(1)
        f = frames["EURUSD"]
        lo, hi = f.index[0], f.index[-1] + pd.Timedelta(hours=1)
        tape = r22.make_tape(f, lo, hi)
        cost = SymbolCost("EURUSD", 6e-5, 2.5e-5, -0.058, 0.0, 100000.0)
        rng = np.random.default_rng(3)
        t = f.index[rng.integers(0, len(f) - 1, 400)].as_unit("ns").asi8
        o = np.zeros(400, dtype=S.ORDER_DTYPE)
        o["t"] = np.sort(t)
        o["side"] = rng.choice([-1, 1], 400)
        o["sl"] = rng.uniform(2e-4, 4e-3, 400)
        o["tp"] = o["sl"] * rng.choice([1.0, 1.5, 2.0], 400)
        seen = set()
        for sc in (BASE, STRESS):
            r = F.fill_orders(o, tape, cost, sc)
            for k in range(400):
                ref = r22.fill(
                    "A",
                    int(o["t"][k]),
                    int(o["side"][k]),
                    float(o["sl"][k]),
                    float(o["tp"][k]),
                    tape,
                    cost,
                    sc,
                    1e8,
                    1e7,
                )
                if isinstance(ref, str):
                    self.assertEqual(F.SKIP_NAMES[int(r[0][k])], ref)
                    seen.add(ref)
                else:
                    self.assertEqual(int(r[0][k]), F.OK)
                    self.assertEqual(int(r[1][k]), ref.exit_ns)
                    self.assertAlmostEqual(r[2][k], ref.net, places=12)
                    self.assertEqual(F.REASONS[r[4][k]], ref.reason)
                    self.assertAlmostEqual(r[5][k], ref.risk, places=12)
                    seen.add(ref.reason)
        self.assertTrue({"SL", "TP", "TIME", "friction", "session"} <= seen, seen)

    def test_sequential_cooldown(self):
        t = np.array([0, 10, 40, 100]) * 60 * 10**9
        ex = np.array([20, 30, 60, 120]) * 60 * 10**9
        st = np.zeros(4, np.int8)
        st[1] = F.FRICTION
        taken = F.take_sequential(t, st, ex, HOUR // 2)
        self.assertEqual(taken.tolist(), [True, False, False, True])


class TestCausalitySynthetic(unittest.TestCase):
    def setUp(self):
        self.frames = synthetic(5, start="2018-05-01", hours=24 * 80, drop=("GBPUSD",))
        self.cfgs = C.unique_signal_configs()[::9]

    def test_prefix_invariance(self):
        cut = pd.Timestamp("2018-06-15 12:00", tz="UTC")
        v, n = C.check(self.frames, self.cfgs, cutoffs=(cut,))
        self.assertGreater(n, 0)
        self.assertEqual(v, [])

    def test_deleting_rest_of_day_keeps_morning_orders(self):
        # Regression: prior-day levels once depended on the current day being complete.
        cut = pd.Timestamp("2018-06-15 06:00", tz="UTC")
        cfgs = [c for c in C.unique_signal_configs() if c.family in ("PDS", "TPD")]
        v, n = C.check(self.frames, cfgs, cutoffs=(cut,), modes=("delete",))
        self.assertGreater(n, 0)
        self.assertEqual(v, [])

    def test_leak_fixture_flagged(self):
        cut = pd.Timestamp("2018-06-15 12:00", tz="UTC")
        cfg = S.Config("OXT", (("confirm", 0), ("k", 2.0)), "both", "all", 1.0, 1.0)
        v, _ = C.check(
            self.frames, [cfg], cutoffs=(cut,), modes=("x1.35", "x0.65"), side_fn=C.leaking_side
        )
        self.assertTrue(v)

    def test_gap_never_pulls_later_bar(self):
        f = self.frames["GBPUSD"]
        z = S.vol_z(S.base_features(f), 6)
        gap_end = f.index[100]  # first bar after the dropped block
        # A 6-hour lag across the 30-hour hole is undefined, never filled from later bars.
        self.assertTrue(np.isnan(z.loc[gap_end]))

    def test_cross_index_requires_all_inputs(self):
        feats = S.features(self.frames)
        idx = S.common_index(feats, S.FX4)
        missing = self.frames["EURUSD"].index.difference(self.frames["GBPUSD"].index)
        self.assertTrue(len(missing) > 0)
        self.assertEqual(len(idx.intersection(missing)), 0)


class TestAccess(unittest.TestCase):
    def test_access_guard(self):
        from scripts.research.loop_tune.harvest_r29_data import check_access

        with self.assertRaises(PermissionError):
            check_access("oos")


@unittest.skipUnless(os.environ.get("XAUUSD_TEST_R32_IS") == "1", "R32 IS requires owner GO")
class TestRealIS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts.research.loop_tune.harvest_r29_data import load_window

        cls.frames, cls.costs, _, _ = load_window(KIT)
        cls.feats = S.features(cls.frames)
        cls.lo, cls.hi = split_bounds("is")

    def test_real_parity_sample(self):
        tapes = {p: r22.make_tape(self.frames[p], self.lo, self.hi) for p in S.PRICED}
        cf = S.configs()
        rng = np.random.default_rng(11)
        n = 0
        for ci in rng.choice(len(cf), 12, replace=False):
            for pair in S.PRICED:
                o = S.orders(pair, self.feats, cf[ci], 1.0, self.lo, self.hi)
                r = F.fill_orders(o, tapes[pair], self.costs[pair], STRESS)
                for k in range(len(o)):
                    ref = r22.fill(
                        "A",
                        int(o["t"][k]),
                        int(o["side"][k]),
                        float(o["sl"][k]),
                        float(o["tp"][k]),
                        tapes[pair],
                        self.costs[pair],
                        STRESS,
                        1e8,
                        1e7,
                    )
                    n += 1
                    if isinstance(ref, str):
                        self.assertEqual(F.SKIP_NAMES[int(r[0][k])], ref)
                    else:
                        self.assertAlmostEqual(r[2][k], ref.net, places=12)
                        self.assertEqual(int(r[1][k]), ref.exit_ns)
        self.assertGreater(n, 100)

    def test_orders_inside_is_and_sessions(self):
        cf = S.configs()[::97]
        for c in cf:
            for pair in S.PRICED:
                o = S.orders(pair, self.feats, c, 1.0, self.lo, self.hi)
                if not len(o):
                    continue
                self.assertTrue((o["t"] >= self.lo.value).all() and (o["t"] < self.hi.value).all())
                hours = (o["t"] // HOUR) % 24
                a, b = S.WINDOWS[c.window]
                self.assertTrue(((hours >= a) & (hours <= b)).all())
                days = o["t"] // DAY
                key = pd.DataFrame({"d": days, "s": o["session"]})
                self.assertFalse(key.duplicated().any())


if __name__ == "__main__":
    unittest.main()
