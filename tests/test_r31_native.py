"""Synthetic native data only. No R31 audit or market file access."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_native as native
from scripts.research.loop_tune import r31_native as audit
from scripts.research.loop_tune.harvest_r29_data import digest

COSTS = {"XAUUSD": SimpleNamespace(swap_long=-0.4725)}
T = pd.Timestamp("2026-11-13 10:00", tz="UTC")


def tape(start=T):
    idx = pd.DatetimeIndex([start, start + pd.Timedelta(minutes=15)]).as_unit("ns")
    return pd.DataFrame(
        [[100.0, 101.0, 95.0, 100.0], [100.0, 101.0, 99.0, 100.0]],
        index=idx,
        columns=list(native.OHLC),
    )


def expected(start=T):
    return pd.DataFrame(
        [
            dict(
                entry_time=start,
                exit_time=start,
                direction="BUY",
                net_usd=-3.1,
                swap=0.0,
                mult=1,
                why="sl",
            )
        ]
    )


def signals(start=T):
    return [native.Signal(t.value, 1, 1, 3.0, "B") for t in tape(start).index]


class ArchivedReplayTests(unittest.TestCase):
    def test_eager_and_deferred_archived_pricing_agree_on_resolvable_paths(self):
        rng = np.random.default_rng(5751)
        index = pd.date_range("2022-02-01", periods=960, freq="15min", tz="UTC")
        rising = rng.integers(0, 2, len(index))
        frame = pd.DataFrame(
            dict(
                open=100.0,
                high=np.where(rising, 350.0, 100.1),
                low=np.where(rising, 99.9, 1.0),
                close=100.0,
            ),
            index=index,
        )
        proposed = [
            native.Signal(
                t.value,
                int(rng.choice([-1, 1])),
                int(rng.choice([1, 2])),
                float(rng.choice([2.0, 6.0, 25.0])),
                str(rng.choice(["A", "B"])),
            )
            for t in index
        ]
        with patch.object(native, "_signals", return_value=proposed):
            legacy = native.features(native._bars(frame), strict=False)
            eager = native.native_candidates(legacy, frame, -0.4725, archived=True)
            admitted = native.native_control(eager)
            anchor = pd.DataFrame(
                [
                    dict(
                        entry_time=pd.Timestamp(g.entry_ns, unit="ns", tz="UTC"),
                        exit_time=pd.Timestamp(g.exit_ns, unit="ns", tz="UTC"),
                        direction="BUY" if g.side == 1 else "SELL",
                        net_usd=g.net,
                        swap=g.swap,
                        mult=g.mult,
                        why=g.reason,
                    )
                    for g in admitted
                ]
            )
            with patch.object(native, "price", wraps=native.price) as price:
                proof = audit._reconstruct("oos", frame, COSTS, anchor)
        self.assertTrue(proof["matched"])
        self.assertGreater(len(admitted), 1)
        self.assertEqual(len(eager), 960)
        self.assertEqual(price.call_count, len(admitted))
        self.assertEqual(len(admitted) + len(proof["denied"]), len(eager))

    def test_same_day_loss_prevents_terminal_order_before_pricing(self):
        frame = tape()
        with (
            patch.object(native, "_signals", return_value=signals()),
            patch.object(native, "price", wraps=native.price) as price,
        ):
            proof = audit._reconstruct("oos", frame, COSTS, expected())
        self.assertTrue(proof["matched"])
        self.assertEqual(proof["candidate_count"], 2)
        self.assertEqual(proof["denied"][0]["entry_ns"], frame.index[1].value)
        self.assertEqual(price.call_count, 1)
        self.assertTrue(price.call_args.kwargs["archived"])

    def test_admitted_unresolved_trade_fails_even_if_missing_from_oracle(self):
        with patch.object(native, "_signals", return_value=signals()[1:]):
            proof = audit._reconstruct("oos", tape(), COSTS, expected())
        self.assertFalse(proof["matched"])
        self.assertEqual(proof["unresolved"]["decision_ns"], signals()[1].decision_ns)
        self.assertIn("oos", proof["reason"])
        self.assertNotIn("base", proof)

    def test_unresolved_pending_when_another_signal_arrives_blocks_control(self):
        frame = tape()
        frame.loc[:, "low"] = 99.0
        with patch.object(native, "_signals", return_value=signals()):
            proof = audit._reconstruct("oos", frame, COSTS, expected())
        self.assertFalse(proof["matched"])
        self.assertEqual(proof["unresolved"]["decision_ns"], T.value)

    def test_wrong_anchor_does_not_change_admission(self):
        with patch.object(native, "_signals", return_value=signals()):
            proof = audit._reconstruct("oos", tape(), COSTS, expected().assign(net_usd=10.0))
        self.assertFalse(proof["matched"])
        self.assertEqual(proof["differences"], {"net": 1})
        self.assertEqual(proof["observed"], 1)

    def test_yearly_ict_resets_only_for_the_archived_comparator(self):
        date = pd.Timestamp("2021-12-31 16:45", tz="UTC")
        frame = tape(date)
        frame.iloc[1, 2] = 95.0
        anchor = pd.concat([expected(ts) for ts in frame.index])
        with patch.object(native, "_signals", return_value=signals(date)):
            proof = audit._reconstruct("oos", frame, COSTS, anchor)
        self.assertTrue(proof["matched"])
        self.assertEqual(proof["observed"], 2)

    def test_strict_joint_does_not_apply_legacy_exclusions(self):
        with (
            patch.object(native, "_signals", return_value=signals()),
            self.assertRaisesRegex(ValueError, "oos"),
        ):
            audit.strict_terms("oos", tape(), COSTS)

    def test_oversized_tape_rejected_before_indicator_computation(self):
        frame = tape(pd.Timestamp("2026-11-13 23:45", tz="UTC"))
        with patch.object(native, "features") as features:
            for replay, args in ((audit.strict_terms, ()), (audit._reconstruct, (expected(),))):
                with self.assertRaises(ValueError):
                    replay("oos", frame, COSTS, *args)
            features.assert_not_called()


class GateTests(unittest.TestCase):
    def setUp(self):
        parent = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.folder = parent / "weekly-harvest-r31-20261219" / "audit"
        self.folder.mkdir(parents=True)
        self.lock = self.folder.parent / "lock.json"
        self.lock.write_text("{}")
        self.local = self.folder.parent / "audit_started.json"
        self.shared = parent / "weekly-harvest-r31-control" / "audit_started.json"
        self.shared.parent.mkdir()
        payload = json.dumps(dict(lock_sha256=digest(self.lock)))
        self.local.write_text(payload)
        self.shared.write_text(payload)
        self.load = self.enterContext(patch.object(audit.gold, "minutes"))
        self.auth = self.enterContext(patch.object(audit.gold, "authenticated_oos"))
        self.load.return_value = (tape(), {"fake": "fake"}, dict(joint_blocked=True))

    def test_no_market_read_without_both_claims_and_matching_digest(self):
        with self.assertRaises(ValueError):
            audit.control("is", None, COSTS, expected(), self.folder)
        self.shared.write_text("{}")
        with self.assertRaises(ValueError):
            audit.control("oos", None, COSTS, expected(), self.folder)
        self.local.write_text("{}")
        with self.assertRaises(ValueError):
            audit.control("oos", None, COSTS, expected(), self.folder)
        self.load.assert_not_called()

    def test_unverified_archive_disallows_fallback(self):
        self.auth.side_effect = ValueError("H1 mismatch")
        with patch.object(audit, "_reconstruct") as replay:
            proof, frame = audit.control("oos", None, COSTS, expected(), self.folder)
        self.assertFalse(proof["matched"])
        self.assertIn("H1", proof["reason"])
        self.assertIsNone(frame)
        replay.assert_not_called()
        self.assertEqual(proof, json.loads((self.folder / "oos_native.json").read_text()))

    def test_verified_archive_required_before_reconstruction(self):
        self.auth.return_value = tape(), dict(sha256="wrong", joint_blocked=False)
        with patch.object(audit, "_reconstruct") as replay:
            proof, frame = audit.control("oos", None, COSTS, expected(), self.folder)
        replay.assert_not_called()
        self.assertFalse(proof["matched"])
        self.assertIsNone(frame)

    def test_verified_replay_is_sealed_and_cannot_be_reopened(self):
        self.auth.return_value = (
            tape(),
            dict(
                sha256=audit.gold.pinned.M1_SHA256,
                joint_blocked=False,
                is_h1_match=True,
                oos_h1_match=True,
                is_gold_match=True,
            ),
        )
        with (
            patch.object(native, "_signals", return_value=signals()),
            patch.dict(audit._COUNTS, oos=1),
        ):
            proof, frame = audit.control("oos", None, COSTS, expected(), self.folder)
            with self.assertRaises(FileExistsError):
                audit.control("oos", None, COSTS, expected(), self.folder)
        self.assertTrue(proof["matched"])
        pd.testing.assert_frame_equal(frame, tape())
        self.assertTrue((self.folder / "oos_authentication.json").is_file())
        self.assertEqual(proof, json.loads((self.folder / "oos_native.json").read_text()))
        self.load.assert_called_once()

    def test_holdout_requires_independent_hourly_match(self):
        frame = tape(pd.Timestamp("2012-01-03 14:00", tz="UTC"))
        self.load.return_value = (frame, {"x": "y"}, dict(joint_blocked=False))
        h1 = frame.resample("1h").agg(native.OHLC).assign(high=200.0)
        with patch.object(audit, "_reconstruct") as replay:
            proof, _ = audit.control("holdout", h1, COSTS, expected(), self.folder)
        self.assertFalse(proof["matched"])
        replay.assert_not_called()
        self.auth.assert_not_called()
