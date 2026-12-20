"""R30 IS-only orchestration. Immutable prior inputs, isolated rule sets and receipts."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
import shutil
from time import perf_counter
import numpy as np

from . import r30_engine as en, run_harvest_r29 as prior
from . import harvest_r29_grid as grid, harvest_r29_shards as shards
from .harvest_r29_data import ROOT, digest, load_window
from .run_harvest_r29 import read, dump

DOC = ROOT / "docs/research/2026-12-19/weekly-harvest-r30/PREREGISTER.md"
PRIOR = ROOT / "runs/weekly-harvest-r29-20261219-v2/registration.json"
DEFAULT = ROOT / "runs/weekly-harvest-r30-20261219"


def ensure_open(out):
    if (out / "lock.json").exists() or (out / "audit_started.json").exists():
        raise ValueError("sealed R30")


def inputs(kit):
    frames, costs, anchor, view = load_window(kit)
    if prior.pins(kit, anchor, view) != read(PRIOR)["manifest"]:
        raise ValueError("prior source or IS input drift")
    sources = [
        Path(__file__),
        Path(en.__file__),
        DOC,
        PRIOR,
        ROOT / "tests/test_r30_engine.py",
        ROOT / "tests/test_r30_runner.py",
    ]
    return (
        frames,
        costs,
        anchor,
        dict(source={p.name: digest(p) for p in sources}, views=view, paths=19945440, arms=en.ARMS),
    )


def verify_views(out):
    for k, h in read(out / "views.json").items():
        if digest(out / k) != h:
            raise ValueError("R30 IS view drift")
    prior.require_qualified(read(out / "preflight/native.json"))
    prior.initialize(out)


def check_path(stack, p, adaptive, expected, *, prefix=False):
    from .r30_reference import account

    ids, why, tiers, trace, labels = account(stack, p, "is", adaptive)
    selected, skip, levels = en.choose(stack, p, adaptive)
    if not all(np.array_equal(a, b) for a, b in ((ids, selected), (why, skip), (tiers, levels))):
        raise ValueError("decision/term mismatch")
    rows = stack[tiers[ids], ids]
    metrics = prior.replay.oracle_metrics(rows)
    metrics.update(
        trades=len(rows), fx_net=sum(rows["net"][rows["sym"] != 2]), swap=sum(rows["swap"])
    )
    for k, x in metrics.items():
        if abs(expected[k] - x) > 1e-8:
            raise ValueError(f"metric discrepancy {k}")
    if prefix:
        for cut in [*en.YEAR[2:6], *(x.value for x in prior.causal._CUTS)]:
            keep = stack[0]["t"] < cut
            if not keep.any():
                raise ValueError("empty prefix")
            before = stack[:, keep].copy()
            before["net"][before["known"] >= cut] *= -2.0
            changed = stack.copy()
            changed["risk"][:, ~keep] *= 100
            for altered in (before, changed):
                actual, why2, tiers2 = en.choose(altered, p, adaptive)
                if (
                    not np.array_equal(why2[: keep.sum()], why[keep])
                    or not np.array_equal(tiers2[: keep.sum()], tiers[keep])
                    or not np.array_equal(actual[actual < keep.sum()], ids[ids < keep.sum()])
                ):
                    raise ValueError("unstable account prefix")
                settled = rows[rows["known"] < cut]
                new = altered[tiers2[actual], actual]
                if not np.array_equal(settled, new[new["known"] < cut]):
                    raise ValueError("settled prefix differs")
    return ids, why, tiers, trace, labels


def worker(i, *, adaptive):
    return en.calculate(i, adaptive)


def fingerprint(out, arm):
    return digest(out / "registration.json") + "-" + arm + "-" + digest(out / "engine.json")


def run_arm(out, arm, pilot, workers):
    adaptive = arm == "reserve"
    folder = out / arm
    fp = fingerprint(out, arm)
    start = perf_counter()
    ids = grid.PILOT_IDS if pilot else range(len(grid.GRID))
    if not pilot:
        proof = read(folder / "pilot.json")
        if (
            proof["fingerprint"] != fp
            or proof["parity"] != 36
            or shutil.disk_usage(out).free < 2 * proof["estimated_bytes"] + 2**30
        ):
            raise ValueError("pilot or disk guard")
    records = shards.sweep(
        folder,
        fp,
        partial(worker, adaptive=adaptive),
        ids,
        workers,
        initializer=prior.initialize,
        initargs=(out,),
    )
    measure = dict(
        paths=sum(r["rows"] for r in records),
        bytes=sum(r["bytes"] for r in records),
        digests=[r["digest"] for r in records],
        fingerprint=fp,
        workers=workers,
    )
    if pilot:
        count = 0
        for j, i in enumerate(ids):
            raw = shards.read_shard(folder, i, fp)
            offset = j % 10
            a, b, _ = list(en.batches(i))[offset]
            for cfg, stack in (((j % 9) * 18 + j, a), (162 + j % 9 * 36 + j // 9 * 18 + j, b)):
                expected = {k: v[cfg * 10 + offset] for k, v in raw.items()}
                check_path(stack, prior.params(i, cfg), adaptive, expected, prefix=True)
                count += 1
        measure.update(parity=count, estimated_bytes=measure["bytes"] * 114)
    measure["seconds"] = perf_counter() - start
    dump(folder / ("pilot.json" if pilot else "sweep.json"), measure)
    print(arm, measure["paths"], "paths", measure["seconds"], "seconds", flush=True)


def main():
    parser = ArgumentParser()
    parser.add_argument("phase", choices=["register", "validate", "pilot", "sweep"])
    parser.add_argument("--kit", type=Path, default=Path("../c22-weekly-loop-tune"))
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    out = args.out.resolve()
    if (
        out.parent != ROOT / "runs"
        or not out.name.startswith("weekly-harvest-r30-")
        or out.name.endswith("control")
    ):
        raise ValueError("invalid output")
    ensure_open(out)
    frames, costs, anchor, pins = inputs(args.kit)
    reg = out / "registration.json"
    if args.phase == "register":
        if reg.exists():
            raise FileExistsError(reg)
        dump(reg, dict(utc=datetime.now(timezone.utc).isoformat(), **pins))
        print("Registered", digest(reg))
        return
    registered = read(reg)
    if registered["source"] != pins["source"] or registered["views"] != pins["views"]:
        raise ValueError("engine drift")
    if args.phase == "validate":
        if (out / "views.json").exists():
            raise FileExistsError("validated")
        prior.validate(out, frames, costs, anchor)
        verify_views(out)
        return
    verify_views(out)
    from . import r30_reference as scalar

    dump(
        out / "engine.json",
        dict(
            reference=digest(Path(scalar.__file__)),
            tests=digest(ROOT / "tests/test_r30_reference.py"),
            prepared=digest(out / "views.json"),
        ),
    )
    for arm in en.ARMS:
        target = out / arm / (args.phase + ".json")
        if target.exists():
            if read(target)["fingerprint"] != fingerprint(out, arm):
                raise ValueError("drift")
            continue
        run_arm(out, arm, args.phase == "pilot", args.workers)


if __name__ == "__main__":
    main()
