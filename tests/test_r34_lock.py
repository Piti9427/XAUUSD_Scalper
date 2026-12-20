"""Lock and fail-closed driver tests. No market data or economic comparisons."""

from contextlib import ExitStack
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import r34_lock as L
from scripts.research.loop_tune import r34_run as D


class Hygiene(unittest.TestCase):
    def test_no_excluded_source_even_in_ingest(self):
        for path in sorted(L.HERE.glob("r34_*.py")):
            with self.subTest(path=path.name):
                self.assertIsNone(re.search(r"\bmps[^\s\"']*\.csv", path.read_text(), re.I))
        self.assertEqual(len(L.EXTERNAL), 7)
        self.assertFalse(any("mps" in k or "press" in k for k in L.EXTERNAL))

    def test_minute_projection_does_not_require_prices(self):
        data = BytesIO(b"20160317 180100;bad;ohlc\n20160614 180000;bad;ohlc\n")
        idx = L._stamps(data)
        self.assertEqual(
            list(idx),
            [
                pd.Timestamp("2016-03-17 23:01", tz="UTC"),
                pd.Timestamp("2016-06-14 22:00", tz="UTC"),
            ],
        )


class Registration(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.doc = self.root / "PREREGISTER.md"
        self.doc.write_text("synthetic registration")
        self.out = self.root / "runs"
        self.lock = self.out / "lock.json"
        self.structure = {"passed": True, "years": {}}
        self.inputs = {"external": {"data.csv": "frozen"}}
        for name, value in (("DOC", self.doc), ("OUT", self.out), ("LOCK", self.lock)):
            stack.enter_context(patch.object(L, name, value))
        stack.enter_context(patch.object(L, "inputs", return_value=self.inputs))
        stack.enter_context(patch.object(L, "clock", return_value=self.structure))

    def test_missing_lock_and_reregistration_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            D.evaluate()
        L.create()
        before = self.lock.read_bytes()
        with self.assertRaises(FileExistsError):
            L.create()
        self.assertEqual(self.lock.read_bytes(), before)
        lock = L.verify()
        self.assertEqual(lock["design"]["event_draws"], 9999)
        self.assertEqual(lock["design"]["joint_seeds"], list(range(3435, 3445)))
        self.assertEqual(lock["design"]["event_seeds"]["CPI"], 3412)
        self.assertEqual(lock["design"]["fms_configs"], 144)
        self.assertTrue(
            all(str(p.relative_to(L.ROOT)) in lock["sources"] for p in L.HERE.glob("r34_*.py"))
        )

    def test_source_input_clock_doc_and_receipt_drift(self):
        L.create()
        with patch.object(L, "sources", return_value={"altered": "source"}):
            with self.assertRaisesRegex(ValueError, "drift"):
                L.verify()
        for mapping, key, value in (
            (self.inputs, "extra", "changed"),
            (self.structure, "passed", False),
        ):
            with patch.dict(mapping, {key: value}), self.assertRaisesRegex(ValueError, "drift"):
                L.verify()
        self.doc.write_text("after looking")
        with self.assertRaisesRegex(ValueError, "drift"):
            L.verify()
        self.doc.write_text("synthetic registration")
        payload = L.verify()
        payload["design"]["k1_each"] = 999
        self.lock.write_bytes(L.encode(payload))
        with self.assertRaisesRegex(ValueError, "drift"):
            L.verify()

    def test_failed_structure_is_sealed_and_cannot_load_price_or_event(self):
        self.structure["passed"] = False
        with (
            patch.object(D.N, "_minutes", side_effect=AssertionError),
            patch.object(D.events, "load_events", side_effect=AssertionError),
            patch.object(D.anchor, "fill_parity", side_effect=AssertionError),
        ):
            payload = L.create()
            self.assertEqual(L.verify()["status"], "NO_RESULT")
            self.assertEqual(D.evaluate()["status"], "NO_RESULT")
            self.assertFalse((self.out / "evaluation").exists())
            payload["status"] = "READY_FOR_IS"
            self.lock.write_bytes(L.encode(payload))
            with self.assertRaisesRegex(ValueError, "drift"):
                D.evaluate()

    def _checks(self, aligned, parity):
        L.create()
        with (
            patch.object(D.N, "_minutes", return_value=pd.DataFrame()),
            patch.object(D.events, "structural_check", return_value=self.structure),
            patch.object(D.events, "load_events", return_value=()),
            patch.object(D.events, "alignment_qa", return_value={"passed": aligned}),
            patch.object(D.anchor, "fill_parity", return_value={"passed": parity}) as check,
            patch.object(D, "_tracks", side_effect=AssertionError),
        ):
            result = D.evaluate()
            self.assertEqual(result["status"], "NO_RESULT")
            self.assertEqual(check.call_count, int(aligned))
            self.assertEqual(json.loads((self.out / "evaluation/result.json").read_text()), result)
            with self.assertRaises(FileExistsError):
                D.evaluate()

    def test_price_qa_failure_blocks_parity_and_tracks(self):
        self._checks(False, True)

    def test_parity_failure_blocks_tracks(self):
        self._checks(True, False)

    def test_failed_clock_on_actual_loaded_index_is_fatal(self):
        L.create()
        with (
            patch.object(D.N, "_minutes", return_value=pd.DataFrame()),
            patch.object(D.events, "structural_check", return_value={"passed": False}),
            patch.object(D.events, "load_events", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "timestamp"),
        ):
            D.evaluate()

    def test_track_wiring_and_owner_stop(self):
        candidates = (D.N.Gold(D.N.LO, 1, 1, 4.0, D.N.LO, D.N.LO, "sl", -1.0, 0.0, D.N.LO, "A"),)
        draws = np.zeros((9999, 2), dtype=np.int64)
        manifest = {"inputs": {"r31": {"h1_is": "pin"}}}
        with ExitStack() as stack:

            def mock(module, fn, result):
                return stack.enter_context(patch.object(module, fn, return_value=result))

            mock(D.N, "_bars", range(141_829))
            feature = mock(D.N, "features", "legacy")
            stream = mock(D.N, "native_candidates", candidates)
            mock(D.gates, "native_parity", (candidates, {}))
            mock(D, "_series", (None, None, None))
            mock(D.events, "shuffle_dates", draws)
            mock(D.events, "event_masks", {})
            placebo = mock(D.events, "event_placebos", ())
            mock(D.events, "event_windows", [])
            mock(D.events, "event_moves", [])
            mock(D.fms, "market", None)
            fms = mock(D.fms, "run", {"joint_candidates": [], "k1": {"pass": False}})
            joint = mock(D.joint, "run", {"owner_stop": False})
            gates = mock(D.gates, "run", {"passing": []})

            def run():
                return D._tracks(None, (), manifest, self.out)["status"]

            self.assertEqual(run(), "NO_PROMOTION")
            feature.assert_called_once_with(range(141_829), strict=False)
            stream.assert_called_once_with("legacy", None, D.fills.SWAP_BUY, archived=True)
            self.assertIs(placebo.call_args.args[2], draws)
            self.assertTrue(np.shares_memory(fms.call_args.args[3], draws))
            self.assertEqual(len(fms.call_args.args[3]), 1000)
            gates.return_value["passing"] = ["G5"]
            self.assertEqual(run(), "OWNER_DECISION_REQUIRED")
            gates.return_value["passing"] = ["G1"]
            with self.assertRaisesRegex(ValueError, "diagnostic"):
                run()
            gates.return_value["passing"] = []
            fms.return_value["joint_candidates"] = [(1, 1)]
            with self.assertRaisesRegex(ValueError, "K1"):
                run()
            fms.return_value["k1"]["pass"] = True
            joint.return_value["owner_stop"] = True
            self.assertEqual(run(), "OWNER_DECISION_REQUIRED")
