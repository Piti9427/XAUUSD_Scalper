"""Synthetic replay checks. No market/portfolio history opened here."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_native as n

T = pd.Timestamp("2018-01-03 20:00", tz="UTC")
NS = T.value


def trade(entry=NS, hold=12, side=1):
    return n.Gold(
        entry,
        side,
        1,
        3.0,
        entry + hold * n.HOUR,
        entry + hold * n.HOUR + n.MINUTE,
        "tp",
        12.0,
        0.0,
        entry,
        "B",
    )


def frame():
    return pd.DataFrame(
        [
            dict(
                entry_time=T,
                exit_time=T + pd.Timedelta(hours=12),
                direction="BUY",
                mult=1.0,
                why="tp",
                net_usd=12.0,
                swap=0.0,
            )
        ]
    )


class NativeTest(unittest.TestCase):
    def test_skip_releases_otherwise_hidden_entry(self):
        a = trade()
        b = trade(NS + 2 * n.HOUR)
        self.assertEqual(n.native_control((a, b)), (a,))
        self.assertEqual(n.native_control((b,)), (b,))
        self.assertEqual(
            n.native_control(
                (
                    replace(
                        a, exit_ns=b.entry_ns - n.MINUTE // 2, known_ns=b.entry_ns + n.MINUTE // 2
                    ),
                    b,
                )
            )[0].entry_ns,
            NS,
        )

    def test_postloss_guard_lasts_across_midnight(self):
        a = replace(trade(hold=1), net=-1.0)
        b = trade(NS + 5 * n.HOUR)
        self.assertEqual(n.native_control((a, b)), (a,))
        self.assertEqual(len(n.native_control((a, replace(b, side=-1)))), 2)
        self.assertEqual(n.native_control((a, replace(b, leg="A", side=-1))), (a,))
        self.assertEqual(len(n.native_control((a, trade(NS + 9 * n.HOUR)))), 2)

    def test_open_and_delayed_quotes(self):
        t = np.array([NS - 2 * n.MINUTE, NS + n.MINUTE, NS + 4 * n.MINUTE])
        self.assertEqual(n.quote_index(t, NS), 1)
        self.assertIsNone(n.quote_index(t, NS + 2 * n.MINUTE))
        self.assertIsNone(n.quote_index(t, NS + 5 * n.MINUTE))
        self.assertEqual(n.quote_index(t, NS + 4 * n.MINUTE), 2)

    def test_stop_first_wednesday_swap_and_knowledge(self):
        t = np.array([NS, NS + n.HOUR])
        prices = np.array([[100.0, 101.0, 99.0, 100.0], [100.0, 130.0, 90.0, 101.0]])
        signal = n.Signal(NS, 1, 2, 3.0, "B")
        g = n.price(signal, 0, t, prices, {NS: 1.0, NS + n.HOUR: 1.0}, -0.4725)
        self.assertEqual(g.reason, "sl")
        self.assertEqual(g.known_ns, g.exit_ns + n.MINUTE)
        self.assertAlmostEqual(g.swap, -0.4725 * 3 * 2)
        self.assertAlmostEqual(g.net, -6.2 + g.swap)
        prices[1, 0] = 95.0
        gap = n.price(signal, 0, t, prices, {NS: 1.0, NS + n.HOUR: 1.0}, -0.4725)
        self.assertAlmostEqual(gap.net, (95 - 0.1 - 100.34) * 2 + gap.swap)
        self.assertEqual(gap.known_ns, gap.exit_ns)
        legacy = n.price(signal, 0, t, prices, {NS: 1.0, NS + n.HOUR: 1.0}, -0.4725, archived=True)
        self.assertAlmostEqual(legacy.net, g.net)
        self.assertLess(gap.net, legacy.net)

    def test_no_terminal_fill_from_future_knowledge(self):
        t = np.array([NS])
        prices = np.array([[100.0, 101.0, 99.0, 100.0]])
        self.assertRaises(
            ValueError, n.price, n.Signal(NS, 1, 1, 3.0, "B"), 0, t, prices, {NS: 1.0}, -0.4725
        )

    def test_per_field_disagreement(self):
        g = trade()
        self.assertTrue(n.compare(frame(), (g,))["matched"])
        for k, v in dict(
            exit_ns=g.exit_ns + 1, side=-1, mult=2, reason="sl", net=10.0, swap=-0.4725
        ).items():
            with self.subTest(k=k):
                self.assertFalse(n.compare(frame(), (replace(g, **{k: v}),))["matched"])
        self.assertFalse(n.compare(frame(), ())["matched"])
        self.assertFalse(n.compare(frame(), (g, g))["matched"])

    def test_veto_uses_only_matching_preentry_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "diag.csv"
            header = b"year,leg,side,entry_ms,mult,atr_m15,sl_atr,exit_type\n"
            row = f"2018,B,BUY,{NS // 10**6},1,1.5,3,".encode() + b"\xff\n"
            path.write_bytes(header + b"2012,B,BUY,1325376000000,\xff\n" + row)
            with patch.object(n, "DIAG", path):
                self.assertEqual(n.veto_is(frame())[0].sl, 4.5)
                digest = n.veto_digest(frame())
                modified = frame().assign(net_usd=-100.0)
                self.assertEqual(n.veto_digest(modified), digest)
                path.write_bytes(header + row + row)
                self.assertRaises(ValueError, n.veto_is, frame())

    def test_strict_higher_timeframe_availability(self):
        s = pd.Series(
            [1.0, 2.0], index=pd.date_range("2018-01-03 18:00", periods=2, tz="UTC", freq="h")
        )
        bar = pd.DatetimeIndex([T - pd.Timedelta(minutes=15), T])
        self.assertEqual(n.published(s, "1h", bar).tolist(), [1.0, 2.0])

    def test_signal_features_prefix(self):
        idx = pd.date_range(T - pd.Timedelta(days=65), periods=96 * 70, tz="UTC", freq="15min")
        v = 1200 + np.random.default_rng(90).normal(size=len(idx)).cumsum()
        bars = pd.DataFrame(dict(open=v, high=v + 1, low=v - 1, close=v), index=idx)
        original = n.features(bars, strict=True)
        bars.loc[T:] *= 1.35
        changed = n.features(bars, strict=True)
        pd.testing.assert_frame_equal(
            original.loc[:T].iloc[:-1], changed.loc[:T].iloc[:-1], check_exact=True
        )
