"""Verify both R30 IS sweeps and reconcile every cell of the five paired finalists."""

from pathlib import Path

import numpy as np
import pandas as pd

from . import harvest_r29_report as report, r29_evidence as ev
from . import r30_reference as scalar
from .run_harvest_r30 import (
    DEFAULT,
    ROOT,
    check_path,
    digest,
    dump,
    en,
    ensure_open,
    fingerprint,
    grid,
    inputs,
    prior,
    read,
    shards,
    verify_views,
)
from .weekly_challengers import split_bounds

KIT = Path("../c22-weekly-loop-tune")
ARM_ID = {a: j for j, a in enumerate(en.ARMS)}
EXPECTED = {"fx": (664848, 629856), "joint": (1329696, 1259712)}


def check_order(table):
    """Check original IDs and the final arm tie independently via lexsort."""
    high = ["eligible", "gate_fx_centers", "gate_fx_stability", "gate_safety"]
    if table.book.iloc[0] == "Joint":
        high.extend(["gate_actual_fx", "gate_native"])
    high.append("min_wins")
    keys = [
        "eligible",
        "tier",
        *high[1:],
        "max_dd",
        "max_losses",
        "dd_pct",
        "setting_id",
        "config_id",
    ]
    values = [table[k].to_numpy(dtype=float) * (-1 if k in high else 1) for k in keys]
    order = np.lexsort([table.arm.map(ARM_ID).to_numpy(), *values[::-1]])
    if not np.array_equal(order, np.arange(len(table))):
        raise ValueError("independent rank mismatch")


def ordered(frame):
    if not frame.arm.isin(ARM_ID).all():
        raise ValueError("unknown arm")
    code = frame.config_id.astype(int) * len(en.ARMS) + frame.arm.map(ARM_ID)
    table = report.rank(frame.assign(config_id=code))
    table["config_id"] //= len(en.ARMS)
    check_order(table)
    return table


def pair(i, c):
    return grid.cell_id(grid.standalone_key(tuple(grid.cells(i))[c * 10])) // 10


def checked_inputs(out, kit):
    frames, costs, _, pins = inputs(kit)
    registered = read(out / "registration.json")
    if (
        any(registered[k] != pins[k] for k in ("source", "views", "paths"))
        or list(en.ARMS) != registered["arms"]
    ):
        raise ValueError("IS registration drift")
    if read(out / "engine.json") != dict(
        reference=digest(Path(scalar.__file__)),
        tests=digest(ROOT / "tests/test_r30_reference.py"),
        prepared=digest(out / "views.json"),
    ):
        raise ValueError("scalar drift")
    verify_views(out)
    return frames, costs


def manifests(out, arm):
    directory = out / arm
    fp = fingerprint(out, arm)
    pilot = read(directory / "pilot.json")
    proof = read(directory / "sweep.json")
    ev.check_sweep(proof)
    if (
        fp != proof["fingerprint"]
        or fp != pilot["fingerprint"]
        or pilot["parity"] != 36
        or pilot["paths"] != 87480
        or pilot["digests"] != [proof["digests"][i] for i in grid.PILOT_IDS]
    ):
        raise ValueError("invalid pilot or sweep")
    return fp, proof["digests"]


def rank_sweeps(out):
    table_dir = out / "selection"
    table_dir.mkdir(exist_ok=True)
    native = read(out / "preflight/controls.json")
    frames = {"fx": [], "joint": []}
    for arm in en.ARMS:
        fp, hashes = manifests(out, arm)
        for i, h in enumerate(hashes):
            raw = shards.read_shard(out / arm, i, fp)
            if read(out / arm / "shards" / f"{i:04}" / "complete.json")["digest"] != h:
                raise ValueError("changed shard")
            frames["fx"].append(report.rank_part_fx(i, raw).assign(arm=arm))
            frames["joint"].append(report.rank_part(i, raw, native).assign(arm=arm))
        print("Reconciled", arm, len(hashes), flush=True)
    for key in EXPECTED:
        df = ordered(pd.concat(frames.pop(key), ignore_index=True))
        if (len(df), df.eligible.sum()) != EXPECTED[key]:
            raise ValueError("incomplete R30 coverage")
        df.to_parquet(table_dir / (key + ".parquet"), index=False, compression="zstd")
        winners = df.loc[df.eligible].drop_duplicates("group").reset_index(drop=True)
        if len(winners) != len(grid.GROUPS):
            raise ValueError("missing R30 risk band")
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
            winners[k] = [ev.labels(x.setting_id, x.config_id)[k] for x in winners.itertuples()]
        winners.to_csv(table_dir / (key + "_leaders.csv"), index=False)
        print(key, len(df), df.eligible.sum(), df.pass_is.sum(), flush=True)
        del df
    return winners


def check_selected(rows, levels, orders, tapes, costs, case):
    maps = [{(o.entry_ns, o.symbol, o.side): o for o in group} for group in orders]
    chosen = [
        maps[int(tier)][int(r["t"]), prior.replay.SYMS[r["sym"]], int(r["side"])]
        for tier, r in zip(levels, rows, strict=True)
        if r["sym"] != 2
    ]
    ev.check_fills(rows, range(len(rows)), chosen, tapes, costs, prior.SCENARIOS[case])


def reconcile(rows, base, codes, expected):
    fx = rows[rows["sym"] != 2]
    add = prior.replay.oracle_metrics(np.concatenate([base, fx]))
    metrics = prior.replay.oracle_metrics(rows)
    metrics.update(
        early=fx["net"][fx["ex"] < en.YEAR[4]].sum(),
        recent=fx["net"][fx["ex"] >= en.YEAR[4]].sum(),
        late=int(fx["late"].sum()),
        charged=int((fx["swap"] != 0).sum()),
        fx_net=fx["net"].sum(),
        gold_selected=len(rows) - len(fx),
        trades=len(rows),
        add_net=add["net"],
        add_dd=add["dd_pct"],
        add_wins=add["wins"],
        swap=rows["swap"].sum(),
    )
    metrics.update(
        {"skip_" + key: int((codes == i).sum()) for i, key in enumerate(prior.replay.SKIPS) if i}
    )
    if any(not np.isclose(v, expected[k], atol=1e-8, rtol=0) for k, v in metrics.items()):
        raise ValueError("independent economic check failed")
    return metrics


def verify(out=DEFAULT, kit=KIT):
    ensure_open(out)
    frames, costs = checked_inputs(out, kit)
    winners = rank_sweeps(out)
    path = out / "selection"
    lo, hi = split_bounds("is")
    tapes = {s: prior.make_tape(frames[s], lo, hi) for s in prior.data.FX}
    books = {s: prior.signals.prepare(frames, lo, hi, s) for s in grid.SCALES}
    checks, controls, history = [], [], {}
    for place, x in enumerate(winners.itertuples()):
        i, c, arm = int(x.setting_id), int(x.config_id), x.arm
        adaptive = arm == "reserve"
        raw = shards.read_shard(out / arm, i, fingerprint(out, arm))
        f = pair(i, c)
        for n, (fx, joint, base) in enumerate(en.batches(i)):
            scale, case = prior.SLICES[n]
            orders = [books[scale].orders(grid.GRID[k]) for k in en.ladder_ids(i)]
            for level, batch in enumerate(orders):
                fresh = prior.replay.fx_events(batch, tapes, costs, prior.SCENARIOS[case])
                merged = prior.replay.merge(fresh)
                if not np.array_equal(merged, prior.replay.merge(fx[level])):
                    raise ValueError("stale cached FX profile")
            for cfg, stack, book in ((f, fx, "FX"), (c, joint, "Joint")):
                p = prior.params(i, cfg)
                expected = {k: v[cfg * 10 + n] for k, v in raw.items()}
                ids, codes, tiers, trace, labels = check_path(
                    stack, p, adaptive, expected, prefix=scale == 100
                )
                rows = stack[tiers[ids], ids]
                check_selected(rows, tiers[ids], orders, tapes, costs, case)
                metrics = reconcile(rows, base, codes, expected)
                info = dict(
                    place=place,
                    arm=arm,
                    setting_id=i,
                    config_id=cfg,
                    book=book,
                    scale_key=scale,
                    case=case,
                )
                checks.append({**info, **metrics, "opportunities": len(codes)})
                np.savez_compressed(
                    path / f"trace_{place}_{book}_{scale}_{case}.npz",
                    chosen=ids,
                    reasons=codes,
                    tiers=tiers,
                )
                if place == 0:
                    history[f"{book}/{n}"] = dict(
                        labels=labels,
                        snapshots=trace,
                        cut_2021=[scalar.training(b, hi.value) for b in labels],
                    )
                if book == "Joint" and scale == 100:
                    gold = prior.get(case + "/gold")
                    chosen, *_ = scalar.account(en.align(gold, gold, gold), p, "is", adaptive)
                    controls.append(
                        {**info, **ev.describe(gold[chosen], "is")[0], "book": "gold_only"}
                    )
        print("Verified", x.group, arm, i, c, x.base_net, x.stress_net, flush=True)
    if len(checks) != 100 or len(history) != 20:
        raise ValueError("incomplete verification")
    pd.DataFrame(controls).to_csv(path / "gold_controls.csv", index=False)
    dump(path / "parity.json", checks)
    dump(path / "history.json", history)
    x = winners.iloc[0]
    dump(
        path / "is_verified.json",
        dict(
            verified=True,
            checks=len(checks),
            registration=digest(out / "registration.json"),
            rankings={k: digest(path / f"{k}.parquet") for k in EXPECTED},
            arm=x.arm,
            setting_id=int(x.setting_id),
            config_id=int(x.config_id),
            tier=int(x.tier),
            pass_is=bool(x.pass_is),
        ),
    )


if __name__ == "__main__":
    verify()
