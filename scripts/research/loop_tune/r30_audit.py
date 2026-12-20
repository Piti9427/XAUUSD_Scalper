"""R30 one-shot historical audit. Only the coordinator may claim the sealed run."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from . import r29_audit as old, r29_evidence as ev, r30_gold as gold
from . import r30_selection as selection, r30_reference as reference
from .harvest_r21 import week, anchor_trades
from .harvest_r21_data import load_anchor
from .harvest_r29_data import ROOT, digest, FX, SIGNAL_ONLY, load_h1, load_extra
from .run_harvest_r30 import DEFAULT, prior, dump, read, en, grid, ensure_open
from .verify_harvest_r29 import _claim
from .weekly_challengers import split_bounds

SPLITS = ("is", "oos", "holdout")
KIT = selection.KIT


def claim(out, expected):
    shared = out.parent / "weekly-harvest-r30-control"
    path = out / "lock.json"
    if (
        out != DEFAULT
        or out.resolve() != out
        or shared.is_symlink()
        or path.is_symlink()
        or digest(path) != expected
        or (out / "audit").exists()
    ):
        raise ValueError("unverified audit path or digest")
    lock = read(path)
    if (
        not all(lock.get(k) is True for k in ("is_verified", "full_coverage", "native_parity"))
        or lock["arm"] not in en.ARMS
        or type(lock["representative"]) is not int
    ):
        raise ValueError("audit prerequisites absent")
    payload = json.dumps(
        dict(lock_sha256=expected, representative=lock["representative"], arm=lock["arm"]),
        sort_keys=True,
    ).encode()
    shared.mkdir(exist_ok=True)
    _claim(shared / "audit_started.json", payload)
    _claim(out / "audit_started.json", payload)


def permitted(centers, early, recent):
    return len(centers) == 6 and all(np.isfinite(v) and v > 0 for v in [*centers, early, recent])


def capacity(rows, why, limit, adaptive):
    """Replay the room visible at each decision. The exit at the same instant stays pending."""
    cash = peak = fx = high = 400.0
    pending = None
    fields = {k: np.empty(len(rows)) for k in ("cash", "peak", "fx", "high", "room")}
    for i, r in enumerate(rows):
        if pending is not None and pending["known"] < r["t"]:
            cash += pending["net"]
            peak = max(peak, cash)
            if pending["sym"] != 2:
                fx += pending["net"]
                high = max(high, fx)
            pending = None
        metal = r["sym"] == 2
        budget = en.room(
            cash,
            peak,
            cash if metal else fx,
            peak if metal else high,
            limit,
            adaptive and not metal,
        )
        for field, value in zip(fields, (cash, peak, fx, high, budget), strict=True):
            fields[field][i] = value
        if why[i] == 0:
            if pending is not None or r["invalid"] or not 0 < r["risk"] <= min(budget, 0.1 * cash):
                raise ValueError("overlap or unaffordable entry")
            pending = r
    return fields


def configuration(out):
    path = out / "selection"
    verified = read(path / "is_verified.json")
    checks = read(path / "parity.json")
    expected = set()
    for arm in en.ARMS:
        selection.manifests(out, arm)
    for key, (total, eligible) in selection.EXPECTED.items():
        if verified["rankings"][key] != digest(path / f"{key}.parquet"):
            raise ValueError("selection digest")
        df = pd.read_parquet(path / f"{key}.parquet")
        selection.check_order(df)
        if (
            len(df) != total
            or df.eligible.sum() != eligible
            or df.duplicated(["arm", "setting_id", "config_id"]).any()
        ):
            raise ValueError("selection coverage")
        if key == "joint":
            leaders = df.loc[df.eligible].drop_duplicates("group")
            first = leaders.iloc[0]
            for place, x in enumerate(leaders.itertuples()):
                for book, c in (
                    ("Joint", x.config_id),
                    ("FX", selection.pair(x.setting_id, x.config_id)),
                ):
                    expected.update(
                        (place, x.arm, x.setting_id, c, book, scale, case)
                        for scale, case in prior.SLICES
                    )
    keys = ("place", "arm", "setting_id", "config_id", "book", "scale_key", "case")
    if (
        len(checks) != 100
        or not verified["verified"]
        or verified["checks"] != 100
        or verified["registration"] != digest(out / "registration.json")
        or {tuple(x[k] for k in keys) for x in checks} != expected
        or any(
            first[k] != verified[k] for k in ("arm", "setting_id", "config_id", "tier", "pass_is")
        )
    ):
        raise ValueError("missing paired reference proof")
    i, c, arm = int(first.setting_id), int(first.config_id), first.arm
    # The scalar label helper caps observations at USD 40. Prove this cannot
    # truncate executed-only labels on any IS opportunity, including all tiers.
    max_risk = float(prior._CACHE["array"]["risk"].max())
    if not 0 < max_risk <= 40:
        raise ValueError("executed-only history outside reference bound")
    return dict(
        is_verified=True,
        full_coverage=True,
        native_parity=True,
        setting_id=i,
        config_id=c,
        fx_id=selection.pair(i, c),
        representative=(486 * i + c) * 2 + en.ARMS.index(arm),
        arm=arm,
        choice=ev.labels(i, c),
        is_pass=bool(first.pass_is),
        tier=int(first.tier),
        max_is_risk=max_risk,
        live_promotion="BLOCKED",
    )


def pins(out):
    src = Path(__file__).resolve().parent
    sources = [
        src / name
        for name in (
            "r30_audit.py",
            "r30_selection.py",
            "r30_gold.py",
            "r30_reference.py",
            "r30_engine.py",
            "run_harvest_r30.py",
            "r29_evidence.py",
            "r29_audit.py",
            "harvest_r22_minutes.py",
        )
    ]
    sources.extend(
        ROOT / "tests" / f"test_r30_{name}.py"
        for name in ("selection", "audit", "gold", "reference", "engine", "runner")
    )
    evidence = [
        *(out / "selection").iterdir(),
        out / "registration.json",
        out / "engine.json",
        out / "views.json",
        *(
            out / arm / name
            for arm in en.ARMS
            for name in ("pilot.json", "sweep.json", "shard_schema.json", "shard_protocol.json")
        ),
    ]
    if any(p.is_symlink() for p in sources + evidence):
        raise ValueError("aliased audit files")
    return dict(
        evidence={str(p.relative_to(out)): digest(p) for p in evidence},
        audit_code={str(p.relative_to(ROOT)): digest(p) for p in sources},
    )


def prepare(frames, split, lock, costs):
    cache = {}
    for k in en.ladder_ids(lock["setting_id"]):
        if k not in cache:
            cache[k] = old.build_batches(frames, split, grid.GRID[k], costs)
    return list(zip(*(cache[k] for k in en.ladder_ids(lock["setting_id"])), strict=True))


def simulate(out, folder, lock, history, split, frames, costs, batches, context=None):
    joint = context is not None
    terms, minutes = context if joint else ((), None)
    adaptive = lock["arm"] == "reserve"
    p = prior.params(lock["setting_id"], lock["config_id"] if joint else lock["fx_id"])
    records, training = [], {}
    for n, group in enumerate(batches):
        scale, case = prior.SLICES[n]
        scenario = prior.SCENARIOS[case]
        events = [x[0] for x in group]
        if joint:
            metal = prior.replay.gold_events(terms, frames["XAUUSD"], scenario)
            if scale == 100:
                np.save(folder / f"{split}_gold_{case}.npy", metal, allow_pickle=False)
            events = [prior.replay.merge(x, metal) for x in events]
        for book in ("Joint",) if joint else (("FX", *FX) if scale == 100 else ("FX",)):
            levels = events if book not in FX else [x[x["sym"] == FX.index(book)] for x in events]
            stack = en.align(*levels)
            key = f"{book}/{n}"
            past = history[key]["labels"] if split == "oos" else None
            ids, why, tiers, snapshots, labels = reference.account(stack, p, split, adaptive, past)
            rows = stack[tiers, np.arange(len(why))]
            selected = rows[ids]
            if p[0] == 2 and (selected["risk"] > 40).any():
                raise ValueError("executed-only sample above reference bound")
            if split == "is":
                if book in FX:
                    history[key] = dict(labels=labels)
                else:
                    trace = out / "selection" / f"trace_0_{book}_{scale}_{case}.npz"
                    with np.load(trace, allow_pickle=False) as proof:
                        if not all(
                            np.array_equal(proof[k], a)
                            for k, a in (("chosen", ids), ("reasons", why), ("tiers", tiers))
                        ):
                            raise ValueError("IS reference drift")
                    if json.loads(json.dumps(labels)) != history[key]["labels"]:
                        raise ValueError("IS training drift")
            selection.check_selected(
                selected, tiers[ids], [g[1] for g in group], group[0][2], costs, case
            )
            state = capacity(rows, why, p[3], adaptive)
            stats = dict(
                split=split,
                book=book,
                case=case,
                scale=scale / 100,
                **ev.describe(selected, split)[0],
                opportunities=len(why),
                skips=dict(Counter(prior.replay.SKIPS[k] for k in why)),
                affordable_reject_weeks=len({week(int(t)) for t in rows["t"][why == 5]}),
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
                np.save(str(stem) + "_reasons.npy", why, allow_pickle=False)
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
            training[key] = snapshots
            records.append(stats)
    name = "joint" if joint else "fx"
    dump(folder / f"{split}_{name}.json", dict(records=records, training=training))
    return records


def lock_or_rehearse(out, kit, freeze):
    ensure_open(out)
    frames, costs = selection.checked_inputs(out, kit)
    lock = configuration(out)
    history = read(out / "selection/history.json")
    batches = prepare(frames, "is", lock, costs)
    minutes = prior.native._minutes()
    terms = old.gold_for_joint("is", minutes, costs)
    with TemporaryDirectory(dir=out) as folder:
        for context in (None, (terms, minutes)):
            records = simulate(
                out, Path(folder), lock, history, "is", frames, costs, batches, context
            )
            print("IS replay", len(records), "cells", flush=True)
    if freeze:
        lock.update(pins(out))
        _claim(
            out / "lock.json", json.dumps(lock, sort_keys=True, indent=2, allow_nan=False).encode()
        )
        print("Locked", digest(out / "lock.json"))
    print(lock["choice"], lock["arm"], lock["is_pass"], "max planned IS risk", lock["max_is_risk"])


def gold_control(out, folder, split, frames, costs, anchor, enabled):
    if split == "is":
        minutes = prior.native._minutes()
        proof = read(out / "preflight/native.json")
    else:
        minutes, sources, raw = gold.minutes(split)
        dump(folder / f"{split}_sources.json", dict(sources=sources, raw=raw))
        if split == "oos":
            minutes, authentication = gold.authenticated_oos(minutes, frames["XAUUSD"])
            dump(folder / "oos_authentication.json", authentication)
        else:
            if raw["joint_blocked"]:
                raise ValueError("conflicting holdout quotes")
            lo, hi = split_bounds(split)
            gold.pinned._check_parity(
                minutes.loc[(minutes.index >= lo) & (minutes.index < hi)], frames["XAUUSD"]
            )
        proof = old.reconstruct(split, minutes, costs, anchor)
    dump(folder / f"{split}_native.json", proof)
    if not proof["matched"]:
        raise ValueError("native ledger mismatch")
    if split == "is" or enabled:
        terms = old.gold_for_joint(split, minutes, costs)
        return terms, minutes
    return None


def audit(out, kit):
    seal = digest(out / "lock.json")
    lock = read(out / "lock.json")
    _, costs = selection.checked_inputs(out, kit)
    if {**configuration(out), **pins(out)} != lock:
        raise ValueError("frozen evidence or audit implementation changed")
    history = read(out / "selection/history.json")
    claim(out, seal)
    folder = out / "audit"
    folder.mkdir()
    dump(folder / "mixed_pins.json", old.check_originals(kit))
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
    centers = []
    for split in SPLITS:
        lo, hi = split_bounds(split)
        start = split_bounds("is")[0] if split == "oos" else lo
        raw = load_anchor(kit, lo, hi)
        if len(raw) != {"is": 128, "oos": 185, "holdout": 89}[split]:
            raise ValueError("control size")
        anchors[split] = raw
        for case, scenario in prior.SCENARIOS.items():
            dump(
                folder / f"{split}_5751_{case}.json",
                [asdict(t) for t in anchor_trades(raw, scenario)],
            )
        frames = {s: load_h1(kit, s, start, hi) for s in (*FX, "XAUUSD")}
        frames.update({s: load_extra(kit, s, start, hi) for s in SIGNAL_ONLY})
        markets[split] = frames
        batches[split] = prepare(frames, split, lock, costs)
        results = simulate(out, folder, lock, history, split, frames, costs, batches[split])
        centers.extend(r["net"] for r in results if r["book"] == "FX" and r["scale"] == 1)
        print("Standalone", split, centers[-2:], flush=True)
    (block,) = [
        r
        for r in read(out / "selection/parity.json")
        if r["place"] == 0 and r["book"] == "FX" and r["case"] == "stress" and r["scale_key"] == 100
    ]
    allowed = permitted(centers, block["early"], block["recent"])
    dump(
        folder / "integration.json",
        dict(
            centers=centers,
            positive_centers=sum(x > 0 for x in centers),
            early=block["early"],
            recent=block["recent"],
            economic_permission=allowed,
        ),
    )
    shock = {s: pd.concat([markets["holdout"][s], markets["oos"][s]]) for s in prior.signals.PAIRS}
    dump(folder / "full_prefix.json", prior.causal.check_prefixes(shock, prior.causal._CUTS))
    context = {}
    native_ok = True
    for split in SPLITS:
        try:
            context[split] = gold_control(
                out, folder, split, markets[split], costs, anchors[split], allowed
            )
            print("Native reconciled", split, flush=True)
        except (ValueError, KeyError, OSError, IndexError, TypeError, ImportError) as exc:
            if split == "is":
                raise
            native_ok = False
            dump(folder / f"{split}_blocked.json", dict(error=type(exc).__name__, reason=str(exc)))
            print("Native blocked", split, str(exc), flush=True)
    integrated = bool(allowed and native_ok)
    for split in SPLITS if integrated else ("is",):
        simulate(
            out, folder, lock, history, split, markets[split], costs, batches[split], context[split]
        )
    files = {p.name: digest(p) for p in folder.iterdir()}
    dump(
        out / "audit_complete.json",
        dict(
            files=files,
            integrated=integrated,
            native_parity=native_ok,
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
        audit(DEFAULT, KIT)
    else:
        lock_or_rehearse(DEFAULT, KIT, phase == "lock")
