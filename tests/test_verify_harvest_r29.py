"""Adversarial verification using fabricated IS events and isolated markers only."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from scripts.research.loop_tune import harvest_r29_replay as replay
from scripts.research.loop_tune import verify_harvest_r29 as v

HOUR = 3_600_000_000_000
DAY = 24 * HOUR
MONDAY = 1420416000 * 10**9
PARAMS = (0, 2, 1, 15, False)


def sample():
    a = np.zeros(6, replay.DTYPE)
    a["t"] = [
        MONDAY + 3 * HOUR,
        MONDAY + 3 * HOUR,
        MONDAY + DAY + 4 * HOUR,
        MONDAY + 7 * DAY + 3 * HOUR,
        MONDAY + 9 * DAY + 3 * HOUR,
        1546905600 * 10**9 + 3 * HOUR,
    ]
    a["decision"] = a["t"]
    a["ex"] = a["t"] + HOUR * np.array([1, 2, 18, 19, 19, 1])
    a["known"] = a["ex"]
    a["known"][2] += HOUR // 60
    a["sym"] = [0, 1, 2, 1, 0, 0]
    a["side"] = [1, -1, 1, -1, 1, 1]
    a["session"] = [0, 0, 3, 0, 0, 0]
    a["tie"] = np.arange(6)
    a["risk"] = a["est"] = [4, 5, 5, 4, 4, 4]
    a["net"] = [3, 100, 1, -4, -1, 0.005]
    a["late"] = [0, 0, 0, 1, 1, 0]
    a["swap"] = [0, 0, -0.4, -0.098735, -0.174, 0]
    expected = dict(
        net=-0.995,
        dd_pct=5 / 404 * 100,
        wins=1,
        losses=1,
        trades=5,
        late=2,
        charged=2,
        fx_net=-1.995,
        fx_late=2,
        fx_charged=2,
        early=-2,
        recent=0.005,
        swap=-0.672735,
    )
    return a, [0, 2, 3, 4, 5], np.array([0, 11, 0, 0, 0, 0]), expected


class LedgerTests(unittest.TestCase):
    def test_reconciles_fills_week_threshold_fx_rollovers_and_excludes_gold_flags(self):
        result = v.verify_center(*sample(), PARAMS)
        self.assertEqual(result["weeks"], 314)
        self.assertEqual(result["losses"], 1)
        self.assertFalse(result["perfect"])
        self.assertFalse(result["fx_flat"])
        self.assertFalse(result["stress_blocks_positive"])
        self.assertTrue(result["balance_dd_pass"])

    def test_detects_tampered_counts_absent_weeks_or_fabricated_totals(self):
        a, ids, codes, expected = sample()
        for key in expected:
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.verify_center(a, ids, codes, dict(expected, **{key: expected[key] + 1}), PARAMS)
        for extra in (
            dict(weeks=313),
            dict(net=np.nan),
            dict(late=False),
            dict(trades=4.999999999),
        ):
            with self.assertRaises(ValueError):
                v.verify_center(a, ids, codes, {**expected, **extra}, PARAMS)
        del expected["swap"]
        with self.assertRaises(ValueError):
            v.verify_center(a, ids, codes, expected, PARAMS)

    def test_future_metadata_and_unreported_swaps_cannot_change_saved_path(self):
        for i, key, value in [
            (0, "known", MONDAY),
            (1, "ex", MONDAY),
            (2, "risk", np.inf),
            (3, "net", -4.01),
            (3, "late", 0),
            (4, "swap", -0.348),
            (5, "net", 0.00500000001),
        ]:
            a, ids, codes, result = sample()
            a[i][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.verify_center(a, ids, codes, result, PARAMS)

    def test_duplicate_event_or_changed_skip_rejected(self):
        a, ids, codes, result = sample()
        for choices, reasons in (
            (ids + [5], codes),
            (ids[:-1], codes),
            (ids, codes[:-1]),
            (ids, codes + 1),
        ):
            with self.assertRaises(ValueError):
                v.verify_center(a, choices, reasons, result, PARAMS)
        a[1] = a[0]
        with self.assertRaises(ValueError):
            v.verify_center(a, ids, codes, result, PARAMS)

    def test_independent_risk_and_weekly_checks_even_with_bad_oracle(self):
        for i, field, value in [
            (0, "risk", 12.9),
            (3, "swap", 0.0),
            (2, "known", MONDAY + 8 * DAY),
        ]:
            a, ids, codes, expected = sample()
            a[i][field] = value
            with (
                patch.object(replay, "reference", return_value=(ids, codes)),
                self.assertRaises(ValueError),
            ):
                v.verify_center(a, ids, codes, expected, PARAMS)
        with (
            patch.object(replay, "reference", return_value=(ids, codes)),
            self.assertRaises(ValueError),
        ):
            v.verify_center(*sample(), (0, 2, 0, 15, False))


class AuditClaimTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve() / "runs"
        mock = patch.object(v, "RUNS", root)
        mock.start()
        self.addCleanup(mock.stop)
        self.run = root / "weekly-harvest-r29-20261219"
        self.run.mkdir(parents=True)
        self.global_marker = root / "weekly-harvest-r29-control" / "audit_started.json"
        self.path = self.run / "lock.json"
        self.authority = dict(
            native_parity=True, is_verified=True, full_coverage=True, representative=500
        )
        self.pin = self.save(self.authority)

    def save(self, payload):
        content = json.dumps(payload).encode()
        self.path.write_bytes(content)
        return sha256(content).hexdigest()

    def test_requires_exact_lock_and_proven_coverage(self):
        with self.assertRaises(ValueError):
            v.begin_audit(self.run, "0" * 64)
        for field in self.authority:
            for value in (False, None, "yes"):
                digest = self.save({**self.authority, field: value})
                with self.assertRaises(ValueError):
                    v.begin_audit(self.run, digest)
        self.assertFalse(self.global_marker.exists())

    def test_same_lock_can_never_open_twice_even_under_another_path(self):
        proof = v.begin_audit(self.run, self.pin)
        self.assertEqual(proof["lock_sha256"], self.pin)
        self.assertEqual(
            self.global_marker.read_bytes(), (self.run / "audit_started.json").read_bytes()
        )
        with self.assertRaises(FileExistsError):
            v.begin_audit(self.run, self.pin)
        other = self.run.with_name("weekly-harvest-r29-20261220")
        other.mkdir()
        (other / "lock.json").write_bytes(self.path.read_bytes())
        with self.assertRaises(FileExistsError):
            v.begin_audit(other, self.pin)

    def test_symlinks_and_path_traversal_fail_before_claim(self):
        alias = self.run.with_name("weekly-harvest-r29-20261221")
        alias.symlink_to(self.run)
        for path in (alias, self.run / ".." / self.run.name, self.run / "sub"):
            with self.assertRaises(ValueError):
                v.begin_audit(path, self.pin)
        self.assertFalse(self.global_marker.exists())

    def test_crash_after_first_marker_permanently_seals_campaign(self):
        with patch.object(v, "_claim", side_effect=[None, RuntimeError]) as calls:
            # Verify write order without placing either synthetic burn marker.
            with self.assertRaises(RuntimeError):
                v.begin_audit(self.run, self.pin)
            self.assertEqual(calls.call_args_list[0].args[0], self.global_marker)
        write = v._claim

        def interrupt(path, record):
            if path == self.global_marker:
                return write(path, record)
            raise RuntimeError

        with patch.object(v, "_claim", side_effect=interrupt), self.assertRaises(RuntimeError):
            v.begin_audit(self.run, self.pin)
        self.assertTrue(self.global_marker.exists())
        with self.assertRaises(FileExistsError):
            v.begin_audit(self.run, self.pin)
