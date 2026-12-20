"""Synthetic checks for independent R31 weekly locks and settlement ordering."""

import unittest

import numpy as np

from scripts.research.loop_tune.harvest_r29_replay import DAY, DTYPE, HOUR, YEAR
from scripts.research.loop_tune.r30_reference import account as legacy
from scripts.research.loop_tune.r31_account import CODES, REASONS, account

MONDAY = int(YEAR[0]) + 4 * DAY


def stack_for(hours, symbols, profits):
    events = np.zeros((3, len(hours)), dtype=DTYPE)
    events["decision"] = events["t"] = MONDAY + (np.array(hours) * HOUR).astype(np.int64)
    events["ex"] = events["known"] = events["t"] + HOUR
    events["risk"] = events["est"] = 2.0
    events["sym"] = symbols
    events["side"] = 1
    events["net"] = profits
    events["tie"] = np.arange(len(hours))
    return events


class AccountTests(unittest.TestCase):
    def apply(self, events, policy=2, *, mode=0, filt=2, weekly=False, adaptive=False):
        ids, codes, _, _, _, reasons = account(
            events, (mode, filt, policy, 15, weekly), "is", adaptive
        )
        self.assertEqual(reasons.dtype, np.int8)
        np.testing.assert_array_equal(codes, np.take(CODES, reasons))
        np.testing.assert_array_equal(ids, np.flatnonzero(reasons == 0))
        return [REASONS[i] for i in reasons]

    def test_fx_profit_is_shared_across_pairs_but_does_not_lock_gold(self):
        events = stack_for([0, 24, 48, 72, 168], [0, 1, 2, 2, 2], [1, 1, 2, 0, 0])
        self.assertEqual(
            self.apply(events),
            ["chosen", "fx_lock", "chosen", "gold_lock", "chosen"],
        )
        self.assertEqual(
            self.apply(events, policy=3),
            ["chosen", "fx_lock", "chosen", "chosen", "chosen"],
        )
        self.assertEqual(
            self.apply(events, policy=0),
            ["chosen", "shared_lock", "shared_lock", "shared_lock", "chosen"],
        )
        self.assertEqual(
            self.apply(events, policy=1),
            ["chosen", "shared_lock", "chosen", "chosen", "chosen"],
        )

    def test_gold_profit_cannot_hide_own_lock_after_fx_loss(self):
        events = stack_for([0, 24, 48, 72], [2, 0, 2, 1], [2, -4, 0, 1])
        self.assertEqual(self.apply(events), ["chosen", "chosen", "gold_lock", "chosen"])
        self.assertEqual(
            self.apply(events, policy=1), ["chosen", "shared_lock", "chosen", "shared_lock"]
        )

    def test_both_sleeves_remain_under_joint_daily_and_weekly_brakes(self):
        events = stack_for([0, 2, 24, 48], [2, 0, 0, 2], [-1, 1, -2, 1])
        self.assertEqual(self.apply(events), ["chosen", "daily_loss", "chosen", "weekly_losses"])
        events = stack_for([0, 24, 48], [2, 0, 2], [7, 8, 1])
        self.assertEqual(self.apply(events, policy=3), ["chosen", "chosen", "weekly_target"])

    def test_threshold_strict_and_exit_week_drives_locks(self):
        events = stack_for([0, 2, 4, 168, 171], [2] * 5, [0.005, 0.001, 0, 1, 1])
        self.assertEqual(
            self.apply(events), ["chosen", "chosen", "gold_lock", "chosen", "gold_lock"]
        )
        events = stack_for([96, 168, 170], [2, 1, 2], [1, 1, 1])
        events["ex"][:, 0] = events["known"][:, 0] = MONDAY + 168 * HOUR
        self.assertEqual(self.apply(events), ["chosen", "occupied", "gold_lock"])

    def test_occupancy_and_cooldown_precede_locks_and_fx_pace(self):
        events = stack_for([0, 1, 1.25, 1.5, 2], [0, 2, 2, 1, 2], [1, 1, 1, 1, 1])
        self.assertEqual(
            self.apply(events, weekly=True),
            ["chosen", "occupied", "cooldown", "fx_pace", "chosen"],
        )

    def test_native_guards_and_same_quote_priority(self):
        events = stack_for([21, 24, 25, 32, 32], [0, 2, 2, 0, 2], [-1, 0, 0, 1, 1])
        events["decision"][:, 1] -= 30 * 10**9
        events["guard"][:, 2] = 1
        self.assertEqual(
            self.apply(events),
            ["chosen", "native_day", "native_guard", "outranked", "chosen"],
        )
        events["risk"][:, 4] = 50
        self.assertEqual(self.apply(events)[-2:], ["chosen", "cap"])

    def test_adaptive_filter_still_uses_shared_weekly_cash(self):
        events = stack_for([0, 24], [2, 0], [2, 2])
        events["stretch"][:, 1] = 0.5
        events["load"][:, 1] = 0.67
        self.assertEqual(self.apply(events, filt=0), ["chosen", "filter"])
        events["net"][:, 0] = 0
        self.assertEqual(self.apply(events, filt=0), ["chosen", "chosen"])

    def test_executed_only_records_even_when_account_supports_risk_above_40(self):
        hours = np.arange(101) * 168
        events = stack_for(hours, [0] * 101, [12] * 80 + [1] * 21)
        events["risk"][:, 80:] = 42
        events["bucket"][:, 80:] = 1
        p = (2, 2, 2, 15, True)
        ids, _, _, _, labels, _ = account(events, p, "is", False)
        self.assertEqual(len(ids), 101)
        self.assertEqual([len(group) for group in labels], [101, 101, 101])
        self.assertEqual(labels[0][-1][-1], 42)
        eligible = account(events, (1, *p[1:]), "is", False)[4]
        self.assertEqual([len(group) for group in eligible], [80, 80, 80])

    def test_scalar_standalone_parity_and_future_mutation(self):
        a = stack_for(np.arange(175) * 24, np.arange(175) % 2, np.arange(175) % 7 - 3)
        a["invalid"][1, ::11] = 4
        a["net"][2, :] *= 2
        for adaptive in (True, False):
            for mode in range(3):
                with self.subTest(adaptive=adaptive, mode=mode):
                    p = (mode, 0, 2, 6, False)
                    result = account(a, p, "is", adaptive)
                    expected = legacy(a, (mode, 0, 0, 6, False), "is", adaptive)
                    for i in range(3):
                        np.testing.assert_array_equal(result[i], expected[i])
                    self.assertEqual(result[3:5], expected[3:])
                    b = a.copy()
                    b["net"][:, 99:] = 15
                    b["risk"][:, 100:] = 40
                    self.assertEqual(
                        self.apply(a, mode=mode, adaptive=adaptive)[:100],
                        self.apply(b, mode=mode, adaptive=adaptive)[:100],
                    )

    def test_empty_control_and_invalid_policy(self):
        events = np.zeros((3, 0), dtype=DTYPE)
        self.assertEqual(self.apply(events), [])
        with self.assertRaises(ValueError):
            self.apply(events, policy=4)
