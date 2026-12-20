"""R25 single-audit research. A locked portfolio remains separate from the R8 control."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, replace
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import pandas as pd

from . import harvest_r25_data as data
from . import harvest_r25_native as native
from . import harvest_r25_portfolio as router
from . import harvest_r25_report as report
from . import harvest_r25_signals as signals
from . import run_harvest_r24 as prev
from . import verify_harvest_r24 as verify_prev
from .harvest_r21 import Trade, anchor_trades, score, week
from .harvest_r21_data import SYMBOLS, load_anchor, load_costs
from .harvest_r22 import make_tape, orders
from .run_harvest_r21 import ROOT, WINDOWS, digest, load_window, write
from .run_harvest_r22 import COSTS, lock
from .weekly_challengers import split_bounds

PLAN = ROOT / "docs/research/2026-12-18/weekly-harvest-r25/PREREGISTER.md"
REFERENCE = ROOT / "runs/weekly-harvest-r24-20261218"
SCALES = signals.SCALES
GRID = tuple(product(signals.RULES, router.POLICIES, router.PACES))
PATHS = ("B", "B_portfolio", "5751+B", "Joint")
FX = ("EURUSD", "USDJPY")


def manifest(kit):
    prior = prev.manifest(kit)
    if prev.lock(REFERENCE, prior) != json.loads((REFERENCE / "lock.json").read_text()):
        raise ValueError("R24 source or lock mismatch")
    files = [
        Path(m.__file__)
        for m in (data, native, router, report, signals, prev, prev.weeks, verify_prev)
    ]
    files.extend(kit / "data/h1" / f"{s}_2011_2026_H1.parquet" for s in data.EXTRA)
    files.extend([native.DIAG, PLAN, Path(__file__)])
    return dict(source={f.name: digest(f) for f in files}, prior=prior, live_promotion="BLOCKED")


def load(kit, split):
    frames, info = load_window(kit, split)
    for s in data.EXTRA:
        f = data.load_extra(kit, s, *split_bounds(split))
        frames[s] = f
        info[s] = dict(
            rows=len(f),
            start=f.index[0].isoformat(),
            last=f.index[-1].isoformat(),
            max_gap_hours=f.index.to_series().diff().max().total_seconds() / 3600,
            use="signals only",
        )
    return frames, info


def gate(frames):
    checks = [dict(tf="H4", **row) for row in prev.gate(frames)]
    for s in (*SYMBOLS, *data.EXTRA):
        rows = signals.causality_gate(frames[s])
        if len(rows) != 20 or any(r["diffs"] or not all(r["counts"].values()) for r in rows):
            raise ValueError(f"incomplete H1 evidence {s}")
        checks.extend(dict(tf="H1", symbol=s, **r) for r in rows)
    return checks


def select(batches, baseline, missing):
    if set(batches) != set(GRID):
        raise ValueError("incomplete IS grid")
    ranking = []
    ref = baseline["base"]
    expected = set(product(PATHS, COSTS, SCALES))
    for (rule, policy, pace), batch in batches.items():
        rows = batch["records"]
        lookup = {(r["book"], r["case"], r["scale"]): r for r in rows}
        if (
            len(rows) != len(expected)
            or set(lookup) != expected
            or any(
                r["split"] != "is"
                or not all(math.isfinite(r[k]) for k in ("pos_pct", "dd_pct", "net"))
                for r in rows
            )
        ):
            raise ValueError("invalid IS evidence")

        def center(book, case="base"):
            return lookup[book, case, 1.0]

        combined = [center("Joint", c) for c in COSTS]
        legs = [center(b, c) for b, c in product(("B", "B_portfolio"), COSTS)]
        positive = all(t["net"] > 0 for t in legs)
        stable = all(
            lookup[b, "base", s]["net"] > 0 for b, s in product(("B", "B_portfolio"), SCALES)
        )
        economic = (
            not missing
            and positive
            and stable
            and all(not (t["late"] or t["charged"]) for t in legs)
            and all(
                center(b)["net"] > ref["net"]
                and center(b)["pos_pct"] > ref["pos_pct"]
                and center(b)["dd_pct"] <= 22
                for b in ("5751+B", "Joint")
            )
        )
        lower = center("Joint")["dd_pct"] < ref["dd_pct"]
        frequency = min(t["pos_pct"] for t in combined)
        worst = max(t["dd_pct"] for t in combined)
        losses = max(t["loss_weeks"] for t in combined)
        passed = economic and lower and frequency == 100
        key = (
            -int(passed),
            -int(economic),
            -int(lower),
            -int(positive),
            -frequency,
            worst,
            losses,
            rule,
            policy,
            pace,
        )
        ranking.append(
            dict(
                rule=rule,
                policy=policy,
                pace=pace,
                passed=passed,
                economic=economic,
                lower=lower,
                positive=positive,
                min_positive_pct=frequency,
                worst_dd=worst,
                losses=losses,
                key=key,
            )
        )
    return sorted(ranking, key=lambda x: x["key"])


def market(frames, lo, hi, scale, rules):
    checked = {s: frames[s] for s in SYMBOLS}
    swing = orders(prev.r23.tables(checked, scale), "upper_half", lo, hi)
    feats = {s: signals.features(f, scale) for s, f in checked.items()}
    intra = {rule: orders(feats, rule, lo, hi) for rule in rules}
    return swing, intra


def opportunities(frames, lo, hi, rule):
    evidence = {}
    for s, f in frames.items():
        table = signals.features(f, 1.0)
        active = table.index[(table[rule] != 0) & (table.index >= lo) & (table.index < hi)]
        available = active.intersection(f.index)
        evidence[s] = dict(
            signals=len(active),
            exact_opens=len(available),
            weeks=len({week(t.value) for t in available}),
            priced=s in SYMBOLS,
        )
    return evidence


def evidence(trades, lo, hi):
    metrics = score(trades, lo, hi)
    metrics["loss_weeks"] = round(
        (100 - metrics["pos_pct"] - metrics["zero_pct"]) * metrics["weeks"] / 100
    )
    return metrics


def window(kit, split, frames, costs, choice=None):
    if split not in WINDOWS or (choice is None) != (split == "is"):
        raise ValueError("select only on IS")
    if choice is not None and choice not in GRID:
        raise ValueError("invalid choice")
    lo, hi = split_bounds(split)
    raw = load_anchor(kit, lo, hi)
    anchors = {case: anchor_trades(raw, sc) for case, sc in COSTS.items()}
    risks = {case: native.load_risks(raw, sc) for case, sc in COSTS.items()}
    missing = len(raw) - len(set(risks["base"]) & set(risks["stress"]))
    refs = {case: evidence(t, lo, hi) for case, t in anchors.items()}
    tapes = {s: make_tape(frames[s], lo, hi) for s in SYMBOLS}
    batches = {
        pair: dict(records=[], ledgers={}, legs={}, skips={})
        for pair in (GRID if choice is None else [choice])
    }
    rules = sorted({p[0] for p in batches})
    for scale in SCALES:
        swing, intra = market(frames, lo, hi, scale, rules)
        if scale == 1:
            center = (swing, intra)
        for (rule, policy, pace), batch in batches.items():
            for case, sc in COSTS.items():
                args = (swing, intra[rule], tapes, costs, sc, policy, pace)
                solo, skips = router.replay(*args)
                joint, reasons = router.replay(*args, anchors[case], risks[case])
                batch["skips"][f"B/{case}/{scale}"] = skips
                batch["skips"][f"Joint/{case}/{scale}"] = reasons
                added = [t for leg, t in joint if leg != "native"]
                paths = {
                    "B": [t for _, t in solo],
                    "B_portfolio": added,
                    "5751+B": anchors[case] + added,
                    "Joint": [t for _, t in joint],
                }
                if scale == 1:
                    for name, stream in (("B", solo), ("Joint", joint)):
                        batch["legs"][f"{name}/{case}"] = [leg for leg, _ in stream]
                for book, path in paths.items():
                    batch["records"].append(
                        dict(
                            split=split,
                            book=book,
                            case=case,
                            rule=rule,
                            policy=policy,
                            pace=pace,
                            scale=scale,
                            **evidence(path, lo, hi),
                        )
                    )
                    if scale == 1:
                        batch["ledgers"][f"{book}/{case}"] = [asdict(t) for t in path]
    ranking, grid = [], []
    if choice is None:
        ranking = select(batches, refs, missing)
        choice = tuple(ranking[0][k] for k in ("rule", "policy", "pace"))
        grid = [r for batch in batches.values() for r in batch["records"]]
    rule, policy, pace = choice
    result = batches[choice]
    result.update(
        choice=choice, missing_risk=missing, opportunities=opportunities(frames, lo, hi, rule)
    )
    # The anchor and prior A control are imported only after the IS choice is frozen.
    frozen = json.loads((REFERENCE / f"{split}.json").read_text())
    for case, sc in COSTS.items():
        key = f"5751/{case}"
        if [asdict(t) for t in anchors[case]] != frozen["ledgers"][key]:
            raise ValueError("5751 parity failure")
        for name in ("5751", "A", "5751+A"):
            result["ledgers"][f"{name}/{case}"] = [
                asdict(t) for t in prev.path_for(frozen, name, case)
            ]
        fxorders = [[o for o in stream if o[1] in FX] for stream in (center[0], center[1][rule])]
        fx, _ = router.replay(*fxorders, tapes, costs, sc, policy, pace)
        trades = [t for _, t in fx]
        result["ledgers"][f"FX/{case}"] = [asdict(t) for t in trades]
        result["records"].append(
            dict(split=split, book="FX", case=case, scale=1.0, **evidence(trades, lo, hi))
        )
    result["records"].extend(r for r in frozen["records"] if r["book"] in ("5751", "A", "5751+A"))
    return result, grid, ranking, risks


def verify_selection(batch, frames, costs, risks):
    rule, policy, pace = batch["choice"]
    lo, hi = split_bounds("is")

    def setup(data):
        swing, intra = market(data, lo, hi, 1.0, [rule])
        return swing, intra[rule], {s: make_tape(data[s], lo, hi) for s in SYMBOLS}

    base = setup(frames)

    def run_case(mkt, case, book, stream, reserve):
        trace = []
        ledger, _ = router.replay(
            *mkt,
            costs,
            COSTS[case],
            policy,
            pace,
            stream if book == "Joint" else (),
            reserve,
            trace=trace,
        )
        return [t for _, t in ledger], trace

    anchors = {case: [Trade(**t) for t in batch["ledgers"][f"5751/{case}"]] for case in COSTS}
    reference = {}
    for case, book in product(COSTS, ("B", "Joint")):
        ledger, trace = run_case(base, case, book, anchors[case], risks[case])
        if [asdict(t) for t in ledger] != batch["ledgers"][f"{book}/{case}"]:
            raise ValueError("unreproducible IS selection")
        reference[case, book] = ledger, trace
    prefix = []
    for cut, mode in product(
        prev.CUTS, ("price_up", "price_down", "future_net", "delete_future", "future_risk")
    ):
        mkt = base
        if mode.startswith("price"):
            changed = {s: f.copy() for s, f in frames.items()}
            for f in changed.values():
                f.loc[f.index >= cut] *= 1.35 if mode == "price_up" else 0.65
            mkt = setup(changed)
        for case in COSTS:
            stream = anchors[case]
            reserve = risks[case]
            if not any(t.entry_ns > cut.value for t in stream):
                raise ValueError("no future anchor")
            if mode == "future_net":
                stream = [
                    replace(t, net=-t.net - 500) if t.exit_ns >= cut.value else t for t in stream
                ]
            if mode == "delete_future":
                stream = [t for t in stream if t.entry_ns <= cut.value]
            if mode == "future_risk":
                reserve = {k: v if k <= cut.value else 10000.0 for k, v in reserve.items()}
            for book in ("B", "Joint") if mode.startswith("price") else ("Joint",):
                old, before = reference[case, book]
                new, after = run_case(mkt, case, book, stream, reserve)

                def prior(path):
                    return [t for t in path if t.exit_ns < cut.value]

                def decisions(rows):
                    # A shocked entry open can affect the fill at the cut, not the budget.
                    return [
                        dict(t, decision=None) if t["when"] == cut.value else t
                        for t in rows
                        if t["when"] <= cut.value
                    ]

                if (
                    not prior(old)
                    or prior(old) != prior(new)
                    or not decisions(before)
                    or decisions(before) != decisions(after)
                ):
                    raise ValueError(f"prefix mismatch {cut} {mode} {book} {case}")
                prefix.append(
                    dict(
                        cut=cut.isoformat(),
                        mode=mode,
                        book=book,
                        case=case,
                        budgets=len(decisions(before)),
                        closed=len(prior(old)),
                        diffs=0,
                    )
                )
    minutes = prev.r22.minutes.load_is_minutes(frames["XAUUSD"])
    base[2]["XAUUSD"] = make_tape(minutes, lo, hi, minutes=True)
    resolution = []
    for case, book in product(COSTS, ("B", "Joint")):
        trades, _ = run_case(base, case, book, anchors[case], risks[case])
        resolution.append(dict(book=book, case=case, **evidence(trades, lo, hi)))
    return dict(
        prefix=prefix, resolution=resolution, minutes=len(minutes), xau_hours=len(frames["XAUUSD"])
    )


def attribution(results, out):
    rows = []
    for split, batch in results.items():
        for key, legs in batch["legs"].items():
            book, case = key.split("/")
            for leg, trade in zip(legs, batch["ledgers"][key], strict=True):
                rows.append(
                    dict(
                        split=split,
                        book=book,
                        case=case,
                        leg=leg,
                        symbol=trade["symbol"],
                        net=trade["net"],
                        risk=trade["risk"],
                        swap=trade["swap"],
                    )
                )
    groups = pd.DataFrame(rows).groupby(["split", "book", "case", "leg", "symbol"])
    groups.agg(
        trades=("net", "size"),
        net=("net", "sum"),
        max_planned=("risk", "max"),
        swap=("swap", "sum"),
    ).to_csv(out / "attribution.csv", mode="x")


def run(phase, kit, out):
    kit, out = kit.resolve(), out.resolve()
    if (ROOT / "runs").resolve() not in out.parents:
        raise ValueError("output belongs under runs/")
    registration = manifest(kit)
    costs = load_costs(kit)
    if phase == "is":
        out.mkdir(parents=True, exist_ok=False)
        write(
            out / "registration.json",
            dict(**registration, utc=datetime.now(timezone.utc).isoformat()),
        )
        frames, coverage = load(kit, "is")
        write(out / "causality.json", gate(frames))
        batch, grid, ranking, risks = window(kit, "is", frames, costs)
        write(out / "is.json", dict(**batch, coverage=coverage))
        pd.DataFrame(grid).to_csv(out / "grid.csv", index=False, mode="x")
        write(out / "ranking.json", ranking)
        write(out / "checks.json", verify_selection(batch, frames, costs, risks))
        write(out / "lock.json", lock(out, registration))
        print(pd.DataFrame(ranking).drop(columns="key").to_string(index=False))
        return
    if phase != "audit" or json.loads((out / "lock.json").read_text()) != lock(out, registration):
        raise ValueError("R25 lock mismatch")
    results = {"is": json.loads((out / "is.json").read_text())}
    choice = tuple(results["is"]["choice"])
    head = json.loads((out / "ranking.json").read_text())[0]
    if choice != tuple(head[k] for k in ("rule", "policy", "pace")) or choice not in GRID:
        raise ValueError("invalid IS selection")
    write(out / "audit_started.json", dict(utc=datetime.now(timezone.utc).isoformat()))
    warm, _ = load(kit, "is")
    oos, coverage = load(kit, "oos")
    hold, hold_coverage = load(kit, "holdout")
    main = {s: pd.concat([warm[s], oos[s]]) for s in warm}
    write(out / "causality_full.json", gate({s: pd.concat([hold[s], main[s]]) for s in main}))
    for split, frames, info in (("oos", main, coverage), ("holdout", hold, hold_coverage)):
        batch, _, _, _ = window(kit, split, frames, costs, choice)
        results[split] = dict(**batch, coverage=info)
        write(out / f"{split}.json", results[split])
    attribution(results, out)
    summary = report.summarize(results, out)
    write(out / "verdict.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("is", "audit"))
    parser.add_argument("--kit", type=Path, default=ROOT.parent / "c22-weekly-loop-tune")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.phase, args.kit, args.output)
