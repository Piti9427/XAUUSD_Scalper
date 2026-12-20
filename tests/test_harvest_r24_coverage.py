"""Price-independent checks of the R24 H1 exit-week bound."""

import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune.harvest_r21 import HOUR, Trade
from scripts.research.loop_tune.harvest_r22 import Tape
from scripts.research.loop_tune.harvest_r24_coverage import coverage
from scripts.research.loop_tune.weekly_challengers import SymbolCost

START = pd.Timestamp("2018-06-07", tz="UTC")  # Thursday
END = pd.Timestamp("2018-06-27", tz="UTC")  # Wednesday
COSTS = {"XAUUSD": SymbolCost("XAUUSD", 0.2, 0.1, -1.0, 0.0, 100.0)}


def stamp(day, hour=0):
    return pd.Timestamp(year=2018, month=6, day=day, hour=hour, tz="UTC").value


def bound(times, signals, anchors=(), step=HOUR):
    # No OHLC information is needed to establish an optimistic coverage ceiling.
    tape = Tape(np.array(times), np.empty((0, 4)), step, END.value)
    orders = [(t, "XAUUSD", side, 1, 2) for t, side in signals]
    return coverage(orders, anchors, {"XAUUSD": tape}, COSTS, START, END)


class CoverageTests(unittest.TestCase):
    def test_empty_and_partial_weeks_stay_in_denominator(self):
        result = bound([], [])
        self.assertEqual((result["total"], result["forced_empty"]), (4, 4))
        self.assertEqual(result["example_full_weeks"], ["2018-06-11", "2018-06-18"])

    def test_flat_deadline_close_prevents_spill_into_next_week(self):
        times = [stamp(8, 12), stamp(8, 15), stamp(11, 8)]
        result = bound(times, [(times[0], 1)])
        self.assertEqual(result["reachable_b"], 1)
        self.assertEqual(result["forced_empty"], 3)

    def test_missed_deadline_reaches_first_reopening_and_grants_intervening_gap(self):
        times = [stamp(8, 12), stamp(18, 8), stamp(25)]
        result = bound(times, [(times[0], 1)])
        self.assertEqual(result["reachable_b"], 3)
        self.assertEqual(result["forced_empty"], 1)

    def test_explicit_zero_swap_can_hold_seven_days_and_conflicts_are_relaxed(self):
        times = [stamp(8, 16), stamp(15, 15), stamp(18, 8)]
        result = bound(times, [(times[0], -1)] * 2)
        self.assertEqual(result["reachable_b"], 2)
        self.assertEqual(result["example_full_weeks"], ["2018-06-18"])

    def test_no_reopening_before_split_end_grants_terminal_mark(self):
        result = bound([stamp(18, 8)], [(stamp(18, 8), 1)])
        self.assertEqual((result["reachable_b"], result["forced_empty"]), (2, 2))

    def test_no_weekend_or_late_paid_entries_and_no_fill_without_exact_open(self):
        times = [stamp(8, 16), stamp(9, 8), stamp(11, 9)]
        result = bound(times, [(times[0], 1), (times[1], -1), (stamp(11, 8), 1)])
        self.assertEqual(result["reachable_b"], 0)

    def test_anchor_exit_week_counts_once_even_for_losses_and_overlap(self):
        anchors = [
            Trade(stamp(8), stamp(11), "5751", 1, -4, 0, "SL"),
            Trade(stamp(18), stamp(18, 12), "5751", 1, 0, 0, "BE"),
        ]
        result = bound([stamp(11, 15)], [(stamp(11, 15), 1)], anchors)
        self.assertEqual((result["reachable_b"], result["reachable_combined"]), (1, 2))
        self.assertEqual(result["forced_empty"], 2)
        self.assertEqual(result["example_full_weeks"], [])

    def test_rejects_wrong_resolution_and_out_of_split_anchor(self):
        with self.assertRaisesRegex(ValueError, "H1 tape"):
            bound([stamp(8)], [(stamp(8), 1)], step=HOUR // 60)
        with self.assertRaisesRegex(ValueError, "split leakage"):
            bound([], [], [Trade(stamp(11), END.value, "5751", 1, 1, 0, "TP")])
