"""Stream verified IS receipts into the registered R29 tables and reconcile all finalists."""

from pathlib import Path
import argparse
import hashlib

import numpy as np
import pandas as pd

from . import run_harvest_r29 as run, harvest_r29_report as report
from . import harvest_r29_replay as replay, harvest_r29_grid as grid
from .harvest_r21 import Trade, score
from .harvest_r24_weekly import weekly
from .harvest_r22 import make_tape, fill
from .weekly_challengers import split_bounds
from .harvest_r29_data import digest, load_window


def trades(rows, benchmark=False):
    return [
        Trade(
            int(r["t"]),
            int(r["ex"]),
            replay.SYMS[r["sym"]],
            int(r["side"]),
            float(r["net"]),
            float(r["swap"]),
            replay.WHY[r["why"]],
            0.0 if benchmark else float(r["risk"]),
            bool(r["late"]),
        )
        for r in rows
    ]


def describe(rows, split):
    lo, hi = split_bounds(split)
    path = trades(rows)
    m = score(path, lo, hi)
    counts, detail = weekly(path, lo, hi)
    return {**m, **counts}, detail


def labels(i, c):
    return {
        **grid.configs(int(i))[int(c)]._asdict(),
        **dict(zip(("tokyo", "london", "new_york", "profile", "pace"), grid.GRID[i], strict=True)),
    }


def check_sweep(proof):
    if (
        proof["paths"] != 9972720
        or len(proof["digests"]) != 2052
        or len(set(proof["digests"])) != 2052
    ):
        raise ValueError("incomplete or conflicting sweep")


def ranked(out):
    fp = digest(out / "registration.json")
    native = run.read(out / "preflight/controls.json")
    proof = run.read(out / "sweep.json")
    check_sweep(proof)
    jframes = []
    fframes = []
    for i, h in enumerate(proof["digests"]):
        raw = run.shards.read_shard(out, i, fp)
        if run.read(out / "shards" / f"{i:04}" / "complete.json")["digest"] != h:
            raise ValueError("changed shard")
        jframes.append(report.rank_part(i, raw, native))
        fframes.append(report.rank_part_fx(i, raw))
    path = out / "selection"
    path.mkdir(exist_ok=True)
    for name, frames in (("fx", fframes), ("joint", jframes)):
        df = report.rank(pd.concat(frames, ignore_index=True))
        if len(df) != (332424 if name == "fx" else 664848) or df.eligible.sum() != (
            314928 if name == "fx" else 629856
        ):
            raise ValueError("wrong coverage")
        df.to_parquet(path / f"{name}.parquet", index=False, compression="zstd")
        winners = report.leaders(df)
        for k in (
            "tokyo",
            "london",
            "new_york",
            "profile",
            "pace",
            "scorer",
            "filter",
            "weekly_policy",
        ):
            winners[k] = [labels(x.setting_id, x.config_id)[k] for x in winners.itertuples()]
        winners.to_csv(path / f"{name}_leaders.csv", index=False)
        print(name, len(df), df.eligible.sum(), df.pass_is.sum(), flush=True)
    return winners


def check_fills(rows, chosen, orders, tapes, costs, scenario):
    by_key = {(o.entry_ns, o.symbol): o for o in orders}
    cash = 400.0
    for i in chosen:
        r = rows[i]
        if r["sym"] != 2:
            o = by_key[int(r["t"]), replay.SYMS[r["sym"]]]
            t, s, d, sl, tp = o[:5]
            fresh = fill("A", t, d, sl, tp, tapes[s], costs[s], scenario, cash, r["risk"])
            if fresh != trades(rows[[i]])[0]:
                raise ValueError("uncached R22 execution differs")
        cash += r["net"]


def verify_finalists(out, kit):
    frames, costs, anchor, view = load_window(kit)
    if run.pins(kit, anchor, view) != run.read(out / "registration.json")["manifest"]:
        raise ValueError("changed sources")
    for k, h in run.read(out / "views.json").items():
        if digest(out / k) != h:
            raise ValueError("modified inputs")
    run.require_qualified(run.read(out / "preflight/native.json"))
    run.initialize(out)
    winners = ranked(out)
    path = out / "selection"
    fp = digest(out / "registration.json")
    lo, hi = split_bounds("is")
    tapes = {s: make_tape(frames[s], lo, hi) for s in run.data.FX}
    books = {s: run.signals.prepare(frames, lo, hi, s) for s in grid.SCALES}
    checks = []
    weekly_rows = []
    gold_controls = []
    for place, x in enumerate(winners.itertuples()):
        i = int(x.setting_id)
        c = int(x.config_id)
        raw = run.shards.read_shard(out, i, fp)
        fx_id = grid.cell_id(grid.standalone_key(tuple(grid.cells(i))[c * 10])) // 10
        for j, (fx, gold, base) in enumerate(run.batches(i)):
            scale, case = run.SLICES[j]
            orders = books[scale].orders(grid.GRID[i])
            fresh = replay.fx_events(orders, tapes, costs, run.SCENARIOS[case])
            if not np.array_equal(replay.merge(fresh), fx):
                raise ValueError("cached FX differs")
            for cfg, rows in ((fx_id, fx), (c, replay.merge(fx, gold))):
                p = run.params(i, cfg)
                expected = {k: v[cfg * 10 + j] for k, v in raw.items()}
                m, chosen, codes = run.verify_path(rows, base, p, expected, costs, case)
                check_fills(rows, chosen, orders, tapes, costs, run.SCENARIOS[case])
                source = "Joint" if cfg == c else "FX"
                info = dict(
                    place=place,
                    setting_id=i,
                    config_id=cfg,
                    book=source,
                    scale_key=scale,
                    case=case,
                )
                if scale == 100:
                    run.check_prefix(rows, p)
                    center, detail = describe(rows[chosen], "is")
                    if abs(center["net"] - m["net"]) > 1e-8 or center["wins"] != m["wins"]:
                        raise ValueError("R21 mismatch")
                    weekly_rows.extend({**info, **z} for z in detail)
                    if cfg == c:
                        ids, _ = replay.reference(gold, *p)
                        gold_controls.append(
                            {**info, **describe(gold[ids], "is")[0], "book": "gold_only"}
                        )
                np.savez_compressed(
                    path / f"trace_{place}_{source}_{scale}_{case}.npz",
                    chosen=np.array(chosen, dtype=np.int32),
                    reasons=codes,
                )
                checks.append(
                    {
                        **info,
                        **m,
                        "admissions": len(rows),
                        "digest": hashlib.sha256(codes.tobytes()).hexdigest(),
                    }
                )
    if len(checks) != 100:
        raise ValueError("missing reference check")
    pd.DataFrame(weekly_rows).to_csv(path / "weeks.csv", index=False)
    pd.DataFrame(gold_controls).to_csv(path / "gold_controls.csv", index=False)
    run.dump(path / "parity.json", checks)
    x = winners.iloc[0]
    run.dump(
        path / "is_verified.json",
        dict(
            verified=True,
            registration=fp,
            checks=len(checks),
            ranking=digest(path / "joint.parquet"),
            setting_id=int(x.setting_id),
            config_id=int(x.config_id),
            tier=int(x.tier),
            pass_is=bool(x.pass_is),
        ),
    )
    print(
        winners[
            [
                "group",
                "tier",
                "setting_id",
                "config_id",
                "base_net",
                "base_wins",
                "base_dd",
                "stress_net",
                "stress_wins",
                "stress_dd",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kit", type=Path, default=Path("../c22-weekly-loop-tune"))
    args = parser.parse_args()
    if (args.out / "lock.json").exists():
        raise ValueError("selection sealed")
    verify_finalists(args.out, args.kit)
