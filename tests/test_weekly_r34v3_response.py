"""A price peak alone cannot validate even a known synthetic clock."""

from dataclasses import replace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r34_events as E


def fixture():
    events = []
    frames = []
    for dt, kind in (
        ("2018-03-14 14:00", "scheduled"),
        ("2018-06-13 08:30", "CPI"),
        ("2019-03-13 08:30", "NFP"),
        ("2019-06-12 14:00", "scheduled"),
    ):
        et = pd.Timestamp(dt, tz=E.NY)
        t = int(E.utc_to_tape(pd.DatetimeIndex([et]))[0].value)
        events.append(E.Event(kind, et, t))
        offset = np.arange(-95, 96)
        index = pd.to_datetime(t + offset * E.MINUTE, unit="ns", utc=True)
        frames.append(
            pd.DataFrame(
                {k: 100.0 + (offset >= 0) for k in ("open", "high", "low", "close")}, index=index
            )
        )
    return pd.concat(frames), tuple(events)


class Concentration(unittest.TestCase):
    def test_known_one_minute_error_and_unrelated_jump_can_both_pass(self):
        m, events = fixture()
        self.assertTrue(E.alignment_qa(m, events)["passed"])
        shifted = tuple(replace(e, tape_ns=e.tape_ns + E.MINUTE) for e in events)
        self.assertTrue(E.alignment_qa(m, shifted)["passed"])
        unrelated = tuple(replace(e, tape_ns=e.tape_ns + 60 * E.MINUTE) for e in events)
        for e in unrelated:
            m.loc[pd.Timestamp(e.tape_ns, tz="UTC") :, "close"] += 4.0
        self.assertTrue(E.alignment_qa(m, unrelated)["passed"])

    def test_perfect_clock_can_fail_even_with_immediate_move(self):
        m, events = fixture()
        for e in events:
            m.loc[pd.Timestamp(e.tape_ns + 6 * E.MINUTE, tz="UTC") :, "close"] += 2.0
        self.assertFalse(E.alignment_qa(m, events)["passed"])
        from scripts.research.loop_tune import r34v3_response as R

        result = R.measure(
            m, events, E.alignment_qa(m, events), np.tile([e.tape_ns for e in events], (3, 1))
        )
        self.assertEqual(result["groups"]["all"]["bins"]["late"], 4)
        self.assertFalse(result["passed"])
        self.assertEqual(result["groups"]["all"]["date_reference"]["at_least"], 3)

    def test_real_offsets_must_reproduce_every_v2_row(self):
        from scripts.research.loop_tune import r34v3_response as R

        m, events = fixture()
        receipt = E.alignment_qa(m, events)
        draws = np.tile([e.tape_ns for e in events], (3, 1))
        self.assertTrue(R.measure(m, events, receipt, draws)["passed"])
        receipt["events"][0]["offset_90"] = 1
        with self.assertRaises(ValueError):
            R.measure(m, events, receipt, draws)

    def test_keep_missing_and_all_precise_bins(self):
        from scripts.research.loop_tune import r34v3_response as R

        m, events = fixture()
        t = events[0].tape_ns
        m = m.loc[np.abs(m.index.as_unit("ns").asi8 - t) > 10 * E.MINUTE]
        receipt = E.alignment_qa(m, events)
        draws = np.tile([e.tape_ns + 60 * E.MINUTE for e in events], (9, 1))
        result = R.measure(m, events, receipt, draws)
        row = result["groups"]["all"]
        self.assertEqual((row["events"], row["hits"], row["bins"]["missing"]), (4, 3, 1))
        self.assertEqual(row["date_reference"]["at_least"], 0)
        self.assertFalse(result["passed"])
        self.assertEqual(
            R.bins([None, -10, -3, -2, -1, 0, 1, 2, 3, 10]),
            dict(missing=1, early=2, before=2, on_time=1, after=2, late=2),
        )

    def test_control_uses_real_weekday_dates_and_all_columns_in_order(self):
        from scripts.research.loop_tune import r34v3_response as R

        m, events = fixture()
        events = events[:1] + (replace(events[0], kind="minutes"),) + events[1:]
        draws = np.tile([e.tape_ns for e in events], (5, 1))
        draws[:, 1] += 30 * E.MINUTE
        draws[1:, 2] += 60 * E.MINUTE
        q = E.alignment_qa(m, events)
        row = R.measure(m, events, q, draws)["groups"]["all"]
        self.assertEqual(row["date_reference"]["at_least"], 1)
        self.assertEqual(row["date_reference"]["fallback_events"], 16)
        with patch.object(E, "shuffle_dates", return_value=draws):
            with self.assertRaises(ValueError):
                R.audit(m, events, q)


class ImmediateMove(unittest.TestCase):
    def test_midrank_does_not_compare_against_fallback_or_missing_control(self):
        from scripts.research.loop_tune import r34v3_response as R

        # One hit. One later peak with a large immediate move. One missing
        # minute. One observed move without any usable reference date.
        peaks = np.array([0.0, 6.0, np.nan, -4.0])
        returns = np.array(
            [
                [2.0, 5.0, np.nan, 1.0],
                [1.0, 1.0, 1.0, 1.0],
                [2.0, 2.0, 1.0, np.nan],
                [3.0, 5.0, 1.0, 1.0],
                [2.0, np.nan, 1.0, 1.0],
            ]
        )
        fallback = np.array(
            [
                [False, False, False, True],
                [False, False, False, False],
                [False, True, False, True],
                [True, False, False, True],
            ]
        )
        ranks = R.immediate(returns, peaks, fallback)
        self.assertEqual(ranks["all"]["events"], 4)
        self.assertEqual(ranks["all"]["missing_t_pair"], 1)
        self.assertEqual(ranks["all"]["no_reference"], 1)
        self.assertEqual(ranks["all"]["ranked"], 2)
        self.assertEqual(ranks["hit"]["median_rank"], 0.5)
        self.assertEqual(ranks["miss"]["median_rank"], 1.0)
        self.assertEqual(ranks["all"]["median_rank"], 0.75)

    def test_bar_label_t_only_no_gap_bridging_and_no_future_move(self):
        from scripts.research.loop_tune import r34v3_response as R

        m, events = fixture()
        t = events[0].tape_ns
        times = np.array([[t, t + E.MINUTE, t - 130 * E.MINUTE, t + 130 * E.MINUTE]])
        _, moves = R._peaks(m, times)
        np.testing.assert_allclose(moves, [[0.01, 0.0, np.nan, np.nan]])
        m = m.drop(pd.Timestamp(t - E.MINUTE, tz="UTC"))
        _, moves = R._peaks(m, times)
        self.assertTrue(np.isnan(moves[0, 0]))
        self.assertEqual(moves[0, 1], 0.0)
