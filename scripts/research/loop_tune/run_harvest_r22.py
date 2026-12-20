"""Local R22 research only. Select on IS, then run the locked historical audit once."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import pandas as pd

from . import harvest_r22 as engine
from . import harvest_r22_minutes as minutes
from . import harvest_r22_signals as signals
from . import run_harvest_r21 as prior
from .harvest_r21 import anchor_trades, score
from .harvest_r21_data import SYMBOLS, load_anchor, load_costs
from .run_harvest_r21 import ROOT, digest, load_window, write
from .weekly_challengers import BASE, STRESS, split_bounds

PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r22/PREREGISTER.md"
COSTS = {"base": BASE, "stress": STRESS}
SPLIT_BLOCK = pd.Timestamp("2019-01-01", tz="UTC").value


def manifest(kit):
    sources = [Path(m.__file__) for m in (engine, minutes, signals, prior)]
    return dict(
        prior=prior.pins(kit),
        source={p.name: digest(p) for p in [*sources, Path(__file__), PLAN]},
        xau_is_m1=minutes.M1_SHA256,
        costs={s: asdict(c) for s, c in load_costs(kit).items()},
        live_promotion="BLOCKED",
    )


def gate(markets):
    result = []
    for sym in SYMBOLS:
        checks = signals.causality_gate(markets[sym])
        if len(checks) != 40 or any(r["diffs"] for r in checks):
            raise ValueError("incomplete R22 causality gate")
        for track, rules in signals.FILTERS.items():
            for rule in rules:
                if not all(r["counts"][rule] for r in checks if r["track"] == track):
                    raise ValueError(f"empty signal prefix {sym} {track} {rule}")
        result.extend(dict(symbol=sym, **r) for r in checks)
    return result


def rank(track, rule, policy, rows):
    """IS only. Select the registered center, never an individual scale."""
    if any(r["split"] != "is" for r in rows):
        raise ValueError("selection outside IS")
    solo = [r for r in rows if r["book"] == track]
    center = {r["case"]: r for r in solo if r["scale"] == 1}
    base, stress = center["base"], center["stress"]
    combo = [r for r in rows if r["book"] == "5751+" + track and r["scale"] == 1]
    cb = next(r for r in combo if r["case"] == "base")
    breadth = sum(r["net"] > 0 for r in solo if r["case"] == "base")
    positive = min(base["net"], stress["net"]) > 0
    passed = (
        positive
        and breadth == len(signals.SCALES)
        and all(not (r["late"] or r["charged"]) for r in center.values())
        and cb["dd_pct"] <= 22
        and cb["net"] > cb["anchor_net"]
        and cb["pos_pct"] > cb["anchor_pos"]
        and (track != "A" or (base["pf"] or 0) >= 1.25)
    )
    blocks = sum(r[k] > 0 for r in center.values() for k in ("early", "recent"))
    dd = max(r["dd_pct"] for r in combo)
    key = (
        -int(passed),
        -int(positive),
        -breadth,
        -blocks,
        dd,
        -min(base["net"], stress["net"]),
        -base["pos_pct"],
        rule,
        policy,
    )
    return dict(
        track=track,
        rule=rule,
        policy=policy,
        passed=passed,
        breadth=breadth,
        blocks=blocks,
        worst_combo_dd=dd,
        net=base["net"],
        pf=base["pf"],
        stress=stress["net"],
        key=key,
    )


def tables_for(frames, track, scale):
    return {sym: signals.features(h1, track, scale) for sym, h1 in frames.items()}


def candidates(split, track, rules, frames, tapes, costs, anchors):
    lo, hi = split_bounds(split)
    batches = {pair: dict(records=[], ledgers={}, skips={}) for pair in rules}
    refs = {case: score(trades, lo, hi) for case, trades in anchors.items()}
    for scale in signals.SCALES:
        tables = tables_for(frames, track, scale)
        pending = {rule: engine.orders(tables, rule, lo, hi) for rule, _ in rules}
        for (rule, policy), batch in batches.items():
            for case, scenario in COSTS.items():
                trades, rejected = engine.replay(
                    track, pending[rule], tapes, costs, scenario, policy
                )
                batch["skips"][f"{track}/{case}/{scale}"] = rejected
                if scale == 1:
                    batch["ledgers"][f"{track}/{case}"] = [asdict(t) for t in trades]
                for book, ledger in ((track, trades), ("5751+" + track, anchors[case] + trades)):
                    row = dict(
                        split=split,
                        book=book,
                        case=case,
                        scale=scale,
                        rule=rule,
                        policy=policy,
                        **score(ledger, lo, hi),
                    )
                    if split == "is":
                        row.update(
                            early=sum(t.net for t in ledger if t.exit_ns < SPLIT_BLOCK),
                            recent=sum(t.net for t in ledger if t.exit_ns >= SPLIT_BLOCK),
                            anchor_net=refs[case]["net"],
                            anchor_pos=refs[case]["pos_pct"],
                        )
                    batch["records"].append(row)
    return batches


def window(kit, split, frames, costs, choices=None):
    if (split == "is") != (choices is None):
        raise ValueError("only IS can select")
    lo, hi = split_bounds(split)
    anchor = load_anchor(kit, lo, hi)
    tapes = {s: engine.make_tape(f, lo, hi) for s, f in frames.items()}
    anchors = {case: anchor_trades(anchor, scenario) for case, scenario in COSTS.items()}
    result = dict(records=[], ledgers={}, skips={}, choices={})
    grid, leaderboard = [], []
    for case, ledger in anchors.items():
        result["records"].append(
            dict(split=split, book="5751", case=case, scale=1.0, **score(ledger, lo, hi))
        )
        result["ledgers"][f"5751/{case}"] = [asdict(t) for t in ledger]
    for track, filters in signals.FILTERS.items():
        if choices is None:
            rules = list(product(filters, engine.POLICIES))
        else:
            rules = [(choices[track]["rule"], choices[track]["policy"])]
        batches = candidates(split, track, rules, frames, tapes, costs, anchors)
        if choices is None:
            ranking = []
            for (rule, policy), batch in batches.items():
                grid.extend(batch["records"])
                ranking.append(rank(track, rule, policy, batch["records"]))
            ranking.sort(key=lambda row: row["key"])
            leaderboard.extend(ranking)
            chosen = ranking[0]["rule"], ranking[0]["policy"]
        else:
            chosen = rules[0]
        result["choices"][track] = dict(zip(("rule", "policy"), chosen))
        batch = batches[chosen]
        result["records"].extend(batch["records"])
        result["ledgers"].update(batch["ledgers"])
        result["skips"].update(batch["skips"])
    return result, grid, leaderboard


def prefix_and_minute_checks(result, frames, costs):
    """Reprice locked IS selections. Never use these checks to pick another candidate."""
    lo, hi = split_bounds("is")
    fine = minutes.load_is_minutes(frames["XAUUSD"])
    tapes = {sym: engine.make_tape(f, lo, hi) for sym, f in frames.items()}
    tapes["XAUUSD"] = engine.make_tape(fine, lo, hi, minutes=True)
    checks = dict(minutes=len(fine), xau_hours=len(frames["XAUUSD"]), resolution=[], prefix=[])
    for track, choice in result["choices"].items():
        rule, policy = choice["rule"], choice["policy"]
        orders = engine.orders(tables_for(frames, track, 1.0), rule, lo, hi)
        for case, scenario in COSTS.items():
            trades, rejected = engine.replay(track, orders, tapes, costs, scenario, policy)
            checks["resolution"].append(
                dict(
                    track=track,
                    case=case,
                    skips=rejected,
                    gold=sum(t.symbol == "XAUUSD" for t in trades),
                    **score(trades, lo, hi),
                )
            )
    for cut in prior.signals._CUTS:
        for factor in (1.35, 0.65):
            shock = {}
            for sym, f in frames.items():
                shocked = f.copy()
                shocked.loc[shocked.index >= cut] *= factor
                shock[sym] = shocked
            shocked_tapes = {s: engine.make_tape(f, lo, hi) for s, f in shock.items()}
            for track, choice in result["choices"].items():
                orders = engine.orders(tables_for(shock, track, 1.0), choice["rule"], lo, hi)
                for case, scenario in COSTS.items():
                    trades, _ = engine.replay(
                        track, orders, shocked_tapes, costs, scenario, choice["policy"]
                    )
                    # A gap exit at the open T can change. Compare cash strictly before T.
                    actual = [asdict(t) for t in trades if t.exit_ns < cut.value]
                    expected = [
                        r for r in result["ledgers"][f"{track}/{case}"] if r["exit_ns"] < cut.value
                    ]
                    if not expected or actual != expected:
                        raise ValueError(f"realized prefix mismatch {track} {case} {cut}")
                    checks["prefix"].append(
                        dict(
                            track=track,
                            case=case,
                            cut=cut.isoformat(),
                            factor=factor,
                            closed=len(actual),
                            diffs=0,
                        )
                    )
    return checks


def lock(out, registration):
    files = [
        "registration.json",
        "causality.json",
        "is.json",
        "grid.csv",
        "ranking.json",
        "checks.json",
    ]
    return dict(registration=registration, outputs={key: digest(out / key) for key in files})


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if (ROOT / "runs").resolve() not in out.parents:
        raise ValueError("R22 campaigns belong under runs/")
    registration = manifest(kit)
    costs = load_costs(kit)
    if phase == "is":
        out.mkdir(parents=True, exist_ok=False)
        write(
            out / "registration.json",
            dict(**registration, utc=datetime.now(timezone.utc).isoformat()),
        )
        frames, coverage = load_window(kit, "is")
        write(out / "causality.json", gate(frames))
        result, grid, ranking = window(kit, "is", frames, costs)
        write(out / "is.json", dict(coverage=coverage, **result))
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False)
        write(out / "ranking.json", ranking)
        write(out / "checks.json", prefix_and_minute_checks(result, frames, costs))
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("IS lock mismatch")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    results = {"is": json.loads((out / "is.json").read_text())}
    choices = results["is"]["choices"]
    warm, _ = load_window(kit, "is")
    oos, coverage = load_window(kit, "oos")
    hold, hold_coverage = load_window(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in SYMBOLS}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in SYMBOLS}))
    for split, frames, info in (("oos", main, coverage), ("holdout", hold, hold_coverage)):
        batch, _, _ = window(kit, split, frames, costs, choices)
        results[split] = dict(coverage=info, **batch)
        write(out / f"{split}.json", results[split])
    summary = prior.summarize(results, out)
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
