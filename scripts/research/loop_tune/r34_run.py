"""Mac-only R34 entry point. A lock is evidence of registration, not permission to trade."""

import argparse
import hashlib
import json

import numpy as np
import pandas as pd

from . import harvest_r29_native as N
from . import r33_causality as anchor
from . import r33_fill as fills
from . import r34_events as events
from . import r34_fms as fms
from . import r34_gates as gates
from . import r34_joint as joint
from . import r34_lock as lock


def _series():
    clean = lock.DATA / "clean"
    gvz = pd.read_csv(clean / "gvz_2015_2020.csv", usecols=["date", "GVZ"])
    treasury = pd.read_csv(clean / "treasury_10y_2015_2020.csv", usecols=["date", "real10"])
    code = "CFTC_Contract_Market_Code"
    cot = pd.read_csv(
        clean / "cot_gold_disagg_2015_2020.csv",
        dtype={code: str},
        usecols=[
            code,
            "as_of_tuesday",
            "M_Money_Positions_Long_All",
            "M_Money_Positions_Short_All",
        ],
    )
    if (len(gvz), len(cot), len(treasury)) != (1507, 313, 1501) or not (
        cot[code].str.strip() == "088691"
    ).all():
        raise ValueError("unexpected R34 series coverage or market")
    return gvz, cot, treasury


def _tracks(m, releases, payload, out):
    bars = N._bars(m)
    if len(bars) != 141_829:
        raise ValueError("R33 M15 coverage drift")
    legacy = N.features(bars, strict=False)
    candidates = N.native_candidates(legacy, m, fills.SWAP_BUY, archived=True)
    control, _ = gates.native_parity(candidates)
    decisions = np.array([g.decision_ns for g in candidates], np.int64)
    draws = events.shuffle_dates(releases, bars)
    a = gates.run(
        candidates,
        m,
        *_series(),
        events.event_masks(releases, decisions),
        events.event_placebos(releases, decisions, draws),
    )
    b = fms.run(m, legacy, releases, draws[: fms.DRAWS], out)
    if b["joint_candidates"] and not b["k1"]["pass"]:
        raise ValueError("Joint without K1")
    j = joint.run(
        fms.market(m, legacy),
        releases,
        b["joint_candidates"],
        payload["inputs"]["r31"]["h1_is"],
        out,
    )
    if any(name not in gates.CONTROLS for name in a["passing"]):
        raise ValueError("diagnostic entered the tested family")
    stop = bool(a["passing"] or j["owner_stop"])
    return {
        "status": "OWNER_DECISION_REQUIRED" if stop else "NO_PROMOTION",
        "gates": a,
        "fms": b,
        "joint": j,
        "event_windows": events.event_windows(
            releases, decisions, [g.decision_ns for g in control]
        ),
        "event_moves": events.event_moves(m, releases),
        "draws_sha256": hashlib.sha256(draws.tobytes()).hexdigest(),
    }


def _json_scalar(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value))


def evaluate():
    """No input, split, seed, retry or partial-run switches."""
    payload = lock.verify()
    report = dict(
        lock_sha256=lock.digest(lock.LOCK),
        scope=payload["scope"],
        deployment="DEPLOYMENT_BLOCKED",
        cost_status=payload["cost_status"],
        reserved_read=False,
        status="NO_RESULT",
    )
    if payload["status"] != "READY_FOR_IS" or not payload["structural_check"]["passed"]:
        return dict(report, reason="A1.3 structural clock failed")
    out = lock.OUT / "evaluation"
    out.mkdir(exist_ok=False)
    m = N._minutes()
    if events.structural_check(m.index) != payload["structural_check"]:
        raise ValueError("loaded IS timestamp structure differs from lock")
    releases = events.load_events(lock.DATA)
    report["alignment"] = events.alignment_qa(m, releases)
    if not report["alignment"]["passed"]:
        report["reason"] = "A1.3 alignment failed"
    else:
        report["parity"] = anchor.fill_parity()
        if not report["parity"]["passed"]:
            report["reason"] = "R33 fill parity failed"
        else:
            report.update(_tracks(m, releases, payload, out))
    if lock.verify() != payload:
        raise ValueError("registration changed during evaluation")
    # This final receipt alone marks a complete evaluation.
    encoded = json.dumps(report, default=_json_scalar, indent=2, allow_nan=False)
    with (out / "result.json").open("x") as file:
        file.write(encoded)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("lock", "verify", "evaluate"))
    args = parser.parse_args()
    if args.command == "evaluate":
        result = evaluate()
        print(
            json.dumps({k: result[k] for k in ("status", "reason", "lock_sha256") if k in result})
        )
        return 2 if result["status"] == "NO_RESULT" else 0
    receipt = lock.create() if args.command == "lock" else lock.verify()
    print(
        json.dumps(
            {
                "command": args.command,
                "registration": receipt["registration"],
                "sha256": lock.digest(lock.LOCK),
                "status": receipt["status"],
                "structural_check": receipt["structural_check"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
