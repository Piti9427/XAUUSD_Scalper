"""R34 v2. Append-only Mac IS run bound to the failed v1 receipt and its frozen design."""

import argparse
from datetime import datetime, timezone
import json
import os
import re
from tempfile import NamedTemporaryFile

from . import r34_lock as V1
from . import r34_run as D
from . import r34v2_clock as clock

PARENT_SHA = "84e35e285b5f653ce5dacabcf4218a56b8eeb59f67e0e5b19168d845a57b60ed"
DOC = V1.DOC.parent.with_name("weekly-harvest-r34-v2") / "PREREGISTER.md"
OUT = V1.OUT.with_name("weekly-harvest-r34-20261220-v2")
LOCK = OUT / "lock.json"


def sources():
    paths = list(V1.HERE.glob("r34v2_*.py"))
    for path in paths:
        if re.search(r"\bmps[^\s\"']*\.csv", path.read_text(), re.I):
            raise ValueError(f"excluded input referenced in {path.name}")
    paths.extend((V1.ROOT / "tests").glob("test_weekly_r34v2*.py"))
    return {str(p.relative_to(V1.ROOT)): V1.digest(p) for p in sorted(paths)}


def manifest():
    if V1.digest(V1.LOCK) != PARENT_SHA:
        raise ValueError("unexpected R34 v1 parent")
    parent = V1.verify()
    if (
        parent["registration"] != "LOCKED"
        or parent["status"] != "NO_RESULT"
        or parent["structural_check"]["passed"]
    ):
        raise ValueError("v2 requires the original A1.3 stop")
    evidence = clock.evidence(parent["structural_check"])
    return {
        "study": "weekly-harvest-r34-20261220-v2",
        "scope": "IS 2015-2020 only",
        "registration": "LOCKED",
        "parent_sha256": PARENT_SHA,
        "preregister_sha256": V1.digest(DOC),
        "sources": sources(),
        "design": parent["design"],
        "inputs": parent["inputs"],
        "structural_check": evidence,
        "status": "READY_FOR_IS" if evidence["passed"] else "NO_RESULT",
        "cost_status": "COST_INCONCLUSIVE",
        "live_promotion": "BLOCKED",
    }


def _publish(path, data):
    """Only link a fully serialized receipt. Never replace an existing name."""
    payload = (
        json.dumps(data, sort_keys=True, indent=2, default=D._json_scalar, allow_nan=False).encode()
        + b"\n"
    )
    with NamedTemporaryFile(dir=path.parent) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


def create():
    if LOCK.exists() or (OUT / "evaluation").exists():
        raise FileExistsError("v2 already locked or evaluated")
    payload = manifest()
    OUT.mkdir(parents=True, exist_ok=True)
    _publish(LOCK, payload)
    return payload


def verify():
    if not LOCK.is_file() or LOCK.is_symlink():
        raise ValueError("missing or invalid v2 lock")
    sealed = LOCK.read_bytes()
    current = manifest()
    if V1.encode(current) != sealed:
        raise ValueError("v2 registration drift")
    return current


def evaluate():
    payload = verify()
    report = dict(
        lock_sha256=V1.digest(LOCK),
        scope=payload["scope"],
        started_utc=datetime.now(timezone.utc).isoformat(),
        deployment="DEPLOYMENT_BLOCKED",
        cost_status=payload["cost_status"],
        reserved_read=False,
        status="NO_RESULT",
    )
    check = payload["structural_check"]
    if not check["passed"]:
        return dict(report, reason="structural_check")
    out = OUT / "evaluation"
    out.mkdir(exist_ok=False)
    _publish(
        out / "started.json",
        {"lock_sha256": report["lock_sha256"], "started_utc": report["started_utc"]},
    )
    stage = "tape"
    try:
        m = D.N._minutes()
        if clock.index_digest(m.index) != check["index_sha256"]:
            raise ValueError("M1 tape labels differ from structural check")
        stage = "alignment"
        releases = D.events.load_events(V1.DATA)
        qa = D.events.alignment_qa(m, releases)
        report["alignment"] = qa
        _publish(out / "alignment.json", qa)
        if not qa["passed"]:
            report["reason"] = stage
        else:
            stage = "fill_parity"
            parity = D.anchor.fill_parity()
            report["parity"] = parity
            _publish(out / "parity.json", parity)
            if not parity["passed"]:
                report["reason"] = stage
            else:
                stage = "IS"
                report.update(D._tracks(m, releases, payload, out))
        stage = "integrity"
        if verify() != payload:
            raise ValueError("v2 changed during evaluation")
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        _publish(out / "result.json", report)
    except Exception as exc:
        # The failed stage stays visible. Partial tables cannot be consumed as a verdict.
        _publish(
            out / "result.json",
            dict(
                status="NO_RESULT",
                reason=stage,
                error_type=type(exc).__name__,
                lock_sha256=report["lock_sha256"],
                reserved_read=False,
                deployment="DEPLOYMENT_BLOCKED",
            ),
        )
        raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("lock", "verify", "evaluate"))
    cmd = parser.parse_args().command
    result = {"lock": create, "verify": verify, "evaluate": evaluate}[cmd]()
    summary = {"command": cmd, "lock_sha256": V1.digest(LOCK), "status": result["status"]}
    if "structural_check" in result:
        summary["structure"] = result["structural_check"]["passed"]
    if "alignment" in result:
        summary["strata"] = result["alignment"]["strata"]
    if "reason" in result:
        summary["reason"] = result["reason"]
    print(json.dumps(summary))
    return 2 if cmd == "evaluate" and result["status"] == "NO_RESULT" else 0


if __name__ == "__main__":
    raise SystemExit(main())
