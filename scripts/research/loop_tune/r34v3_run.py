"""Mac-only R34 v3. Separate calendar, clock and price prerequisites. One evaluation."""

import argparse
from datetime import datetime, timezone
import json
import re
from zipfile import ZipFile

from . import r34_lock as V1
from . import r34_run as D
from . import r34v2_run as V2
from . import r34v3_calendar as calendar
from . import r34v3_clock as clock
from . import r34v3_response as response

PARENT_SHA = "b3d02434fa7bb7f0a515941927de2531069208caea72685382cc0b816e1acc5e"
RECEIPTS = {
    "alignment.json": "e7bb7215b29828b333d07c719087bec238ee8add16031831292a535a2a069420",
    "result.json": "b624bc04983fe44cb3c1fdc5af6bd3badc95a28320b060f66a2d846a7a5cd5e1",
}
DOC = V1.DOC.parent.with_name("weekly-harvest-r34-v3") / "PREREGISTER.md"
OUT = V1.OUT.with_name("weekly-harvest-r34-20261220-v3")
LOCK = OUT / "lock.json"


def sources():
    paths = list(V1.HERE.glob("r34v3_*.py"))
    for path in paths:
        if re.search(r"\bmps[^\s\"']*\.csv", path.read_text(), re.I):
            raise ValueError(f"excluded input referenced in {path.name}")
    paths.extend((V1.ROOT / "tests").glob("test_weekly_r34v3*.py"))
    return {str(p.relative_to(V1.ROOT)): V1.digest(p) for p in sorted(paths)}


def _previous():
    prior = V2.OUT / "evaluation"
    for name, sha in RECEIPTS.items():
        if V1.digest(prior / name) != sha:
            raise ValueError(f"v2 evidence drift: {name}")
    r = json.loads((prior / "result.json").read_bytes())
    alignment = json.loads((prior / "alignment.json").read_bytes())
    if (
        r["lock_sha256"] != PARENT_SHA
        or r["status"] != "NO_RESULT"
        or r["reason"] != "alignment"
        or r["reserved_read"] is not False
        or r["alignment"] != alignment
        or alignment["passed"] is not False
        or len(alignment["events"]) != 191
    ):
        raise ValueError("unexpected v2 outcome")
    return alignment


def manifest():
    if V1.digest(V2.LOCK) != PARENT_SHA:
        raise ValueError("unexpected R34 v2 parent")
    _previous()
    parent = V2.verify()
    if (
        parent["registration"] != "LOCKED"
        or parent["status"] != "READY_FOR_IS"
        or not parent["structural_check"]["passed"]
    ):
        raise ValueError("v2 structural evidence required")
    return {
        "study": "weekly-harvest-r34-20261220-v3",
        "scope": "IS 2015-2020 only",
        "registration": "LOCKED",
        "parent_sha256": PARENT_SHA,
        "v2_evidence": RECEIPTS,
        "preregister_sha256": V1.digest(DOC),
        "sources": sources(),
        "calendar_sources": calendar.extra_pins(),
        "design": parent["design"],
        "inputs": parent["inputs"],
        "structural_check": parent["structural_check"],
        "qa": dict(
            calendar="exact",
            clock="exact",
            price="A1.3",
            events=191,
            strata=4,
            minimum_percent=80,
            peak_radius=10,
            hit_radius=2,
            date_reference="diagnostic only",
        ),
        "status": "READY_FOR_QA",
        "cost_status": "COST_INCONCLUSIVE",
        "live_promotion": "BLOCKED",
    }


def create():
    if LOCK.exists() or (OUT / "evaluation").exists() or (OUT / "receipt.json").exists():
        raise FileExistsError("v3 already locked or evaluated")
    payload = manifest()
    OUT.mkdir(parents=True, exist_ok=True)
    V2._publish(LOCK, payload)
    return payload


def _check_lock():
    if not LOCK.is_file() or LOCK.is_symlink():
        raise ValueError("missing or invalid v3 lock")
    sealed = LOCK.read_bytes()
    current = manifest()
    if V1.encode(current) != sealed:
        raise ValueError("v3 registration drift")
    return current


def _artifacts(out):
    return {
        str(p.relative_to(out)): V1.digest(p)
        for p in sorted(out.rglob("*"))
        if p.is_file() and p != out / "result.json"
    }


def verify():
    payload = _check_lock()
    out = OUT / "evaluation"
    seal = OUT / "receipt.json"
    if out.exists() or seal.exists():
        path = out / "result.json"
        if not path.is_file() or not seal.is_file() or seal.is_symlink():
            raise ValueError("incomplete v3 evaluation")
        if json.loads(seal.read_bytes()) != {"result_sha256": V1.digest(path)}:
            raise ValueError("v3 result drift")
        report = json.loads(path.read_bytes())
        if report["lock_sha256"] != V1.digest(LOCK) or report["artifacts"] != _artifacts(out):
            raise ValueError("evaluation evidence drift")
    return payload


def _labels():
    """Read only M1 label columns for the new price-free audit."""
    parts = []
    for year, path in enumerate(V1.N.source_paths()[1:], 2015):
        if path.suffix == ".zip":
            with ZipFile(path) as archive, archive.open(f"DAT_ASCII_XAUUSD_M1_{year}.csv") as f:
                parts.append(V1._stamps(f))
        else:
            parts.append(V1._stamps(path))
    return parts[0].append(parts[1:]).unique().sort_values()


def _audit(payload, out, report):
    """Stop both tracks on the first failed prerequisite."""
    report["reason"] = "calendar"
    events = D.events.load_events(V1.DATA)
    source = calendar.audit(events)
    V2._publish(out / "calendar.json", source)
    if not source["passed"]:
        return

    report["reason"] = "clock"
    timing = clock.audit(events, _labels())
    V2._publish(out / "clock.json", timing)
    if timing["index_sha256"] != payload["structural_check"]["index_sha256"]:
        raise ValueError("clock labels differ from v2")
    if not timing["passed"]:
        return

    report["reason"] = "tape"
    m = D.N._minutes()
    if clock.index_digest(m.index) != timing["index_sha256"]:
        raise ValueError("loaded M1 labels differ from price-free audit")

    report["reason"] = "price_concentration"
    price = response.audit(m, events, _previous())
    V2._publish(out / "response.json", price)
    group = price["groups"]["all"]
    if group["bins"]["missing"] != timing["price"]["missing_pair_10"]:
        raise ValueError("missing peaks disagree with timestamp coverage")
    if group["immediate"]["all"]["missing_t_pair"] != timing["price"]["missing_t_pair"]:
        raise ValueError("missing immediate moves disagree with timestamp coverage")
    if not price["passed"]:
        return

    report["reason"] = "fill_parity"
    parity = D.anchor.fill_parity()
    V2._publish(out / "parity.json", parity)
    if not parity["passed"]:
        return
    report["reason"] = "IS"
    result = D._tracks(m, events, payload, out)
    if result["draws_sha256"] != price["draws_sha256"]:
        raise ValueError("date assignments changed during IS")
    del report["reason"]
    report.update(result)


def evaluate():
    payload = verify()
    out = OUT / "evaluation"
    out.mkdir(exist_ok=False)
    start = dict(lock_sha256=V1.digest(LOCK), started_utc=datetime.now(timezone.utc).isoformat())
    V2._publish(out / "started.json", start)
    report = dict(
        start,
        scope=payload["scope"],
        status="NO_RESULT",
        deployment="DEPLOYMENT_BLOCKED",
        cost_status=payload["cost_status"],
        reserved_read=False,
    )
    try:
        _audit(payload, out, report)
        stop = report.pop("reason", None)
        report["reason"] = "integrity"
        if _check_lock() != payload or V1.digest(LOCK) != start["lock_sha256"]:
            raise ValueError("v3 changed during evaluation")
        if stop is None:
            del report["reason"]
        else:
            report["reason"] = stop
    except Exception as exc:
        report.update(status="NO_RESULT", error_type=type(exc).__name__)
        raise
    finally:
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        report["artifacts"] = _artifacts(out)
        V2._publish(out / "result.json", report)
        V2._publish(OUT / "receipt.json", {"result_sha256": V1.digest(out / "result.json")})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("lock", "verify", "evaluate"))
    cmd = parser.parse_args().command
    result = {"lock": create, "verify": verify, "evaluate": evaluate}[cmd]()
    summary = dict(command=cmd, lock_sha256=V1.digest(LOCK), status=result["status"])
    path = OUT / "evaluation/result.json"
    if path.is_file():
        receipt = json.loads(path.read_bytes())
        summary.update(
            outcome=receipt["status"], reason=receipt.get("reason"), result_sha256=V1.digest(path)
        )
    print(json.dumps(summary))
    return 2 if cmd == "evaluate" and result["status"] == "NO_RESULT" else 0


if __name__ == "__main__":
    raise SystemExit(main())
