"""Validate R25 evidence and compare complete paths. No signal or candidate selection."""

from itertools import product
import math

import pandas as pd

from . import harvest_r21 as engine
from . import run_harvest_r21 as original
from .harvest_r24_weekly import weekly
from .run_harvest_r24 import COSTS, SCALES, WINDOWS, leg_failures
from .verify_harvest_r24 import compound
from .weekly_challengers import split_bounds

BOOKS = ("5751", "A", "5751+A", "B", "B_portfolio", "5751+B", "Joint", "FX")
_FIELDS = (
    "net",
    "dd_pct",
    "pos_pct",
    "zero_pct",
    "empty_weeks",
    "dry",
    "weeks",
    "trades",
    "swap",
    "late",
    "charged",
)


def _validate(results):
    if set(results) != set(WINDOWS):
        raise ValueError("incomplete R25 splits")
    expected = {
        (book, case, scale)
        for book, case in product(BOOKS, COSTS)
        for scale in ((1.0,) if book in ("5751", "FX") else SCALES)
    }
    centers = {f"{book}/{case}" for book, case in product(BOOKS, COSTS)}
    records = []
    for split, batch in results.items():
        rows = batch["records"]
        if (
            len(rows) != len(expected)
            or {(r["book"], r["case"], r["scale"]) for r in rows} != expected
            or any(r["split"] != split for r in rows)
            or set(batch["ledgers"]) != centers
            or tuple(batch["choice"]) != tuple(results["is"]["choice"])
            or type(batch.get("missing_risk")) is not int
            or batch["missing_risk"] < 0
        ):
            raise ValueError(f"incomplete or inconsistent R25 evidence in {split}")
        for r in rows:
            if any(not math.isfinite(r[k]) for k in _FIELDS) or (
                r["pf"] is not None and not math.isfinite(r["pf"])
            ):
                raise ValueError(f"nonfinite R25 evidence in {split}")
        records.extend(rows)
    return records


def _gates(results, records, positive, counts):
    baseline = [r for r in records if r["book"] in original.BOOKS]
    joint = [r for r in baseline if r["book"] != "5751+B"]
    joint.extend(dict(r, book="5751+B") for r in records if r["book"] == "Joint")
    old = original.evaluate(baseline, positive)
    guarded = original.evaluate(joint, {**positive, "5751+B": positive["Joint"]})
    failures = [f"5751+B {label}" for label in old["B"]["failures"]]
    failures.extend(f"Joint {label}" for label in guarded["B"]["failures"])
    failures.extend(leg_failures([r for r in records if r["book"] == "B_portfolio"]))
    dd = {
        (r["split"], r["book"]): r["dd_pct"]
        for r in records
        if r["scale"] == 1 and r["case"] == "base"
    }
    for split in WINDOWS:
        if results[split]["missing_risk"]:
            failures.append(f"missing native risk {split}")
        if dd[split, "Joint"] >= dd[split, "5751"]:
            failures.append(f"Joint DD not lower than native {split}")
    for row in counts:
        if row["book"] == "Joint" and not row["perfect"]:
            failures.append(
                f"profitable weeks {row['split']} {row['case']} {row['wins']}/{row['total']}"
            )
    return dict(
        choice=results["is"]["choice"],
        positive_years=positive,
        original_gates=old,
        joint_gates=guarded,
        replacement=dict(
            decision="NO_PROMOTION" if failures else "PROMOTE_TO_SHADOW",
            failures=failures,
            live_promotion="BLOCKED",
        ),
        live_promotion="BLOCKED",
    )


def summarize(results, out):
    """Use the supplied center paths once each. Distinct weeks are descriptive only."""
    records = _validate(results)
    centers = {(r["split"], r["book"], r["case"]): r for r in records if r["scale"] == 1}
    start = split_bounds("is")[0].value
    positive = {}
    counts, detail, merged, years, growth = [], [], [], [], []
    for book, case in product(BOOKS, COSTS):
        trades = []
        for split in WINDOWS:
            bounds = split_bounds(split)
            path = [engine.Trade(**t) for t in results[split]["ledgers"][f"{book}/{case}"]]
            if any(not math.isfinite(v) for t in path for v in (t.net, t.swap, t.risk)):
                raise ValueError(f"nonfinite R25 trade {book}/{case} {split}")
            actual = engine.score(path, *bounds)
            row = centers[split, book, case]
            if any(row[k] != v for k, v in actual.items()):
                raise ValueError(f"center ledger mismatch {book}/{case} {split}")
            stats, rows = weekly(path, *bounds)
            counts.append(dict(book=book, case=case, split=split, **stats))
            detail.extend(dict(book=book, case=case, split=split, **r) for r in rows)
            trades.extend(path)
        stats, _ = weekly(trades, split_bounds("holdout")[0], split_bounds("oos")[1])
        merged.append(dict(book=book, case=case, **stats))
        annual = {y: 0.0 for y in range(2011, 2027)}
        for t in trades:
            annual[pd.Timestamp(t.exit_ns, tz="UTC").year] += t.net
        years.extend(
            dict(book=book, case=case, year=y, net=round(net, 2)) for y, net in annual.items()
        )
        if case == "base":
            positive[book] = sum(round(value, 2) > 0 for value in annual.values())
        main = [t for t in trades if t.entry_ns >= start]
        strict = compound(main, strict=True)
        growth.append(
            dict(
                book=book,
                case=case,
                **engine.compound(main),
                ties=strict["ties"],
                strict_end=strict["end"],
                strict_dd_pct=strict["dd_pct"],
                strict_trades=strict["trades"],
            )
        )
    summary = _gates(results, records, positive, counts)
    for name, rows in (
        ("comparison", records),
        ("weekly", detail),
        ("week_counts", counts),
        ("unique_weeks", merged),
        ("yearly", years),
        ("compounding", growth),
    ):
        pd.DataFrame(rows).to_csv(out / f"{name}.csv", index=False, mode="x")
    return summary
