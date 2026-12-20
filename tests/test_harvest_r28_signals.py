"""Synthetic R28 local opening clocks and closed-bar information boundaries."""

from itertools import product
import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r27_signals as london
from scripts.research.loop_tune import harvest_r28_signals as fx
from tests.test_harvest_r27_signals import H, bars


def sessions():
    """Give every session breakout, retest, rejection and fade examples before both cuts."""
    index = pd.date_range("2018-06-04", "2018-06-15 20:00", freq="h", tz="UTC")
    price = 100 + 0.05 * np.arange(len(index))
    frame = pd.DataFrame(
        dict(open=price - 0.1, high=price + 0.5, low=price - 0.5, close=price), index=index
    )
    for hour in (0, 7, 12):
        start = pd.Timestamp("2018-06-11", tz="UTC") + hour * H
        for offset, candle in (
            (1, [0, 1.25, -0.1, 1]),
            (2, [0.8, 1.5, 0.4, 1.2]),
            (25, [-0.3, 0.4, -1, 0.3]),
            (49, [0.3, 0.4, -0.4, -0.3]),
        ):
            opening = start + (offset // 24) * 24 * H
            frame.loc[start + offset * H] = frame.at[opening, "close"] + np.array(candle)
    return frame


class SessionTests(unittest.TestCase):
    def test_utc_entries_at_both_dst_transitions_and_mismatched_weeks(self):
        for date, uk, us in (
            ("2018-03-09", 8, 13),
            ("2018-03-12", 8, 12),
            ("2018-03-26", 7, 12),
            ("2018-10-26", 7, 12),
            ("2018-10-29", 8, 12),
            ("2018-11-05", 8, 13),
        ):
            with self.subTest(date=date):
                _, frame = bars(date + " 12:00")
                day = pd.Timestamp(date, tz="UTC")
                rows = fx.features(frame, 1.0)
                today = rows.loc[rows.index.normalize() == day]
                self.assertEqual(str(today.index.tz), "UTC")
                for name, opening, count in (
                    ("tokyo", 0, 4),
                    ("london", uk, 4),
                    ("new_york", us, 2 if us == 12 else 1),
                ):
                    selected = today[today.session == name]
                    self.assertEqual(
                        list(selected.index.hour), list(range(opening + 2, opening + 2 + count))
                    )
                    self.assertTrue(
                        selected.opening_high.eq(frame.at[day + opening * H, "high"]).all()
                    )
                    self.assertTrue(
                        selected.opening_low.eq(frame.at[day + opening * H, "low"]).all()
                    )
                self.assertTrue(today.loc[day + 16 * H :, list(fx.RULES)].eq(0).all().all())

    def test_new_york_eleven_local_retest_only_before_utc_deadline(self):
        for when, expected in (("2018-06-15 12:00", 1), ("2018-01-12 13:00", 0)):
            start, frame = bars(when)
            rows = fx.features(frame, 1.0)
            self.assertEqual(rows.at[start + 2 * H, "breakout"], 1)
            self.assertEqual(rows.at[start + 3 * H, "retest"], expected)

    def test_missing_open_or_intermediate_bar_and_weekend(self):
        for hour, length in ((0, 4), (7, 4), (12, 2)):
            start, frame = bars(f"2018-06-15 {hour:02d}:00")
            for missing in (start, start + H):
                rows = fx.features(frame.drop(index=missing), 1.0)
                after = rows.loc[start + 2 * H : start + (length + 1) * H]
                self.assertFalse(after.empty)
                self.assertTrue(after.session.eq("").all())
                self.assertTrue(after.opening_high.isna().all())
                self.assertTrue(after[list(fx.RULES)].eq(0).all().all())
        start, frame = bars("2018-06-16 12:00")
        self.assertTrue(fx.features(frame, 1.0).loc[start.normalize() :].session.eq("").all())

    def test_mirrored_rules_and_lagged_atr(self):
        start, frame = bars("2018-06-15 00:00")
        frame.loc[start + 4 * H] = [100.3, 100.4, 99.55, 99.7]
        mirror = 200 - frame
        mirror[["high", "low"]] = mirror[["low", "high"]]
        for scale in fx.SCALES:
            source = fx.features(frame, scale)
            flipped = fx.features(mirror, scale)
            expected = {
                "breakout": 1,
                "drive": 1,
                "continuation": 1,
                "retest": 1,
                "rejection": 1,
                "fade": -1,
            }
            for rule, sign in expected.items():
                self.assertIn(sign, source.loc[start + 2 * H : start + 5 * H, rule].values)
            pd.testing.assert_frame_equal(flipped[list(fx.RULES)], -source[list(fx.RULES)])
            shock = frame.copy()
            shock.loc[start + H, "high"] = 150
            rows = fx.features(shock, scale)
            self.assertEqual(rows.at[start + 2 * H, "atr"], 1.0)
            self.assertAlmostEqual(rows.at[start + 2 * H, "buffer"], 0.1 * scale)
            self.assertGreater(rows.at[start + 3 * H, "atr"], 1.0)

    def test_london_signals_match_r27_in_all_scales(self):
        frame = sessions()
        for scale in fx.SCALES:
            previous = london.features(frame, scale)
            current = fx.features(frame, scale)
            actual = current[list(london.RULES)].where(current.session.eq("london"), 0)
            pd.testing.assert_frame_equal(actual, previous[list(london.RULES)], check_exact=True)

    def test_ny_open_and_intraday_perturbation_and_truncation(self):
        for when in ("2018-06-15 12:00", "2018-01-12 13:00"):
            start, frame = bars(when)
            original = fx.features(frame, 1.0)
            for cut in (start, start + H, start + 2 * H, start + 3 * H):
                expected = original.loc[:cut]
                truncated = fx.features(frame.loc[frame.index < cut], 1.0)
                pd.testing.assert_frame_equal(expected, truncated, check_exact=True)
                for factor in (1.35, 0.65):
                    shocked = frame.copy()
                    shocked.loc[cut:] *= factor
                    pd.testing.assert_frame_equal(
                        expected, fx.features(shocked, 1.0).loc[:cut], check_exact=True
                    )

    def test_original_gate_has_coverage_on_all_session_rules(self):
        checks = fx.causality_gate(sessions())
        cuts = ("2018-06-15T12:00:00+00:00", "2018-06-14T13:00:00+00:00")
        self.assertEqual(len(checks), 20)
        self.assertEqual(
            {(r["scale"], r["cut"], r["factor"]) for r in checks},
            set(product(fx.SCALES, cuts, (1.35, 0.65))),
        )
        for row in checks:
            self.assertEqual(row["diffs"], 0)
            self.assertEqual(
                set(row["counts"]), {f"{s}/{k}" for s, k in product(fx.SESSIONS, fx.RULES)}
            )
            self.assertTrue(all(row["counts"].values()), row)
