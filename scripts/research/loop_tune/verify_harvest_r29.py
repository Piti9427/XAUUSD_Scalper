"""R29 independent IS evidence checks and mutually exclusive audit claim."""

import json
import math
import os
import re
from numbers import Real
from pathlib import Path
from collections import defaultdict
import numpy as np

from . import harvest_r29_replay as replay
from .harvest_r21 import DAY, HOUR, week, rollovers
from .harvest_r29_data import ROOT, digest
from .harvest_r29_scoring import allowance

RUNS = ROOT / "runs"


def _claim(path, record):
    with path.open("xb") as f:
        f.write(record)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def begin_audit(run_dir, expected_hash):
    path = Path(run_dir).absolute()
    lock = path / "lock.json"
    shared = RUNS / "weekly-harvest-r29-control"
    if (
        path.resolve() != path
        or path.parent != RUNS
        or not re.fullmatch(r"weekly-harvest-r29-\d{8}(?:-v[1-9][0-9]*)?", path.name)
        or shared.is_symlink()
        or lock.is_symlink()
        or digest(lock) != expected_hash
    ):
        raise ValueError("unverified audit directory or hash")
    data = json.loads(lock.read_text())
    if (
        any(data.get(k) is not True for k in ("is_verified", "native_parity", "full_coverage"))
        or type(data.get("representative")) is not int
        or data["representative"] < 0
    ):
        raise ValueError("audit prerequisites absent")
    proof = {"lock_sha256": expected_hash, "representative": data["representative"]}
    raw = json.dumps(proof, sort_keys=True).encode()
    shared.mkdir(exist_ok=True)
    _claim(shared / "audit_started.json", raw)
    _claim(path / "audit_started.json", raw)
    return proof


def verify_center(rows, selected, reasons, expected, params, *, cost=None):
    if (
        np.any(np.diff(rows["t"]) < 0)
        or (rows["decision"] > rows["t"]).any()
        or (rows["t"] < replay.YEAR[0]).any()
        or (rows["ex"] >= replay.YEAR[-1]).any()
        or (rows["ex"] < rows["t"]).any()
        or (rows["known"] < rows["ex"]).any()
        or not np.isin(rows["sym"], (0, 1, 2)).all()
        or not np.isin(rows["side"], (-1, 1)).all()
        or len(set(zip(rows["t"], rows["sym"], rows["tie"]))) != len(rows)
        or any(not np.isfinite(rows[k]).all() for k in ("risk", "net", "swap", "est"))
    ):
        raise ValueError("invalid event stream")
    chosen, codes = replay.reference(rows, *params)
    if list(selected) != chosen or not np.array_equal(reasons, codes):
        raise ValueError("altered admission")
    _, _, policy, D, weekly = params
    cash = peak = fx = high = 400.0
    prev = known = -1
    weeks = defaultdict(float)
    losses = defaultdict(int)
    used = set()
    halts = set()
    net = dd = early = recent = swap = fxnet = 0.0
    late = charged = 0
    for r in rows[selected]:
        t = int(r["t"])
        ex = int(r["ex"])
        w = week(t)
        gold = r["sym"] == 2
        slot = w if weekly else t // DAY
        if (
            t <= known
            or (prev >= 0 and t - prev < HOUR // 2)
            or t // DAY in halts
            or weeks[w] >= 15
            or losses[w] >= 2
            or (weeks[w] > 0.005 and (not policy or not gold))
            or (not gold and slot in used)
            or not 0
            < r["risk"]
            <= allowance(cash, peak, cash if gold else fx, peak if gold else high, D)
        ):
            raise ValueError("invalid admission")
        prev, known = ex, r["known"]
        cash += r["net"]
        peak = max(peak, cash)
        net += r["net"]
        dd = max(dd, 100 * (peak - cash) / peak)
        swap += r["swap"]
        weeks[week(ex)] += r["net"]
        if r["net"] < 0:
            losses[week(ex)] += 1
            halts.add(ex // DAY)
        if gold:
            continue
        used.add(slot)
        fx += r["net"]
        high = max(high, fx)
        fxnet += r["net"]
        if ex < replay.YEAR[4]:
            early += r["net"]
        else:
            recent += r["net"]
        delayed = ex > t // DAY * DAY + 16 * HOUR
        if delayed != bool(r["late"]):
            raise ValueError("late fill")
        if cost is not None and not math.isclose(
            r["swap"], cost[r["sym"], r["side"]] * rollovers(t, ex, 2), abs_tol=1e-12
        ):
            raise ValueError("swap mismatch")
        late += int(delayed)
        charged += int(r["swap"] != 0)
    result = dict(
        net=net,
        dd_pct=dd,
        wins=sum(int(v > 0.005) for v in weeks.values()),
        losses=sum(int(v < -0.005) for v in weeks.values()),
        trades=len(chosen),
        late=late,
        charged=charged,
        fx_net=fxnet,
        fx_late=late,
        fx_charged=charged,
        early=early,
        recent=recent,
        swap=swap,
    )
    for k, x in result.items():
        v = expected.get(k)
        if (
            isinstance(v, bool)
            or not isinstance(v, Real)
            or not math.isclose(x, v, rel_tol=0, abs_tol=0 if isinstance(x, int) else 1e-8)
        ):
            raise ValueError(f"invalid {k}")
    if expected.get("weeks", 314) != 314:
        raise ValueError("missing weeks")
    return dict(
        result,
        weeks=314,
        perfect=result["wins"] == 314,
        fx_flat=not (late or charged),
        balance_dd_pass=bool(dd <= 15),
        stress_blocks_positive=bool(early > 0 and recent > 0),
    )
