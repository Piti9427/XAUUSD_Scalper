"""Run R29 locally. Research-only, no sender, no reserved-window fallback."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from itertools import product
import hashlib
import json
import sys
import shutil
import resource

import numpy as np
import pandas as pd
import pyarrow
import numba

from . import harvest_r29_data as data, harvest_r29_grid as grid, harvest_r29_fast as fast
from . import harvest_r29_native as native, harvest_r29_signals as signals
from . import harvest_r29_causality as causal, harvest_r29_replay as replay
from . import harvest_r29_shards as shards
from .verify_harvest_r29 import verify_center
from .harvest_r22 import make_tape
from .weekly_challengers import BASE, STRESS, split_bounds
from .harvest_r28_signals import SESSIONS

DOC = data.ROOT / "docs/research/2026-12-19/weekly-harvest-r29/PREREGISTER.md"
PLAN = data.ROOT / "docs/superpowers/plans/2026-12-19-weekly-harvest-r29.md"
DESIGN = data.ROOT / "docs/superpowers/specs/2026-12-19-weekly-harvest-r29-design.md"
SLICES = tuple(product(grid.SCALES, grid.COSTS))
SCENARIOS = {"base": BASE, "stress": STRESS}
_CACHE = {}


def encode(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    raise TypeError(type(obj))


def dump(path, obj):
    payload = json.dumps(obj, indent=2, allow_nan=False, default=encode, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text() != payload:
            raise ValueError(f"changed receipt {path.name}")
        return
    path.write_text(payload)


def read(path):
    return json.loads(path.read_bytes())


def pins(kit, anchor, view):
    code = Path(__file__).parent
    files = [
        *code.glob("*harvest_r29*.py"),
        *(data.ROOT / "tests").glob("*harvest_r29*.py"),
        DOC,
        PLAN,
        DESIGN,
    ]
    return dict(
        views=view,
        prior_registration=data.verify_prior(kit),
        sources={p.name: data.digest(p) for p in files},
        native_sources={p.name: data.digest(p) for p in native.source_paths()},
        risk=native.veto_digest(anchor),
        grid=hashlib.sha256(repr((grid.GRID, tuple(grid.cells(0)))).encode()).hexdigest(),
        environment=[
            sys.version,
            np.__version__,
            pd.__version__,
            numba.__version__,
            pyarrow.__version__,
        ],
        scope="IS",
        live_promotion="BLOCKED",
        paths=len(grid.GRID) * grid.FULL_ROWS,
    )


def require_qualified(proof):
    if proof.get("passed") is not True:
        raise ValueError("unreconciled native control, audit closed")


def initialize(out):
    global _CACHE
    root = Path(out) / "inputs-is"
    _CACHE = {
        "array": np.load(root / "events.npy", mmap_mode="r", allow_pickle=False),
        "index": read(root / "offsets.json"),
    }


def get(key):
    start, end = _CACHE["index"][key]
    return _CACHE["array"][start:end]


def batches(i):
    cfg = grid.GRID[i]
    for scale, case in SLICES:
        parts = [
            get(f"{scale}/{case}/{cfg[3]}/{s}/{r}") for s, r in zip(SESSIONS, cfg[:3], strict=True)
        ]
        yield replay.merge(*parts), get(case + "/gold"), get(case + "/anchor")


def calculate(cases, weekly):
    out = np.empty((grid.FULL_ROWS, len(fast.FIELDS)))
    for j, (fx, gold, anchor) in enumerate(cases):
        for rows, first, last, policies in (
            (fx, 0, grid.FX_ROWS, 1),
            (replay.merge(fx, gold), grid.FX_ROWS, grid.FULL_ROWS, 2),
        ):
            out[first + j : last : 10] = fast.batch(
                rows, anchor, weekly, policies, len(fast.FIELDS)
            )
    columns = {k: out[:, i] for i, k in enumerate(fast.FIELDS)}
    if not np.allclose(columns["fx_net"] + columns["gold_net"], columns["net"], rtol=0, atol=1e-8):
        raise ValueError("attribution discrepancy")
    if not np.allclose(columns["early"] + columns["recent"], columns["fx_net"], rtol=0, atol=1e-8):
        raise ValueError("FX block discrepancy")
    return columns


def worker(i):
    return calculate(batches(i), grid.GRID[i][-1] == "weekly")


def validate(out, frames, costs, anchor):
    pre = out / "preflight"
    inputs = out / "inputs-is"
    inputs.mkdir(exist_ok=True)
    lo, hi = split_bounds("is")
    tests = causal.check_prefixes(frames)
    dump(pre / "fx_causality.json", tests)
    print("FX prefix checks", len(tests), flush=True)
    proof, gold = native.native_is(anchor, costs["XAUUSD"].swap_long)
    dump(pre / "native.json", proof)
    print(
        "Native",
        json.dumps({k: v for k, v in proof.items() if k != "causality"}, default=encode),
        flush=True,
    )
    veto = native.veto_is(anchor)
    if not proof["passed"]:
        gold = veto
    books = {s: signals.prepare(frames, lo, hi, s) for s in grid.SCALES}
    pd.DataFrame([r for book in books.values() for r in book.coverage]).to_csv(
        pre / "coverage.csv", index=False
    )
    tapes = {s: make_tape(frames[s], lo, hi) for s in data.FX}
    streams = {}
    controls = {}
    for case, scenario in SCENARIOS.items():
        a = replay.gold_events(veto, frames["XAUUSD"], scenario)
        streams[case + "/anchor"] = a
        streams[case + "/gold"] = replay.gold_events(gold, frames["XAUUSD"], scenario)
        controls[case] = replay.oracle_metrics(a)
        if (
            len(a) != 128
            or round(controls[case]["net"], 2) != {"base": 347.24, "stress": 295.27}[case]
        ):
            raise ValueError("changed R8")
        cache = {}
        for scale, book in books.items():
            for profile in signals.session.PROFILES:
                for (session, rule), orders in book.components(profile).items():
                    streams[f"{scale}/{case}/{profile}/{session}/{rule}"] = replay.fx_events(
                        orders, tapes, costs, scenario, cache
                    )
    dump(pre / "controls.json", controls)
    offsets = {}
    start = 0
    for k, arr in streams.items():
        offsets[k] = (start, start + len(arr))
        start += len(arr)
    dump(inputs / "offsets.json", offsets)
    arr = np.concatenate(list(streams.values()))
    if (
        np.any(arr["t"] < lo.value)
        or np.any(arr["ex"] >= hi.value)
        or np.any(arr["known"] > hi.value)
    ):
        raise ValueError("unbounded event")
    np.save(inputs / "events.npy", arr, allow_pickle=False)
    dump(
        out / "views.json",
        {
            str(p.relative_to(out)): data.digest(p)
            for p in [*inputs.iterdir(), *pre.iterdir()]
            if p.is_file()
        },
    )


def params(i, config_id):
    c = grid.configs(i)[config_id]
    return (
        grid.SCORERS.index(c.scorer),
        grid.FILTERS.index(c.filter),
        int(c.weekly_policy == "continuation"),
        c.dd_pct,
        grid.GRID[i][-1] == "weekly",
    )


def verify_path(rows, anchor, p, expected, costs, case):
    chosen, reasons = fast.compare(rows, *p)
    rates = {
        (k, side): SCENARIOS[case].swap(costs[s].swap_per_night(side))
        for k, s in enumerate(data.FX)
        for side in (-1, 1)
    }
    verified = verify_center(rows, chosen, reasons, expected, p, cost=rates)
    filled = rows[chosen]
    fx = filled[filled["sym"] != 2]
    add = replay.oracle_metrics(np.concatenate([anchor, fx]))
    for field, target in (("net", "add_net"), ("dd_pct", "add_dd"), ("wins", "add_wins")):
        if abs(expected[target] - add[field]) > 1e-8:
            raise ValueError("additive mismatch")
    return verified, chosen, reasons


def check_prefix(rows, params):
    baseline = replay.reference(rows, *params)[1]
    for t in [
        *replay.YEAR[2:6],
        pd.Timestamp("2018-06-15T12Z").value,
        pd.Timestamp("2018-06-14T13Z").value,
    ]:
        earlier = rows["t"] < t
        if not earlier.any():
            raise ValueError("no prefix")
        changed = rows[earlier].copy()
        changed["net"][changed["known"] >= t] *= -2.0
        if not np.array_equal(baseline[earlier], replay.reference(changed, *params)[1]):
            raise ValueError("later settlement changed prior admission")
        changed = rows.copy()
        changed["risk"][~earlier] *= 100.0
        if not np.array_equal(baseline[earlier], replay.reference(changed, *params)[1][earlier]):
            raise ValueError("later risk changed prior admission")


def pilot(out, fp, costs):
    initialize(out)
    start = perf_counter()
    checks = []
    for j, i in enumerate(grid.PILOT_IDS):
        part = list(batches(i))
        values = calculate(part, grid.GRID[i][-1] == "weekly")
        for cfg in ((j % 9) * 18 + j, 162 + (j % 9) * 36 + (j // 9) * 18 + j):
            cell = j % 10
            fx, gold, anchor = part[cell]
            rows = fx if cfg < 162 else replay.merge(fx, gold)
            p = params(i, cfg)
            record = {k: v[cfg * 10 + cell] for k, v in values.items()}
            verify_path(rows, anchor, p, record, costs, SLICES[cell][1])
            check_prefix(rows, p)
            checks.append((i, cfg, cell, len(rows)))
    print("Scalar parity", len(checks), flush=True)
    timings = []
    for workers, lo, hi in ((1, 0, 3), (2, 3, 9), (4, 9, 18)):
        mark = perf_counter()
        receipts = shards.sweep(
            out, fp, worker, grid.PILOT_IDS[lo:hi], workers, initializer=initialize, initargs=(out,)
        )
        timings.append(
            dict(
                workers=workers,
                elapsed=perf_counter() - mark,
                bytes=sum(item["bytes"] for item in receipts),
            )
        )
    dump(
        out / "pilot.json",
        dict(
            checks=checks,
            paths=18 * grid.FULL_ROWS,
            timings=timings,
            elapsed=perf_counter() - start,
            maxrss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            estimated_bytes=sum(r["bytes"] for r in timings) * 114,
        ),
    )


def sweep(out, fp, workers):
    proof = read(out / "pilot.json")
    if (
        len(proof["checks"]) != 36
        or shutil.disk_usage(out).free < proof["estimated_bytes"] * 2 + 2**30
    ):
        raise ValueError("pilot or storage guard")
    start = perf_counter()
    receipts = shards.sweep(
        out, fp, worker, range(len(grid.GRID)), workers, initializer=initialize, initargs=(out,)
    )
    dump(
        out / "sweep.json",
        dict(
            elapsed=perf_counter() - start,
            workers=workers,
            paths=sum(r["rows"] for r in receipts),
            bytes=sum(r["bytes"] for r in receipts),
            digests=[r["digest"] for r in receipts],
        ),
    )


def main():
    parser = ArgumentParser()
    parser.add_argument("phase", choices=["preflight", "register", "validate-is", "pilot", "sweep"])
    parser.add_argument("--kit", type=Path, default=Path("../c22-weekly-loop-tune"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", default="auto")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    if (
        out.parent != data.ROOT / "runs"
        or not out.name.startswith("weekly-harvest-r29-")
        or out.name.endswith("control")
    ):
        raise ValueError("invalid R29 run directory")
    frames, costs, anchor, view = data.load_window(args.kit)
    manifest = pins(args.kit, anchor, view)
    reg = out / "registration.json"
    phase = args.phase
    if phase == "preflight":
        print(
            "IS only",
            len(anchor),
            {k: len(v) for k, v in frames.items()},
            shutil.disk_usage(out.parent).free,
        )
        return
    if phase == "register":
        if reg.exists():
            raise FileExistsError(reg)
        dump(reg, dict(utc=datetime.now(timezone.utc).isoformat(), manifest=manifest))
        print("Registered", data.digest(reg))
        return
    if read(reg)["manifest"] != manifest:
        raise ValueError("input or code drift")
    if phase == "validate-is":
        validate(out, frames, costs, anchor)
        return
    for k, v in read(out / "views.json").items():
        if data.digest(out / k) != v:
            raise ValueError("input view drift")
    fp = data.digest(reg)
    if phase == "pilot":
        pilot(out, fp, costs)
    if phase == "sweep":
        sweep(out, fp, 4 if args.workers == "auto" else int(args.workers))


if __name__ == "__main__":
    main()
