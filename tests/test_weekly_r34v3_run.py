"""Synthetic closed-gate, receipt integrity and continuation tests for v3."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.research.loop_tune import r34v3_run as R


class Driver(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.out = root / "v3"
        self.ev = self.out / "evaluation"
        self.replace(R, "OUT", self.out)
        self.replace(R, "LOCK", self.out / "lock.json")
        self.replace(R, "DOC", root / "registration.md")
        R.DOC.write_text("synthetic")
        self.replace(R.V2, "OUT", root / "v2")
        self.replace(R.V2, "LOCK", R.V2.OUT / "lock.json")
        prior = R.V2.OUT / "evaluation"
        prior.mkdir(parents=True)
        R.V2.LOCK.write_text("parent")
        sha = R.V1.digest(R.V2.LOCK)
        self.replace(R, "PARENT_SHA", sha)
        self.qa = dict(events=[{}] * 191, passed=False)
        (prior / "alignment.json").write_text(json.dumps(self.qa))
        (prior / "result.json").write_text(
            json.dumps(
                dict(
                    status="NO_RESULT",
                    reason="alignment",
                    reserved_read=False,
                    alignment=self.qa,
                    lock_sha256=sha,
                )
            )
        )
        self.replace(R, "RECEIPTS", {p.name: R.V1.digest(p) for p in prior.glob("*.json")})
        self.stub(
            R.V2,
            "verify",
            dict(
                registration="LOCKED",
                status="READY_FOR_IS",
                design={},
                inputs={},
                structural_check=dict(passed=True, index_sha256="a"),
            ),
        )
        self.stub(R, "sources", {"test": "x"})
        self.stub(R.calendar, "extra_pins", {"source": "a"})
        self.stub(R.D.events, "load_events", ("events",))
        self.cal = self.stub(R.calendar, "audit", {"passed": True})
        self.stub(R, "_labels", "labels")
        self.time = self.stub(
            R.clock,
            "audit",
            dict(passed=True, index_sha256="a", price={"missing_pair_10": 4, "missing_t_pair": 5}),
        )
        self.tape = self.stub(R.D.N, "_minutes", SimpleNamespace(index="labels"))
        self.stub(R.clock, "index_digest", "a")
        self.price = self.stub(
            R.response,
            "audit",
            dict(
                passed=False,
                groups={
                    "all": {"bins": {"missing": 4}, "immediate": {"all": {"missing_t_pair": 5}}}
                },
                draws_sha256="b",
            ),
        )
        self.parity = self.stub(R.D.anchor, "fill_parity", dict(passed=True))
        self.tracks = self.stub(R.D, "_tracks", dict(status="NO_PROMOTION", draws_sha256="b"))

    def replace(self, obj, key, value):
        target = patch.object(obj, key, value)
        target.start()
        self.addCleanup(target.stop)

    def stub(self, obj, key, result):
        target = patch.object(obj, key, return_value=result)
        self.addCleanup(target.stop)
        return target.start()

    def test_one_lock_no_price_or_new_clock_before_registration(self):
        self.assertEqual(R.create(), R.verify())
        self.cal.assert_not_called()
        self.time.assert_not_called()
        self.tape.assert_not_called()
        with self.assertRaises(FileExistsError):
            R.create()
        R.DOC.write_text("changed")
        with self.assertRaises(ValueError):
            R.evaluate()
        self.assertFalse(self.ev.exists())

    def test_parent_or_receipt_drift(self):
        for path in (R.V2.LOCK, *(R.V2.OUT / "evaluation").glob("*.json")):
            orig = path.read_bytes()
            path.write_bytes(orig + b" ")
            with self.assertRaises(ValueError):
                R.create()
            path.write_bytes(orig)

    def test_calendar_failure_blocks_price(self):
        R.create()
        self.cal.return_value["passed"] = False
        self.assertEqual(R.evaluate()["reason"], "calendar")
        self.tape.assert_not_called()
        self.tracks.assert_not_called()

    def test_clock_failure_blocks_price(self):
        R.create()
        self.time.return_value["passed"] = False
        self.assertEqual(R.evaluate()["reason"], "clock")
        self.tape.assert_not_called()
        self.price.assert_not_called()

    def test_reject_index_drift_before_price(self):
        R.create()
        self.time.return_value["index_sha256"] = "other"
        with self.assertRaises(ValueError):
            R.evaluate()
        self.assertEqual(json.loads((self.ev / "result.json").read_bytes())["reason"], "clock")
        self.tape.assert_not_called()

    def test_price_still_blocks_both_tracks_and_retry(self):
        R.create()
        r = R.evaluate()
        self.assertEqual((r["reason"], r["status"]), ("price_concentration", "NO_RESULT"))
        self.parity.assert_not_called()
        self.tracks.assert_not_called()
        with self.assertRaises(FileExistsError):
            R.evaluate()
        self.price.assert_called_once()
        self.assertEqual(json.loads((self.ev / "result.json").read_bytes()), r)

    def test_missing_pairs_must_agree(self):
        R.create()
        self.price.return_value["passed"] = True
        self.time.return_value["price"]["missing_pair_10"] = 3
        with self.assertRaises(ValueError):
            R.evaluate()
        self.parity.assert_not_called()

    def test_parity_required(self):
        R.create()
        self.price.return_value["passed"] = True
        self.parity.return_value["passed"] = False
        self.assertEqual(R.evaluate()["reason"], "fill_parity")
        self.tracks.assert_not_called()

    def test_continue_automatically_only_when_all_pass(self):
        R.create()
        self.price.return_value["passed"] = True
        self.assertEqual(R.evaluate()["status"], "NO_PROMOTION")
        self.parity.assert_called_once()
        self.tracks.assert_called_once()
        self.assertEqual(R.verify()["registration"], "LOCKED")

    def test_evaluation_artifact_drift(self):
        R.create()
        R.evaluate()
        (self.ev / "response.json").write_text("tampered")
        with self.assertRaises(ValueError):
            R.verify()

    def test_no_change_of_draws_at_economic_handoff(self):
        R.create()
        self.price.return_value["passed"] = True
        self.tracks.return_value["draws_sha256"] = "other"
        with self.assertRaises(ValueError):
            R.evaluate()
        self.assertEqual(json.loads((self.ev / "result.json").read_bytes())["status"], "NO_RESULT")

    def test_immediate_pair_coverage_must_match(self):
        R.create()
        self.time.return_value["price"]["missing_t_pair"] = 4
        with self.assertRaises(ValueError):
            R.evaluate()
        self.parity.assert_not_called()

    def test_terminal_status_must_match_evidence(self):
        R.create()
        R.evaluate()
        path = self.ev / "result.json"
        report = json.loads(path.read_bytes())
        report["status"] = "NO_PROMOTION"
        path.write_text(json.dumps(report))
        with self.assertRaises(ValueError):
            R.verify()
