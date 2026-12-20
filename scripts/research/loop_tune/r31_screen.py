"""R31 independent pair screening. No common account or reserved loader in this phase."""

from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
import shutil
import numpy as np

from . import run_harvest_r30 as old, r30_selection as evidence
from .run_harvest_r30 import ROOT, digest, dump, read, prior, en, grid, shards

OUT = ROOT / "runs/weekly-harvest-r31-20261219"
DOC = ROOT / "docs/research/2026-12-19/weekly-harvest-r31/PREREGISTER.md"
REGIMES = ("all", "low", "high")
PAIRS = prior.data.FX
KEYS = (
    "net",
    "dd_pct",
    "wins",
    "losses",
    "trades",
    "late",
    "charged",
    "early",
    "recent",
    "swap",
    "dry",
    "downshift",
)
COLS = [en.FIELDS.index(k) for k in KEYS]
TOTAL = len(grid.GRID) * len(REGIMES) * len(en.ARMS) * 2 * grid.FX_ROWS


def subset(stack, regime, sym=None):
    if regime not in REGIMES or sym not in (None, 0, 1):
        raise ValueError("unregistered pair or regime")
    row = stack[0]
    take = row["sym"] != 2 if sym is None else row["sym"] == sym
    if regime != "all":
        take &= (row["invalid"] != 1) & ((row["bucket"] >= 2) == (regime == "high"))
    return np.ascontiguousarray(stack[:, take])


def both(net):
    if net.shape != (2, 162, 10) or not np.isfinite(net).all():
        raise ValueError("incomplete pair table")
    return (net[:, :, 4:6] > 0).all(axis=(0, 2))


def streams(i):
    for levels in zip(*(prior.batches(k) for k in en.ladder_ids(i)), strict=True):
        fx = en.align(*(x[0] for x in levels))
        if not np.all((fx["bucket"] >= 2) == (fx[0]["bucket"] >= 2)):
            raise ValueError("tier changed volatility regime")
        yield fx, levels[0][1], levels[0][2]


def isolated(stack, weekly):
    result = np.zeros((2, 2, 162, len(KEYS)))
    for sym in range(2):
        pair = subset(stack, "all", sym)
        if pair.shape[1] == 0:
            result[:, sym, :, KEYS.index("dry")] = 314
            continue
        shifts = en.fitted(pair)
        for arm in range(2):
            # Empty anchor ensures these paths do not use gold even for summary calculations.
            raw = en.batch(
                pair,
                shifts,
                np.empty(0, dtype=prior.replay.DTYPE),
                weekly,
                1,
                bool(arm),
                len(en.FIELDS),
            )
            result[arm, sym] = raw[:, COLS]
    return result


def name(regime, arm, sym, key):
    return f"{regime}_{arm}_{sym}_{key}"


def process(i):
    data = np.empty((3, 2, 2, 162, 10, len(KEYS)))
    for j, (stack, _, _) in enumerate(streams(i)):
        for m, r in enumerate(REGIMES):
            data[m, :, :, :, j] = isolated(subset(stack, r), grid.GRID[i][-1] == "weekly")
    if not np.isfinite(data).all() or not np.allclose(
        data[..., 7] + data[..., 8], data[..., 0], atol=1e-8, rtol=0
    ):
        raise ValueError("pair ledger mismatch")
    return {
        name(r, a, s, k): data[m, a, s, :, :, n].reshape(-1)
        for m, r in enumerate(REGIMES)
        for a in range(2)
        for s in range(2)
        for n, k in enumerate(KEYS)
    }


def registration():
    frames, costs, anchor, view = old.inputs(evidence.KIT)
    registered = read(old.DEFAULT / "registration.json")
    if registered["source"] != view["source"] or registered["views"] != view["views"]:
        raise ValueError("prior inputs changed")
    paths = [
        DOC,
        Path(__file__).resolve(),
        ROOT / "tests/test_r31_screen.py",
        Path(evidence.__file__),
        old.DEFAULT / "registration.json",
        old.DEFAULT / "engine.json",
        old.DEFAULT / "views.json",
    ]
    manifest = dict(
        sources={str(p.relative_to(ROOT)): digest(p) for p in paths},
        prior=view["source"],
        inputs=view["views"],
        paths=TOTAL,
        regimes=list(REGIMES),
        arms=list(en.ARMS),
        pairs=list(PAIRS),
        columns=list(KEYS),
    )
    path = OUT / "registration.json"
    if not path.exists():
        dump(path, dict(utc=datetime.now(timezone.utc).isoformat(), manifest=manifest))
    if read(path)["manifest"] != manifest:
        raise ValueError("changed screening protocol")
    if not (OUT / "views.json").exists():
        prior.validate(OUT, frames, costs, anchor)
    old.verify_views(OUT)
    if not np.array_equal(
        prior._CACHE["array"],
        np.load(old.DEFAULT / "inputs-is/events.npy", mmap_mode="r", allow_pickle=False),
    ):
        raise ValueError("IS event drift")
    return digest(path) + "-" + digest(OUT / "views.json")


def pilot_check(fp):
    for j, i in enumerate(grid.PILOT_IDS):
        raw = shards.read_shard(OUT, i, fp, fx_only=True)
        n = j % 10
        stack = list(streams(i))[n][0]
        for sym in range(2):
            r = REGIMES[(j + sym) % 3]
            arm = (j + sym) % 2
            c = (j % 9) * 18 + j
            rows = subset(stack, r, sym)
            if rows.shape[1] == 0:
                raise ValueError("empty pilot")
            expected = {k: raw[name(r, arm, sym, k)][c * 10 + n] for k in KEYS}
            expected["fx_net"] = expected["net"]
            old.check_path(rows, prior.params(i, c), bool(arm), expected, prefix=True)


def main():
    old.ensure_open(OUT)
    fp = registration()
    print("Registered", fp, flush=True)
    for stage, ids in (("pilot", grid.PILOT_IDS), ("sweep", range(len(grid.GRID)))):
        path = OUT / f"{stage}.json"
        if path.exists():
            if read(path)["fp"] != fp:
                raise ValueError("fingerprint drift")
            continue
        if (
            stage == "sweep"
            and shutil.disk_usage(OUT).free < read(OUT / "pilot.json")["bytes"] * 150 + 2**30
        ):
            raise ValueError("insufficient space")
        start = perf_counter()
        records = shards.sweep(OUT, fp, process, ids, 4, True, prior.initialize, (OUT,))
        if stage == "pilot":
            pilot_check(fp)
        paths = sum(x["rows"] for x in records) * 12
        proof = dict(
            fp=fp,
            paths=paths,
            digests=[x["digest"] for x in records],
            bytes=sum(x["bytes"] for x in records),
            seconds=perf_counter() - start,
            workers=4,
        )
        if paths != len(ids) * grid.FX_ROWS * 12 or len(set(proof["digests"])) != len(ids):
            raise ValueError("incomplete sweep")
        dump(path, proof)
        print(stage, paths, proof["seconds"], flush=True)


if __name__ == "__main__":
    main()
