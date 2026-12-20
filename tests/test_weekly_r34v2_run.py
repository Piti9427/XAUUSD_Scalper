"""Verify the v2 registration boundary and stage order on isolated fixtures."""

from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from scripts.research.loop_tune import r34_lock as V1


class Driver(unittest.TestCase):
    def setUp(self):
        from scripts.research.loop_tune import r34v2_run as driver

        self.d = driver
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.out = self.root / "v2"
        self.old = self.root / "v1.json"
        self.old.write_bytes(b"frozen v1")
        self.doc = self.root / "prereg.md"
        self.doc.write_text("synthetic")
        self.file = self.out / "lock.json"
        self.result = self.out / "evaluation/result.json"
        self.tape = pd.DataFrame(index=pd.date_range("2018-01-03", periods=4, tz="UTC", freq="min"))
        self.clock = {"passed": True, "index_sha256": driver.clock.index_digest(self.tape.index)}
        self.base = {
            "registration": "LOCKED",
            "status": "NO_RESULT",
            "structural_check": {"passed": False},
            "design": {"p": 0.0125},
            "inputs": {"r31": {"h1_is": "frozen"}},
        }
        for target, key, value in (
            (V1, "LOCK", self.old),
            (driver, "PARENT_SHA", V1.digest(self.old)),
            (driver, "DOC", self.doc),
            (driver, "OUT", self.out),
            (driver, "LOCK", self.file),
        ):
            stack.enter_context(patch.object(target, key, value))

        def fake(target, name, value):
            return stack.enter_context(patch.object(target, name, return_value=value))

        fake(V1, "verify", self.base)
        fake(driver.clock, "evidence", self.clock)
        self.prices = fake(driver.D.N, "_minutes", self.tape)
        self.events = fake(driver.D.events, "load_events", ())
        self.qa = fake(driver.D.events, "alignment_qa", {"passed": True})
        self.parity = fake(driver.D.anchor, "fill_parity", {"passed": True})
        self.tracks = fake(driver.D, "_tracks", {"status": "NO_PROMOTION"})

    def test_v2_rejects_excluded_input_reference_before_sealing(self):
        path = self.root / "r34v2_unsafe.py"
        path.write_text('pd.read_csv("mps_minutes.csv")')
        with (
            patch.object(V1, "HERE", self.root),
            patch.object(V1, "ROOT", self.root),
            self.assertRaisesRegex(ValueError, "excluded"),
        ):
            self.d.create()
        self.assertFalse(self.file.exists())

    def test_preserves_parent_and_no_relock(self):
        with self.assertRaises(ValueError):
            self.d.evaluate()
        self.d.create()
        old = self.file.read_bytes()
        with self.assertRaises(FileExistsError):
            self.d.create()
        self.assertEqual(old, self.file.read_bytes())
        self.assertEqual(self.old.read_bytes(), b"frozen v1")
        self.prices.assert_not_called()
        self.events.assert_not_called()
        self.assertEqual(self.d.verify()["design"], self.base["design"])
        self.old.write_bytes(b"substitute")
        with self.assertRaises(ValueError):
            self.d.evaluate()
        self.prices.assert_not_called()

    def test_doc_clock_code_and_seed_drift(self):
        self.d.create()
        with patch.dict(self.clock, passed=False), self.assertRaises(ValueError):
            self.d.evaluate()
        with patch.object(self.d, "sources", return_value={}), self.assertRaises(ValueError):
            self.d.evaluate()
        self.doc.write_text("modified")
        with self.assertRaises(ValueError):
            self.d.evaluate()
        self.doc.write_text("synthetic")
        receipt = json.loads(self.file.read_bytes())
        receipt["design"]["p"] = 1
        self.file.write_bytes(V1.encode(receipt))
        with self.assertRaises(ValueError):
            self.d.evaluate()
        self.prices.assert_not_called()

    def test_structure_failure_never_loads_ohlc(self):
        self.clock["passed"] = False
        self.d.create()
        self.assertEqual(self.d.evaluate()["status"], "NO_RESULT")
        self.prices.assert_not_called()
        self.events.assert_not_called()

    def test_actual_tape_index_must_match_before_events(self):
        self.d.create()
        self.prices.return_value = self.tape.iloc[1:]
        with self.assertRaises(ValueError):
            self.d.evaluate()
        self.events.assert_not_called()
        self.assertEqual(json.loads(self.result.read_bytes())["status"], "NO_RESULT")

    def test_qa_failure_stops_before_native_and_preserves_receipt(self):
        self.qa.return_value = {"passed": False, "strata": {"example": {"hits": 1, "total": 3}}}
        self.d.create()
        self.assertEqual(self.d.evaluate()["status"], "NO_RESULT")
        before = self.result.read_bytes()
        self.assertEqual(json.loads(before)["alignment"], self.qa.return_value)
        self.parity.assert_not_called()
        self.tracks.assert_not_called()
        with self.assertRaises(FileExistsError):
            self.d.evaluate()
        self.assertEqual(self.result.read_bytes(), before)

    def test_parity_failure_never_enters_tracks(self):
        self.parity.return_value = {"passed": False}
        self.d.create()
        self.assertEqual(self.d.evaluate()["status"], "NO_RESULT")
        self.tracks.assert_not_called()

    def test_success_runs_tracks_once_and_stops_for_owner(self):
        self.tracks.return_value = {"status": "OWNER_DECISION_REQUIRED"}
        self.d.create()
        receipt = self.d.evaluate()
        self.assertEqual(receipt["status"], "OWNER_DECISION_REQUIRED")
        self.assertFalse(receipt["reserved_read"])
        self.tracks.assert_called_once()
        self.assertEqual(json.loads(self.result.read_bytes()), receipt)
        self.assertEqual(self.old.read_bytes(), b"frozen v1")
