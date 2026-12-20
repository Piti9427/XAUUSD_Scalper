import json
import unittest

import numpy as np

from scripts.research.loop_tune import r31_attribution as gold
from scripts.research.loop_tune.harvest_r29_replay import DAY, DTYPE
from scripts.research.loop_tune.r31_account import account


def make_path(separate=False):
    t = 1420416000 * 10**9
    anchor = np.zeros(5, dtype=DTYPE)
    anchor["t"] = t + DAY * np.arange(5)
    anchor["sym"] = 2
    anchor["side"] = 1
    anchor["net"] = [10, 6, -4, 0, 8]
    # Final original entry has no strict signal. An opposite-side trade is new.
    gold_and_fx = np.concatenate([anchor, anchor[:1]])
    gold_and_fx[0]["net"] = 9.5
    gold_and_fx[4]["side"] = -1
    gold_and_fx[4]["net"] = -1
    gold_and_fx[5]["sym"] = 0
    gold_and_fx[5]["t"] = t + 5 * DAY
    stack = np.stack([gold_and_fx] * 3)
    stack[2, 5]["net"] = 3
    reasons = np.array([0, 0 if separate else 12, 12, 7, 0, 0], np.int8)
    codes = np.array([0, 0 if separate else 8, 8, 6, 0, 0], np.int8)
    return anchor, stack, np.flatnonzero(codes == 0), codes, np.array([0, 0, 0, 0, 0, 2]), reasons


class AttributionTests(unittest.TestCase):
    def test_shared_vs_separate_replay_with_the_same_quotes(self):
        events = np.zeros((3, 3), dtype=DTYPE)
        events["t"] = 1420416000 * 10**9 + np.arange(3) * DAY
        events["decision"] = events["t"]
        events["known"] = events["ex"] = events["t"] + DAY // 24
        events["risk"] = events["est"] = 2
        events["sym"] = [0, 2, 2]
        events["side"] = 1
        events["net"] = [2, 3, -1]
        results = []
        for policy in (0, 2):
            ids, codes, tiers, _, _, reasons = account(
                events, (0, 2, policy, 15, True), "is", False
            )
            results.append(gold.attribute(events[0, 1:], events, ids, codes, tiers, reasons))
        shared, separate = results
        self.assertEqual(shared[0]["foregone_net"], 2)
        self.assertEqual(separate[0]["foregone_net"], -1)
        changes = {(r["before_reason"], r["after_reason"]): r for r in gold.matched(*results)}
        self.assertEqual(changes["shared_lock", "chosen"]["net_delta"], 3)
        self.assertEqual(changes["shared_lock", "gold_lock"]["net_delta"], 0)

    def test_reprice_new_opposite_and_actual_fx_tier(self):
        result = gold.attribute(*make_path())
        json.dumps(result, allow_nan=False)
        s, by_rule, entries = result
        self.assertEqual(
            (s["original"], s["signals"], s["retained"], s["missing"], s["extra"]), (5, 5, 1, 4, 1)
        )
        self.assertEqual(s["native_net"], 20)
        self.assertEqual(s["kept_delta"], -0.5)
        self.assertEqual(s["extra_usd"], -1)
        self.assertEqual(s["fx_usd"], 3)
        self.assertEqual(s["joint_net"], 11.5)
        self.assertEqual(s["net_delta"], -8.5)
        self.assertEqual(sum(x["native_net"] for x in by_rule), s["foregone_net"])
        self.assertEqual(len(entries), 5)
        self.assertEqual(entries[0]["reason"], "chosen")
        self.assertEqual(entries[0]["entry_utc"], "2015-01-05T00:00:00+00:00")
        self.assertEqual(entries[-1]["reason"], "no_strict_signal")
        self.assertEqual(entries[-1]["selected_net"], 0)

    def test_first_blocker_counts_gains_losses_and_flat_separately(self):
        s, groups, _ = gold.attribute(*make_path())
        reasons = {g["reason"]: g for g in groups}
        self.assertEqual(set(reasons), {"shared_lock", "cooldown", "no_strict_signal"})
        self.assertEqual(reasons["cooldown"]["flat_trades"], 1)
        shared = reasons["shared_lock"]
        self.assertEqual(shared["positive_trades"], 1)
        self.assertEqual(shared["negative_trades"], 1)
        self.assertEqual(shared["native_positive"], 6)
        self.assertEqual(shared["native_negative"], -4)
        self.assertEqual(shared["net_delta"], -2)
        self.assertEqual(s["foregone_positive"], 14)
        self.assertEqual(s["foregone_negative"], -4)

    def test_matched_uses_entry_keys_and_keeps_unchanged_groups(self):
        before = gold.attribute(*make_path())
        after = gold.attribute(*make_path(True))
        after[2].reverse()
        changes = gold.matched(before, after)
        json.dumps(changes, allow_nan=False)
        crossing = {(r["before_reason"], r["after_reason"]): r for r in changes}
        self.assertEqual(sum(r["original_trades"] for r in changes), 5)
        self.assertEqual(crossing["shared_lock", "chosen"]["native_net"], 6)
        self.assertEqual(crossing["shared_lock", "shared_lock"]["native_net"], -4)
        self.assertEqual(sum(r["net_delta"] for r in changes), 6)
        after[2][0]["native_net"] += 1
        with self.assertRaises(ValueError):
            gold.matched(before, after)

    def test_invalid_trace_never_gets_an_attribution(self):
        for key in (
            "duplicate_native",
            "duplicate_signal",
            "nan",
            "wrong_reason",
            "negative",
            "bad_tier",
            "missing_id",
        ):
            a, s, i, c, t, r = make_path()
            if key == "duplicate_native":
                a[1] = a[0]
            if key == "duplicate_signal":
                s[:, 1] = s[:, 0]
            if key == "nan":
                a[1]["net"] = np.nan
            if key == "wrong_reason":
                r[1] = 7
            if key == "negative":
                r[1] = -1
            if key == "bad_tier":
                t[-1] = -1
            if key == "missing_id":
                i = i[:-1]
            with self.subTest(key=key), self.assertRaises(ValueError):
                gold.attribute(a, s, i, c, t, r)
