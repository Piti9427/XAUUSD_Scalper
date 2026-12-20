"""R31 single-use historical audit with mandatory isolated pair and FX gates."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from . import r31_account, r31_selection as sel, r31_native as native, r31_joint as joint
from . import r30_audit as prev, r29_audit as old, r29_evidence as ev
from .r31_screen import OUT, ROOT, prior, read, dump, digest, old as r30, subset, en, REGIMES
from .harvest_r29_data import FX, SIGNAL_ONLY, load_h1, load_extra
from .harvest_r21 import week, anchor_trades
from .harvest_r21_data import load_anchor
from .verify_harvest_r29 import _claim
from .weekly_challengers import split_bounds

KIT = prev.KIT
SPLITS = prev.SPLITS
permitted = prev.permitted


def claim(sha):
    global_dir = OUT.parent / "weekly-harvest-r31-control"
    path = OUT / "lock.json"
    if (
        OUT.resolve() != OUT
        or global_dir.is_symlink()
        or path.is_symlink()
        or digest(path) != sha
        or (OUT / "audit").exists()
    ):
        raise ValueError("unverified audit path")
    lock = read(path)
    if lock.get("policy") not in (2, 3) or not all(
        lock.get(k) is True for k in ("is_verified", "full_coverage", "native_parity")
    ):
        raise ValueError("unverified R31 choice")
    payload = json.dumps(
        dict(lock_sha256=sha, representative=lock["representative"]), sort_keys=True
    ).encode()
    global_dir.mkdir(exist_ok=True)
    _claim(global_dir / "audit_started.json", payload)
    _claim(OUT / "audit_started.json", payload)


def configuration():
    proof = read(sel.FOLDER / "is_verified.json")
    if (
        proof["verified"] is not True
        or proof["ranking"] != digest(sel.FOLDER / "ranking.parquet")
        or proof["cells"] != 70 * proof["groups"]
        or len(read(sel.FOLDER / "history.json")) != 40
    ):
        raise ValueError("finalist reconciliation incomplete")
    rank, leaders, _, _ = sel.rank()
    pd.testing.assert_frame_equal(
        rank, pd.read_parquet(sel.FOLDER / "ranking.parquet"), check_exact=True
    )
    x = leaders.iloc[0].to_dict()
    if x != proof["leader"] or len(leaders) != proof["groups"]:
        raise ValueError("leader drift")
    expected = {
        (place, b, p, s / 100, c)
        for place in range(len(leaders))
        for s, c in prior.SLICES
        for b in (*FX, "FX", "Joint")
        for p in (range(4) if b == "Joint" else (2,))
    }
    rows = read(sel.FOLDER / "parity.json")
    if (
        len(rows) != len(expected)
        or {(v["place"], v["book"], v["policy"], v["scale"], v["case"]) for v in rows} != expected
    ):
        raise ValueError("cell coverage changed")
    i, c, p = int(x["setting_id"]), int(x["fx_id"]), int(x["policy"])
    choice = sel.describe(i, c, p)
    return dict(
        is_verified=True,
        native_parity=True,
        full_coverage=True,
        is_pass=bool(x["pass_is"]),
        tier=int(x["tier"]),
        setting_id=i,
        fx_id=c,
        policy=p,
        choice=choice,
        arm=en.ARMS[x["arm_id"]],
        regime=REGIMES[x["regime_id"]],
        representative=int(x["joint_id"]) * 4 + p,
        live_promotion="BLOCKED",
    )


def pins():
    d = Path(__file__).resolve().parent
    modules = ("screen", "gates", "joint", "account", "selection", "attribution", "native", "audit")
    code = [d / f"r31_{name}.py" for name in modules] + [
        ROOT / "tests" / f"test_r31_{name}.py" for name in modules
    ]
    code.extend(
        d / name
        for name in (
            "r30_audit.py",
            "r30_reference.py",
            "r30_engine.py",
            "r30_gold.py",
            "run_harvest_r30.py",
            "r30_selection.py",
            "r29_evidence.py",
            "r29_audit.py",
            "harvest_r22_minutes.py",
        )
    )
    existing = read(OUT / "selection_registration.json")
    if any(existing[p.name] != digest(p) for p in code if p.name in existing):
        raise ValueError("selection source drift")
    receipts = [
        *sel.FOLDER.iterdir(),
        *(
            OUT / (name + ".json")
            for name in (
                "registration",
                "views",
                "pilot",
                "sweep",
                "shard_protocol",
                "shard_schema",
                "gates_registration",
                "pairs_verified",
                "joint_registration",
                "selection_registration",
            )
        ),
        OUT / "pairs.parquet",
        OUT / "pairs.csv",
    ]
    if any(p.is_symlink() for p in receipts + code):
        raise ValueError("aliased receipt")
    return dict(
        audit_code={str(p.relative_to(ROOT)): digest(p) for p in code},
        evidence={str(p.relative_to(OUT)): digest(p) for p in receipts},
    )


def simulate(book, folder, split, frames, costs, batches, lock, history, training, context=None):
    terms, minutes = context if context else ((), None)
    adaptive = lock["arm"] == "reserve"
    policy = lock["policy"] if book == "Joint" else 2
    p = joint.common_params(lock["setting_id"], lock["fx_id"], policy)
    records = []
    for n, group in enumerate(batches):
        scale, case = prior.SLICES[n]
        scenario = prior.SCENARIOS[case]
        fx = subset(
            en.align(*(g[0] for g in group)), lock["regime"], FX.index(book) if book in FX else None
        )
        stack = fx
        if book == "Joint":
            metal = prior.replay.gold_events(terms, frames["XAUUSD"], scenario)
            if scale == 100:
                np.save(folder / f"{split}_gold_{case}.npy", metal, allow_pickle=False)
            stack = joint.with_gold(fx, metal)
        key = f"{book}/{n}"
        past = history[key]["labels"] if split == "oos" else None
        ids, codes, tiers, trace, labels, reasons = r31_account.account(
            stack, p, split, adaptive, past
        )
        if split == "is":
            with np.load(sel.FOLDER / f"{book}_{n}.npz", allow_pickle=False) as check:
                if any(
                    not np.array_equal(check[k], v)
                    for k, v in (
                        ("ids", ids),
                        ("codes", codes),
                        ("tiers", tiers),
                        ("reasons", reasons),
                    )
                ):
                    raise ValueError("IS accounting drift")
            fitted = json.loads(
                json.dumps(dict(labels=labels, snapshots=trace), default=prior.encode)
            )
            if fitted != history[key]:
                raise ValueError("IS history drift")
        training[key] = trace
        rows = stack[tiers, np.arange(len(codes))]
        selected = rows[ids]
        sel.previous.check_selected(
            selected, tiers[ids], [g[1] for g in group], group[0][2], costs, case
        )
        state = prev.capacity(rows, codes, p[3], adaptive)
        stats = dict(
            split=split,
            book=book,
            case=case,
            scale=scale / 100,
            **ev.describe(selected, split)[0],
            opportunities=len(codes),
            skips=dict(Counter(prior.replay.SKIPS[k] for k in codes)),
            detailed=dict(Counter(r31_account.REASONS[k] for k in reasons)),
            affordable_reject_weeks=len({week(int(t)) for t in rows["t"][codes == 5]}),
            downshift=int((selected["risk"] < stack[0, ids]["risk"]).sum()),
            stale_time_marks=int(
                (
                    (selected["sym"] == 2)
                    & (selected["known"] - selected["ex"] > prior.native.MINUTE)
                ).sum()
            ),
        )
        if scale == 100:
            stats.update(old.marked(selected, frames, costs, scenario, terms, minutes))
            stem = folder / f"{split}_{book}_{case}"
            np.save(str(stem) + "_reasons.npy", codes, allow_pickle=False)
            np.save(str(stem) + "_detail.npy", reasons, allow_pickle=False)
            np.savez_compressed(
                str(stem) + "_decisions.npz",
                t=rows["t"],
                sym=rows["sym"],
                side=rows["side"],
                tier=tiers,
                risk=rows["risk"],
                original=stack[0]["risk"],
                invalid=rows["invalid"],
                original_invalid=stack[0]["invalid"],
                **state,
            )
        old.checked_file_ledger(folder, split, book, case, scale, selected)
        records.append(stats)
    return records


def standalone(*args):
    rows = [r for s in FX for r in simulate(s, *args)]
    centers = {(r["book"], r["case"]): r["net"] for r in rows if r["scale"] == 1}
    if centers.keys() != {(s, c) for s in FX for c in prior.SCENARIOS}:
        raise ValueError("missing independent centers")
    if all(np.isfinite(net) and net > 0 for net in centers.values()):
        rows.extend(simulate("FX", *args))
    return rows


def replay(folder, split, frames, costs, batches, lock, history, context=None):
    training = {}
    params = folder, split, frames, costs, batches, lock, history, training
    if context is None:
        name = "fx"
        rows = standalone(*params)
    else:
        name = "joint"
        rows = simulate("Joint", *params, context)
    dump(folder / f"{split}_{name}.json", dict(records=rows, training=training))
    print(
        split,
        [(r["book"], r["case"], round(r["net"], 3)) for r in rows if r["scale"] == 1],
        flush=True,
    )
    return rows


def is_context(costs):
    frame = prior.native._minutes()
    return old.gold_for_joint("is", frame, costs), frame


def prepare(freeze):
    r30.ensure_open(OUT)
    lock = configuration()
    frames, costs, _, _ = r30.inputs(KIT)
    batches = prev.prepare(frames, "is", lock, costs)
    history = read(sel.FOLDER / "history.json")
    with TemporaryDirectory(dir=OUT) as folder:
        args = Path(folder), "is", frames, costs, batches, lock, history
        rows = replay(*args)
        if len(rows) != 30 or not all(x["net"] > 0 for x in rows if x["scale"] == 1):
            raise ValueError("failed IS gate")
        replay(*args, is_context(costs))
    if freeze:
        lock.update(pins())
        _claim(
            OUT / "lock.json", json.dumps(lock, sort_keys=True, indent=2, allow_nan=False).encode()
        )
        print("Locked", digest(OUT / "lock.json"), lock["choice"], lock["is_pass"])


def audit():
    path = OUT / "lock.json"
    sha = digest(path)
    lock = read(path)
    if {**configuration(), **pins()} != lock:
        raise ValueError("selection or source drift")
    _, costs, _, _ = r30.inputs(KIT)
    history = read(sel.FOLDER / "history.json")
    claim(sha)
    folder = OUT / "audit"
    folder.mkdir()
    dump(folder / "mixed_pins.json", old.check_originals(KIT))
    dump(
        folder / "swap_rates.json",
        {
            case: {
                s: {str(d): scenario.swap(costs[s].swap_per_night(d)) for d in (-1, 1)} for s in FX
            }
            for case, scenario in prior.SCENARIOS.items()
        },
    )
    markets, anchors, batches = {}, {}, {}
    centers, windows = [], []
    for split in SPLITS:
        lo, hi = split_bounds(split)
        start = split_bounds("is")[0] if split == "oos" else lo
        raw = load_anchor(KIT, lo, hi)
        if len(raw) != {"is": 128, "oos": 185, "holdout": 89}[split]:
            raise ValueError("control size")
        anchors[split] = raw
        for case, scenario in prior.SCENARIOS.items():
            dump(
                folder / f"{split}_5751_{case}.json",
                [asdict(t) for t in anchor_trades(raw, scenario)],
            )
        frames = {s: load_h1(KIT, s, start, hi) for s in (*FX, "XAUUSD")}
        frames.update({s: load_extra(KIT, s, start, hi) for s in SIGNAL_ONLY})
        markets[split] = frames
        batches[split] = prev.prepare(frames, split, lock, costs)
        results = replay(folder, split, frames, costs, batches[split], lock, history)
        fx = [r["net"] for r in results if r["book"] == "FX" and r["scale"] == 1]
        if fx:
            windows.append(split)
            centers.extend(fx)
    (block,) = [
        r
        for r in read(sel.FOLDER / "parity.json")
        if r["place"] == 0 and r["book"] == "FX" and r["case"] == "stress" and r["scale"] == 1
    ]
    allowed = permitted(centers, block["early"], block["recent"])
    dump(
        folder / "integration.json",
        dict(
            centers=centers,
            positive_centers=sum(x > 0 for x in centers),
            early=block["early"],
            recent=block["recent"],
            economic_permission=bool(allowed),
        ),
    )
    shock = {s: pd.concat([markets["holdout"][s], markets["oos"][s]]) for s in prior.signals.PAIRS}
    dump(folder / "full_prefix.json", prior.causal.check_prefixes(shock, prior.causal._CUTS))
    dump(folder / "is_native.json", read(OUT / "preflight/native.json"))
    minutes = {}
    native_ok = True
    for split in SPLITS[1:]:
        proof, minutes[split] = native.control(
            split, markets[split]["XAUUSD"], costs, anchors[split], folder
        )
        native_ok &= bool(proof["matched"])
        print("Native", split, proof["matched"], proof.get("reason", ""), flush=True)
    context = {"is": is_context(costs)}
    integrated = bool(allowed and native_ok)
    if integrated:
        for split in SPLITS[1:]:
            try:
                context[split] = native.strict_terms(split, minutes[split], costs), minutes[split]
            except ValueError as exc:
                integrated = False
                dump(folder / f"{split}_joint_blocked.json", dict(reason=str(exc)))
                break
    for split in SPLITS if integrated else ("is",):
        replay(folder, split, markets[split], costs, batches[split], lock, history, context[split])
    files = {p.name: digest(p) for p in folder.iterdir()}
    dump(
        OUT / "audit_complete.json",
        dict(
            files=files,
            integrated=integrated,
            native_parity=native_ok,
            common_windows=windows,
            research_pass_possible=bool(integrated and lock["is_pass"]),
            live_promotion="BLOCKED",
        ),
    )
    print("Sealed", len(files), "files. Integrated", integrated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("rehearse", "lock", "audit"))
    phase = parser.parse_args().phase
    if phase == "audit":
        audit()
    else:
        prepare(phase == "lock")
