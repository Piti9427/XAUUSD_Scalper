"""R33 gold M15 sleeve: grid, pricer branches, book rules, causality and IS access."""

import os
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_native as N
from scripts.research.loop_tune import r33_causality as C
from scripts.research.loop_tune import r33_fill as F
from scripts.research.loop_tune import r33_joint as J
from scripts.research.loop_tune import r33_screen as R
from scripts.research.loop_tune import r33_signals as S

M = F.MINUTE
T0 = pd.Timestamp("2018-06-12 08:00", tz="UTC").value  # a Tuesday


def tape(closes, start=T0):
    """Synthetic M1 tape: open = previous close, high/low 0.05 around."""
    c = np.asarray(closes, float)
    o = np.concatenate([[c[0]], c[:-1]])
    px = np.stack([o, np.maximum(o, c) + 0.05, np.minimum(o, c) - 0.05, c], axis=1)
    times = start + np.arange(len(c), dtype=np.int64) * M
    return times, px


def one(times, px, side, sl, tp, hold=8 * F.HOUR, fri=True):
    bt = np.unique(times - times % F.BAR)
    return F.path_one(
        0,
        side,
        sl,
        tp,
        99.0,
        99.0,
        False,
        False,
        hold,
        fri,
        False,
        times,
        px,
        bt,
        np.ones(len(bt)),
        F.SPREAD,
        F.SLIP,
    )


class Grid(unittest.TestCase):
    def test_size(self):
        cfg = S.configs()
        self.assertEqual(len(cfg), 2688)
        self.assertEqual(len(S.variants()), 112)
        self.assertEqual(len({c.key for c in cfg}), 2688)

    def test_scaling(self):
        p = dict(S.scaled((("N", 20), ("k", 1.5), ("regime", "all")), 1.2))
        self.assertEqual((p["N"], p["regime"]), (24, "all"))
        self.assertAlmostEqual(p["k"], 1.8)
        p = dict(S.scaled((("m", 0.0), ("w", np.inf), ("p", 0.3)), 0.8))
        self.assertEqual(p["m"], 0.0)
        self.assertTrue(np.isinf(p["w"]))
        self.assertAlmostEqual(p["p"], 0.24)

    def test_friday_cut(self):
        tue = pd.Timestamp("2018-06-12 08:00", tz="UTC").value
        fri = pd.Timestamp("2018-06-15 20:00", tz="UTC").value
        self.assertEqual(F.friday_cut(tue), fri)
        self.assertEqual(F.friday_cut(fri), fri + 7 * F.DAY)


class Pricer(unittest.TestCase):
    def test_buy_target(self):
        times, px = tape(np.linspace(1000, 1010, 200))
        ex, kn, why, entry, xp = one(times, px, 1, 2.0, 1.0)
        self.assertEqual(F.REASONS[why], "tp")
        self.assertAlmostEqual(entry, 1000 + F.SPREAD + F.SLIP)
        self.assertAlmostEqual(xp, entry + 2.0)

    def test_sell_stop_with_slip_and_spread(self):
        times, px = tape(np.linspace(1000, 1010, 200))
        ex, kn, why, entry, xp = one(times, px, -1, 2.0, 1.0)
        self.assertEqual(F.REASONS[why], "sl")
        self.assertAlmostEqual(entry, 1000 - F.SLIP)
        self.assertAlmostEqual(xp, entry + 2.0 + F.SLIP)

    def test_adverse_gap_fills_at_open(self):
        c = np.full(50, 1000.0)
        c[10:] = 990.0
        times, px = tape(c)
        px[10, 0] = 990.0
        ex, kn, why, entry, xp = one(times, px, 1, 2.0, 3.0)
        self.assertEqual((F.REASONS[why], ex, kn), ("sl", times[10], times[10]))
        self.assertAlmostEqual(xp, 990.0 - F.SLIP)

    def test_time_exit_at_bucket_close(self):
        times, px = tape(np.full(2000, 1000.0))
        ex, kn, why, entry, xp = one(times, px, 1, 5.0, 3.0, hold=2 * F.HOUR)
        self.assertEqual(F.REASONS[why], "max_hold")
        self.assertEqual(kn, times[0] + 2 * F.HOUR)
        self.assertEqual(ex, times[0] + 2 * F.HOUR - M)
        # Entry one minute into a bucket: the first bucket close >= entry + 2h is 10:15.
        ex, kn, why, entry, xp = one(times[1:], px[1:], 1, 5.0, 3.0, hold=2 * F.HOUR)
        self.assertEqual(kn, times[0] + 2 * F.HOUR + F.BAR)

    def test_hold_8h_from_13utc_has_no_rollover(self):
        start = pd.Timestamp("2018-06-12 13:00", tz="UTC").value
        times, px = tape(np.full(700, 1000.0), start)
        ex, kn, why, entry, xp = one(times, px, 1, 5.0, 3.0, hold=8 * F.HOUR)
        self.assertEqual(kn, pd.Timestamp("2018-06-12 21:00", tz="UTC").value)
        self.assertEqual(F.rollovers(start, ex, 2), 0)

    def test_friday_flat(self):
        start = pd.Timestamp("2018-06-15 18:00", tz="UTC").value
        times, px = tape(np.full(400, 1000.0), start)
        ex, kn, why, entry, xp = one(times, px, 1, 5.0, 3.0, hold=24 * F.HOUR)
        self.assertEqual(F.REASONS[why], "fri_flat")
        self.assertEqual(kn, pd.Timestamp("2018-06-15 20:00", tz="UTC").value)

    def test_early_close_friday_carries_to_monday(self):
        fri = pd.Timestamp("2015-11-27 17:30", tz="UTC").value
        mon = pd.Timestamp("2015-11-30 00:00", tz="UTC").value
        t1, p1 = tape(np.full(75, 1000.0), fri)  # last minute 18:44
        t2, p2 = tape(np.full(60, 1000.0), mon)
        times = np.concatenate([t1, t2])
        px = np.concatenate([p1, p2])
        ex, kn, why, entry, xp = one(times, px, 1, 5.0, 3.0, hold=96 * F.HOUR)
        self.assertEqual(F.REASONS[why], "fri_flat")
        self.assertEqual(kn, mon + F.BAR)

    def test_late_when_unresolved(self):
        times, px = tape(np.full(30, 1000.0))
        self.assertEqual(F.REASONS[one(times, px, 1, 5.0, 3.0)[2]], "late")


class Book(unittest.TestCase):
    def _run(self, dec, ex, net, sl=None, mult=1, engine_cap=True):
        n = len(dec)
        dec = np.asarray(dec, np.int64)
        ex = np.asarray(ex, np.int64)
        sl = np.full(n, 3.0) if sl is None else np.asarray(sl, float)
        return F.book(
            dec,
            dec,
            ex,
            ex + M,
            np.zeros(n, np.int8),
            sl,
            np.asarray(net, float),
            np.zeros(n),
            mult,
            False,
            engine_cap,
        )

    def test_single_position_and_cooldown(self):
        h = F.HOUR
        taken, _ = self._run(
            [T0, T0 + h, T0 + 2 * h + 10 * M, T0 + 3 * h],
            [T0 + 2 * h, T0 + 2 * h, T0 + 3 * h - M, T0 + 4 * h],
            [1.0, 1.0, 1.0, 1.0],
        )
        # #1 blocked by the open position, #2 inside the 30-minute cooldown.
        self.assertEqual(taken.tolist(), [True, False, False, True])

    def test_risk_cap(self):
        taken, _ = self._run([T0], [T0 + M], [1.0], sl=[39.95], engine_cap=False)
        self.assertFalse(taken[0])
        taken, _ = self._run([T0], [T0 + M], [1.0], sl=[19.9], mult=2, engine_cap=False)
        self.assertTrue(taken[0])

    def test_daily_stop(self):
        h = F.HOUR
        taken, net = self._run(
            [T0, T0 + 2 * h, T0 + 4 * h], [T0 + h, T0 + 3 * h, T0 + 5 * h], [-25.0, -16.0, 5.0]
        )
        self.assertEqual(taken.tolist(), [True, True, False])

    def test_engine_cap_is_stricter(self):
        # (sl + 0.44) * 1 = 12.94 > allowance 12.8 at $400 with no DD; native cap allows it.
        dec = np.array([T0])
        ex = np.array([T0 + M])
        args = (
            dec,
            dec,
            ex,
            ex + M,
            np.zeros(1, np.int8),
            np.array([12.5]),
            np.array([1.0]),
            np.zeros(1),
            1,
            False,
        )
        self.assertFalse(F.book(*args, True)[0][0])
        self.assertTrue(F.book(*args, False)[0][0])
        self.assertAlmostEqual(F.allowance(400.0, 400.0, 15), 12.8)

    def test_stress_surcharge(self):
        n = 1
        taken, net = F.book(
            np.array([T0]),
            np.array([T0]),
            np.array([T0 + M]),
            np.array([T0 + 2 * M]),
            np.zeros(n, np.int8),
            np.array([3.0]),
            np.array([2.0]),
            np.array([-0.4725]),
            2,
            True,
        )
        self.assertAlmostEqual(net[0], (2.0 - 0.4725) * 2 - 0.22 - 0.30 * 0.945)


class JointContract(unittest.TestCase):
    def test_sleeve_event_fields(self):
        d = pd.Timestamp("2018-06-12 10:15", tz="UTC").value
        o = np.zeros(1, S.ORDER_DTYPE)
        o["decision"], o["side"], o["sl"], o["tp"], o["hold"] = d, 1, 6.0, 1.5, 8 * S.HOURS
        fills = (
            np.array([d + M]),
            np.array([d + 3 * F.HOUR]),
            np.array([d + 3 * F.HOUR + M]),
            np.array([1], np.int8),
            np.array([9.0]),
            np.array([-0.4725]),
        )
        ends = np.array([d - F.HOUR, d - F.BAR, d + F.HOUR], np.int64)
        saved = (R.member_orders, J.h1_ratio)
        R.member_orders = lambda members, scale: (o, fills)
        J.h1_ratio = lambda: (np.array([0.5, 1.3, 9.0]), ends)
        try:
            for cost, f in (("base", 0.44), ("stress", 0.24 * 1.5 + 0.2 * 1.5)):
                ev = J.sleeve_events([None], 1.0, cost, 2)
                e = ev[0]
                self.assertEqual(
                    (e["t"], e["decision"], e["ex"], e["known"]),
                    (d + M, d, d + 3 * F.HOUR, d + 3 * F.HOUR + M),
                )
                self.assertEqual(
                    (e["sym"], e["side"], e["guard"], e["session"], e["invalid"]), (0, 1, 0, 3, 0)
                )
                self.assertAlmostEqual(e["risk"], (6.0 + f) * 2)
                self.assertAlmostEqual(e["est"], (6.0 + f) * 2)
                self.assertAlmostEqual(e["stretch"], 1.0 - 1.0 + min(1, abs(np.log2(1.3))), 6)
                net = (9.0 - 0.4725) * 2
                if cost == "stress":
                    net -= 0.22 + 0.30 * 0.4725 * 2
                self.assertAlmostEqual(e["net"], net)
            self.assertEqual(J.sleeve_events([None], 1.0, "base", 1, invalid=True)[0]["invalid"], 1)
        finally:
            R.member_orders, J.h1_ratio = saved


@unittest.skipUnless(os.environ.get("XAUUSD_TEST_R33_IS") == "1", "R33 IS requires owner GO")
class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = N._minutes()
        cls.b, cls.f, cls.x = S.build(cls.m)

    def test_is_only(self):
        lo, hi = R.LO, R.HI
        idx = self.m.index.asi8
        self.assertTrue(((idx >= lo) & (idx < hi)).all())

    def test_orders_inside_rules(self):
        cache = {}
        for cfg in S.configs()[::97]:
            o = S.orders(self.x, cfg, 1.0, cache)
            d = pd.DatetimeIndex(o["decision"], tz="UTC")
            self.assertTrue((o["decision"] > R.LO).all() and (o["decision"] < R.HI).all())
            hr = d.hour + d.minute / 60
            self.assertTrue((hr < 21).all())
            self.assertFalse(((d.dayofweek == 4) & (hr >= 18)).any())
            self.assertTrue((d.dayofweek < 5).all())
            self.assertEqual(len(set(d.floor("D"))), len(d))
            self.assertTrue(np.isin(o["side"], (-1, 1)).all())
            self.assertTrue((0.44 / o["sl"] <= 0.12 + 1e-12).all())

    def test_prefix_invariance_and_leaks(self):
        base = C.all_orders(self.x)
        cut = pd.Timestamp("2018-06-15 12:07", tz="UTC")
        for mode in ("x1.35", "delete", "insert"):
            got = C.all_orders(S.build(C.perturb(self.m, cut, mode))[2])
            cases, violations, leak, first = C.compare(base, got, cut.value)
            self.assertGreater(cases, 900)
            self.assertEqual(violations, 0, first)
        flagged = dict.fromkeys(C.LEAKS, 0)
        for cut_s in (
            "2018-06-15 12:00",
            "2019-08-07 14:45",
            "2016-03-15 07:00",
            "2019-04-17 17:00",
        ):
            cut = pd.Timestamp(cut_s, tz="UTC")
            for mode in ("x1.35", "x0.65"):
                got = C.all_orders(S.build(C.perturb(self.m, cut, mode))[2])
                _, _, leak, _ = C.compare(base, got, cut.value)
                for k in C.LEAKS:
                    flagged[k] += leak[k]
        self.assertTrue(all(v > 0 for v in flagged.values()), flagged)

    def test_no_d1_signal_before_publication(self):
        x = self.x
        first_valid = x.index[np.isfinite(x["d1dir"].to_numpy())][0]
        self.assertGreater(first_valid, pd.Timestamp("2015-04-01", tz="UTC"))
        cache = {}
        for cfg in S.configs():
            p = cfg.p
            uses_d1 = (
                p.get("regime") == "notrend"
                or p.get("trend") == "d1"
                or p.get("filter") == "d1"
                or p.get("dirf") == "d1"
            )
            if not uses_d1 or cfg.tp != 1.0 or cfg.hold_h != 8:
                continue
            o = S.orders(x, cfg, 1.0, cache)
            if len(o):
                self.assertGreater(o["decision"].min(), first_valid.value)

    def test_is_end_cutoff(self):
        cache = {}
        for cfg in S.configs()[::53]:
            o = S.orders(self.x, cfg, 1.0, cache)
            self.assertTrue((o["decision"] + o["hold"] + 15 * F.MINUTE < S.IS_LAST).all())

    def test_fill_parity_anchor(self):
        p = C.fill_parity()
        self.assertTrue(p["passed"], p)


class Placebo(unittest.TestCase):
    def test_placebo_deterministic(self):
        d = np.arange(400, dtype=np.int64) * 900 * 10**9 + 1_420_070_400 * 10**9
        a = R.placebo_side(3, d)
        b = R.placebo_side(3, d)
        self.assertTrue(0.4 < (a == 1).mean() < 0.6)
        self.assertTrue(np.array_equal(a, b))
        self.assertFalse(np.array_equal(a, R.placebo_side(4, d)))
        self.assertTrue(np.array_equal(a[5:9], R.placebo_side(3, d[5:9])))


if __name__ == "__main__":
    unittest.main()
