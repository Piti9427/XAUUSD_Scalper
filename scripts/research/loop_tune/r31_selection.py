"""R31 deterministic IS ranking and independent decisions on all group leaders."""

from pathlib import Path
import numpy as np
import pandas as pd

from . import r31_joint as joint, r31_account as scalar, r31_attribution as attrib
from . import r31_screen as sc, r29_evidence as ev, r30_selection as previous
from .r31_screen import OUT, ROOT, en, grid, prior, old, read, dump, digest
from .weekly_challengers import split_bounds

FOLDER = OUT / "selection"
SORT = [
    "can_select",
    "tier",
    "pair_ok",
    "centers_fx",
    "stable_fx",
    "safety",
    "actual",
    "native",
    "min_wins",
    "worst_dd",
    "max_losses",
    "dd_limit",
    "setting_id",
    "fx_id",
    "arm_id",
    "regime_id",
    "policy",
]
ASC = [
    False,
    True,
    False,
    False,
    False,
    False,
    False,
    False,
    False,
    True,
    True,
    True,
    True,
    True,
    True,
    True,
    True,
]


def describe(i, c, policy):
    return dict(ev.labels(int(i), int(c)), book="Joint", weekly_policy=joint.POLICIES[policy])


def classify(pair, common, j, base):
    if len(pair) != len(j) or not np.isfinite(j).all() or j.shape[1:] != (4, 10, joint.WIDTH):
        raise ValueError("missing joint records")
    frame = pair.loc[pair.index.repeat(4)].reset_index(drop=True)
    frame["joint_id"] = np.repeat(np.arange(len(pair)), 4)
    frame["policy"] = np.tile(np.arange(4), len(pair))
    f = common[frame.common_index.values]
    a = j.reshape(-1, 10, joint.WIDTH)
    if not joint.qualify(f).all() or not frame.centers.all():
        raise ValueError("premature integration")
    frame["can_select"] = frame.eligible & (frame.policy >= 2)
    frame["dd_limit"] = frame.fx_id % 18 + 5
    frame["group"] = ["%d-%d" % grid.dd_group(int(d)) for d in frame.dd_limit]
    for case, n in (("base", 4), ("stress", 5)):
        for k, col in (("net", 0), ("wins", 2), ("dd", 1), ("fx", 9), ("gold", 19)):
            frame[case + "_" + k] = a[:, n, col]
        frame["common_" + case] = f[:, n, 0]
    frame["min_wins"] = a[:, 4:6, 2].min(axis=1)
    frame["worst_dd"] = a[:, 4:6, 1].max(axis=1)
    frame["max_losses"] = a[:, 4:6, 3].max(axis=1)
    frame["blocks_fx"] = (f[:, 5, 7:9] > 0).all(axis=1)
    frame["centers_fx"] = (f[:, 4:6, 0] > 0).all(axis=1)
    frame["stable_fx"] = (f[:, ::2, 0] > 0).all(axis=1)
    frame["safety"] = (
        (f[:, 4:6, 5:7] == 0).all(axis=(1, 2))
        & (f[:, 4:6, 1] <= 15).all(axis=1)
        & (frame.worst_dd <= 15)
    )
    frame["actual"] = (
        (a[:, 4:6, 9] > 0).all(axis=1)
        & (a[:, ::2, 9] > 0).all(axis=1)
        & (a[:, 4:6, 10:12] == 0).all(axis=(1, 2))
    )
    frame["additive"] = (
        (a[:, 4, 12] > base["net"]) & (a[:, 4, 13] <= 22) & (a[:, 4, 14] > base["wins"])
    )
    frame["higher_net"] = frame.base_net > base["net"]
    frame["native"] = (
        frame.higher_net
        & (frame.base_wins > base["wins"])
        & (frame.base_dd < base["dd_pct"])
        & (frame.base_dd <= 22)
        & frame.additive
    )
    frame["weekly"] = (frame.min_wins == 314) & (f[:, 4:6, 2] == 314).all(axis=1)
    econ = frame[
        ["pair_ok", "blocks_fx", "centers_fx", "stable_fx", "safety", "actual", "native"]
    ].all(axis=1)
    frame["tier"] = np.select([econ & frame.weekly, econ, frame.blocks_fx], [0, 1, 2], default=3)
    frame["pass_is"] = frame.can_select & (frame.tier == 0)
    return frame.sort_values(SORT, ascending=ASC, ignore_index=True)


def read_paths():
    if joint.proof() != read(OUT / "joint_registration.json"):
        raise ValueError("IS joint code changed")
    receipt = read(FOLDER / "paths.json")
    if receipt["registration"] != digest(OUT / "joint_registration.json") or any(
        digest(FOLDER / p) != v for p, v in receipt["files"].items()
    ):
        raise ValueError("IS paths drift")
    common = pd.read_parquet(FOLDER / "common.parquet")
    pair = pd.read_parquet(FOLDER / "joined.parquet")
    f = np.load(FOLDER / "common.npy", allow_pickle=False, mmap_mode="r")
    j = np.load(FOLDER / "joint.npy", allow_pickle=False, mmap_mode="r")
    complete = pd.read_parquet(OUT / "pairs.parquet")
    pd.testing.assert_frame_equal(
        common.drop(columns="common_ok"), joint.allowed(complete[complete.centers])
    )
    pd.testing.assert_frame_equal(
        pair, common[joint.qualify(f)].reset_index().rename(columns={"index": "common_index"})
    )
    if len(f) * 10 != receipt["common"] or len(j) * 40 != receipt["joint"]:
        raise ValueError("unreconciled paths")
    return pair, f, j


def rank():
    pair, f, j = read_paths()
    frame = classify(pair, f, j, read(OUT / "preflight/controls.json")["base"])
    sel = frame.loc[frame.can_select]
    keys = [
        sel[k].to_numpy(dtype=float) * (1 if asc else -1) for k, asc in zip(SORT, ASC, strict=True)
    ]
    if not np.array_equal(np.lexsort(keys[::-1]), np.arange(len(sel))) or sel.empty:
        raise ValueError("no verified leadership")
    leaders = sel.drop_duplicates("group").reset_index(drop=True)
    return frame, leaders, f, j


def prefix(stack, p, adaptive, ids, codes, tiers):
    for cut in [*en.YEAR[2:6], *(x.value for x in prior.causal._CUTS)]:
        early = stack[0]["t"] < cut
        pre = stack[:, early].copy()
        pre["net"][pre["known"] >= cut] *= -2
        changed = stack.copy()
        changed["risk"][:, ~early] *= 100
        for shock in (pre, changed):
            positions, why, levels = joint.fast(shock, p, adaptive)
            length = int(early.sum())
            if not (
                np.array_equal(codes[early], why[:length])
                and np.array_equal(tiers[early], levels[:length])
                and np.array_equal(ids[ids < length], positions[positions < length])
            ):
                raise ValueError("future risk, existence or outcome changed earlier decisions")


def scalar_path(stack, p, adaptive, expected, base, want_prefix):
    ids, codes, tiers, snapshots, labels, reasons = scalar.account(stack, p, "is", adaptive)
    if not all(
        np.array_equal(a, b)
        for a, b in zip((ids, codes, tiers), joint.fast(stack, p, adaptive), strict=True)
    ):
        raise ValueError("scalar decision drift")
    rows = stack[tiers[ids], ids]
    if base is not None:
        previous.reconcile(rows, base, codes, expected)
    m = prior.replay.oracle_metrics(rows)
    fx = rows[rows["sym"] != 2]
    m.update(
        trades=len(rows),
        late=fx["late"].sum(),
        charged=(fx["swap"] != 0).sum(),
        swap=rows["swap"].sum(),
        early=fx["net"][fx["ex"] < en.YEAR[4]].sum(),
        recent=fx["net"][fx["ex"] >= en.YEAR[4]].sum(),
        downshift=(rows["risk"] < stack[0, ids]["risk"]).sum(),
        dry=ev.describe(rows, "is")[0]["dry"],
    )
    if any(not np.isclose(expected[k], v, atol=1e-8, rtol=0) for k, v in m.items()):
        raise ValueError("recomputed ledger mismatch")
    if want_prefix:
        prefix(stack, p, adaptive, ids, codes, tiers)
    return ids, codes, tiers, snapshots, labels, reasons, m


def verify():
    old.ensure_open(OUT)
    paths = [
        Path(__file__),
        Path(attrib.__file__),
        ROOT / "tests/test_r31_selection.py",
        ROOT / "tests/test_r31_attribution.py",
    ]
    dump(OUT / "selection_registration.json", {p.name: digest(p) for p in paths})
    frame, leaders, f, j = rank()
    frame.to_parquet(FOLDER / "ranking.parquet", index=False, compression="zstd")
    leaders.to_csv(FOLDER / "leaders.csv", index=False)
    print(
        leaders[
            [
                "group",
                "setting_id",
                "fx_id",
                "arm_id",
                "regime_id",
                "policy",
                "base_net",
                "base_wins",
                "base_dd",
                "stress_net",
                "stress_wins",
                "stress_dd",
                "pair_ok",
                "blocks_fx",
                "tier",
            ]
        ].to_string(index=False),
        flush=True,
    )
    frames, costs, _, _ = old.inputs(previous.KIT)
    lo, hi = split_bounds("is")
    tapes = {s: prior.make_tape(frames[s], lo, hi) for s in sc.PAIRS}
    books = {s: prior.signals.prepare(frames, lo, hi, s) for s in grid.SCALES}
    history, checks = {}, []
    outputs = {
        k: [] for k in ("gold_summary", "gold_cost", "gold_entries", "gold_transition", "gold_only")
    }
    for place, x in enumerate(leaders.itertuples()):
        i, c, arm, r = x.setting_id, x.fx_id, x.arm_id, sc.REGIMES[x.regime_id]
        raw = prior.shards.read_shard(OUT, i, read(OUT / "sweep.json")["fp"], fx_only=True)
        isolated = joint.gates.raw_data(raw, arm, r)
        for n, (source, gold, anchor) in enumerate(sc.streams(i)):
            scale, case = prior.SLICES[n]
            orders = [books[scale].orders(grid.GRID[k]) for k in en.ladder_ids(i)]
            for k, group in enumerate(orders):
                fresh = prior.replay.fx_events(group, tapes, costs, prior.SCENARIOS[case])
                if not np.array_equal(prior.replay.merge(fresh), prior.replay.merge(source[k])):
                    raise ValueError("profile changed")
            common = sc.subset(source, r)
            combined = joint.with_gold(common, gold)
            specs = [
                (
                    s,
                    2,
                    sc.subset(common, "all", k),
                    {key: isolated[key][k, c, n] for key in sc.KEYS},
                )
                for k, s in enumerate(sc.PAIRS)
            ]
            specs.append(("FX", 2, common, dict(zip(en.FIELDS, f[x.common_index, n], strict=True))))
            specs.extend(
                (
                    "Joint",
                    policy,
                    combined,
                    dict(zip(en.FIELDS, j[x.joint_id, policy, n], strict=True)),
                )
                for policy in range(4)
            )
            effects = {}
            for book, policy, stack, expected in specs:
                p = joint.common_params(i, c, policy)
                ids, codes, tiers, snaps, labels, reasons, m = scalar_path(
                    stack,
                    p,
                    bool(arm),
                    expected,
                    None if book in sc.PAIRS else anchor,
                    scale == 100,
                )
                previous.check_selected(
                    stack[tiers[ids], ids], tiers[ids], orders, tapes, costs, case
                )
                info = dict(
                    split="is",
                    place=place,
                    group=x.group,
                    book=book,
                    policy=policy,
                    scale=scale / 100,
                    case=case,
                )
                checks.append(dict(**info, **m))
                if place == 0 and (book != "Joint" or policy == x.policy):
                    history[f"{book}/{n}"] = dict(labels=labels, snapshots=snaps)
                    np.savez_compressed(
                        FOLDER / f"{book}_{n}.npz",
                        ids=ids,
                        codes=codes,
                        tiers=tiers,
                        reasons=reasons,
                    )
                if scale == 100 and book == "Joint":
                    results = attrib.attribute(anchor, stack, ids, codes, tiers, reasons)
                    effects[policy] = results
                    for name, rows in zip(
                        ("gold_summary", "gold_cost", "gold_entries"),
                        ([results[0]], *results[1:]),
                        strict=True,
                    ):
                        outputs[name].extend(dict(**info, **row) for row in rows)
                    gold_ids = scalar.account(en.align(gold, gold, gold), p, "is", bool(arm))[0]
                    outputs["gold_only"].append(
                        dict(**info, **ev.describe(gold[gold_ids], "is")[0])
                    )
            if scale == 100:
                for policy in (2, 3):
                    for row in attrib.matched(effects[policy - 2], effects[policy]):
                        outputs["gold_transition"].append(
                            dict(place=place, case=case, policy=policy, **row)
                        )
        print("Rechecked", place, x.group, flush=True)
    for k, v in outputs.items():
        pd.DataFrame(v).to_csv(FOLDER / f"{k}.csv", index=False)
    if len(checks) != 70 * len(leaders) or len(history) != 40:
        raise ValueError("missing finalist cells")
    dump(FOLDER / "parity.json", checks)
    dump(FOLDER / "history.json", history)
    dump(
        FOLDER / "is_verified.json",
        dict(
            leader=leaders.iloc[0].to_dict(),
            groups=len(leaders),
            cells=len(checks),
            ranking=digest(FOLDER / "ranking.parquet"),
            verified=True,
        ),
    )
    print("Verified", len(checks), "IS cells", flush=True)


if __name__ == "__main__":
    verify()
