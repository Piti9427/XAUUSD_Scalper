"""R29 order metadata and legacy FX session parity on synthetic hourly bars."""

import unittest

import pandas as pd

from scripts.research.loop_tune import harvest_r28_grid as old
from scripts.research.loop_tune import harvest_r29_signals as fx
from tests.test_harvest_r27_signals import H, bars
from tests.test_harvest_r28_signals import sessions


def universe(frame):
    return {s: frame for s in ("USDJPY", "EURUSD", "AUDUSD", "GBPUSD")}


LONDON = ("off", "breakout", "off", "tight", "daily")


class AssemblyTests(unittest.TestCase):
    def test_exact_r28_distances_at_all_scales_and_source_retention(self):
        frame = sessions()
        frames = universe(frame)
        lo, hi = frame.index[0], frame.index[-1] + H
        available = old.observed(frames, lo, hi)
        for scale_key in (80, 90, 100, 110, 120):
            scale = scale_key / 100
            book = fx.prepare(frames, lo, hi, scale_key)
            groups = old.collect(frames, lo, hi, scale)
            self.assertEqual(book.coverage, old.coverage(groups, available, scale))
            self.assertEqual(len(book.coverage), 342)
            for profile in old.signals.PROFILES:
                expected = old.distances(groups, profile, scale)
                got = book.components(profile)
                self.assertIs(got, book.components(profile))
                self.assertEqual(set(expected), set(got))
                for key, orders in got.items():
                    self.assertEqual([o[:5] for o in orders], sorted(expected[key]))
                    self.assertEqual(bool(orders), key[1] != "off")
                    for order in orders:
                        self.assertEqual((order.session, order.rule), key)
                        self.assertIn(order.symbol, old.FX)
                        self.assertLess(pd.Timestamp(order.entry_ns, tz="UTC").hour, 16)
            for cfg in old.GRID[::169]:
                merged = book.orders(cfg)
                self.assertEqual(merged, sorted(merged))
                self.assertEqual(
                    [o[:5] for o in merged],
                    old.merge(old.distances(groups, cfg[3], scale), cfg[:3]),
                )

    def test_lagged_context_ignores_signal_and_executable_hours(self):
        opening, frame = bars()
        t = opening + 2 * H
        book = fx.prepare(universe(frame), t, t + H, 100)
        first = book.orders(LONDON)
        self.assertEqual([o.symbol for o in first], ["EURUSD", "USDJPY"])
        for o in first:
            self.assertEqual((o.atr_ratio, o.lag_close), (1, 100))
            self.assertEqual((o.entry_ns, o.sl, o.tp), (t.value, 1, 1.5))
        frame.loc[t - H, ["high", "close"]] = [123, 122]
        frame.loc[t:] *= 1.35
        self.assertEqual(fx.prepare(universe(frame), t, t + H, 100).orders(LONDON), first)
        frame.loc[opening, ["high", "close"]] = [101, 100.25]
        changed = fx.prepare(universe(frame), t, t + H, 100).orders(LONDON)[0]
        self.assertEqual(changed.lag_close, 100.25)
        self.assertAlmostEqual(changed.atr_ratio, (1 + 0.5 / 14) / (1 + 0.5 / 56))

    def test_short_history_keeps_direction_and_marks_missing_atr56(self):
        opening, frame = bars()
        t = opening + 2 * H
        book = fx.prepare(universe(frame.tail(30)), t, t + H, 100)
        self.assertIsNone(book.orders(LONDON)[0].atr_ratio)

    def test_missing_exact_open_is_visible_but_not_in_coverage(self):
        opening, frame = bars()
        t = opening + 2 * H
        frames = universe(frame)
        for pair in old.FX:
            frames[pair] = frame.drop(t)
        book = fx.prepare(frames, t, t + H, 100)
        self.assertEqual(len(book.orders(LONDON)), 2)
        row = book.coverage[old.SCHEDULES.index(LONDON[:3])]
        self.assertEqual((row["priced_weeks"], row["all_signal_weeks"]), (0, 1))
        self.assertEqual((row["EURUSD"], row["GBPUSD"]), (0, 1))
        gap = fx.prepare(universe(frame.drop(opening)), t, t + H, 100)
        self.assertEqual(gap.orders(LONDON), [])

    def test_dst_weekends_and_deadline(self):
        for day, uk, ny in (
            ("2018-03-09", 8, 13),
            ("2018-03-12", 8, 12),
            ("2018-03-26", 7, 12),
            ("2018-10-29", 8, 12),
            ("2018-11-05", 8, 13),
            ("2018-11-10", 8, 13),
        ):
            for session, opening in zip(old.signals.SESSIONS, (0, uk, ny), strict=True):
                t, frame = bars(f"{day} {opening:02d}:00")
                f = fx.features(frame, 100)
                self.assertEqual(f.at[t + 2 * H, "session"], session if t.weekday() < 5 else "")
                self.assertTrue(f.loc[f.index.hour >= 16, "session"].eq("").all())

    def test_unregistered_inputs_fail_closed(self):
        start, frame = bars()
        frames = universe(frame)
        for key in (1.0, 100.0, 99):
            with self.assertRaises(ValueError):
                fx.prepare(frames, start, start + H, key)
        for lo, hi in ((start, start), (start.tz_localize(None), start + H)):
            with self.assertRaises(ValueError):
                fx.prepare(frames, lo, hi, 100)
        with self.assertRaises(ValueError):
            fx.prepare({"USDJPY": frame}, start, start + H, 100)
        book = fx.prepare(frames, start, start + H, 100)
        for cfg in (("off", "off", "off", "tight", "daily"), (*LONDON[:4], "unknown")):
            with self.assertRaises(ValueError):
                book.orders(cfg)
        with self.assertRaises(ValueError):
            book.components("custom")
