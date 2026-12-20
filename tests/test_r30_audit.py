import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from scripts.research.loop_tune import r30_audit as audit


class SealingTests(unittest.TestCase):
    def test_single_global_claim_and_prior_digest(self):
        with tempfile.TemporaryDirectory() as parent:
            out = Path(parent).resolve() / "trial"
            out.mkdir()
            lock = dict(
                arm="priority",
                is_verified=True,
                full_coverage=True,
                native_parity=True,
                representative=2,
            )
            audit.dump(out / "lock.json", lock)
            with patch.object(audit, "DEFAULT", out):
                with self.assertRaises(ValueError):
                    audit.claim(out, "bad")
                audit.claim(out, audit.digest(out / "lock.json"))
                self.assertEqual(audit.read(out / "audit_started.json")["representative"], 2)
                with self.assertRaises(FileExistsError):
                    audit.claim(out, audit.digest(out / "lock.json"))

    def test_economic_permission_requires_all_six_and_both_blocks(self):
        self.assertTrue(audit.permitted([1] * 6, 2, 1))
        for totals, a, b in [
            ([1] * 5, 1, 1),
            ([1] * 7, 1, 1),
            ([1] * 6, 0, 1),
            ([1] * 6, 1, -1),
            ([1] * 5 + [0], 1, 1),
            ([1] * 5 + [np.nan], 1, 1),
        ]:
            self.assertFalse(audit.permitted(totals, a, b))

    def test_closed_before_does_not_use_future_settlement(self):
        a = np.zeros(3, dtype=audit.prior.replay.DTYPE)
        a["t"] = [1, 9, 11]
        a["known"] = [10, 10, 12]
        a["ex"] = [9, 10, 12]
        a["net"] = [-30, 0, 0]
        a["risk"] = [4, 4, 4]
        states = audit.capacity(a, np.array([0, 6, 5]), 15, True)
        self.assertEqual(list(states["cash"]), [400.0, 400.0, 370.0])
        self.assertEqual(list(states["fx"]), [400.0, 400.0, 370.0])
        self.assertGreater(states["room"][1], states["room"][2])
        self.assertEqual(states["room"][2], audit.en.room(370.0, 400.0, 370.0, 400.0, 15, True))

    def test_capacity_on_gold_does_not_charge_fx_ledger(self):
        a = np.zeros(2, dtype=audit.prior.replay.DTYPE)
        a["t"] = [1, 5]
        a["known"] = [2, 6]
        a["ex"] = [2, 6]
        a["net"] = [-5, 0]
        a["risk"] = [5, 5]
        a[0]["sym"] = 2
        states = audit.capacity(a, np.array([0, 5]), 15, True)
        self.assertEqual(states["cash"][1], 395.0)
        self.assertEqual(states["fx"][1], 400.0)
