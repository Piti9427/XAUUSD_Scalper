"""Validate a frozen R26 audit and report only the portfolios actually tested."""

from collections import Counter
from dataclasses import replace
from itertools import product
import math
from numbers import Integral, Real

import pandas as pd

from . import harvest_r21 as engine
from . import run_harvest_r21 as original
from .harvest_r24_weekly import weekly
from .run_harvest_r24 import COSTS, SCALES, SPLIT_BLOCK, WINDOWS, leg_failures
from .verify_harvest_r24 import compound
from .weekly_challengers import split_bounds

PAIRS = ("EURUSD", "USDJPY")
BOOKS = ("5751", "FX", *PAIRS)
PORTFOLIOS = ("Joint", "B_portfolio", "5751+B")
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


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def _validate(results, books):
    if set(results) != set(WINDOWS):
        raise ValueError("incomplete R26 splits")
    expected = {
        (book, case, scale)
        for book, case in product(books, COSTS)
        for scale in ((1.0,) if book in ("5751", *PAIRS) else SCALES)
    }
    centers = {f"{b}/{c}" for b, c in product(books, COSTS)}
    records = []
    for split, batch in results.items():
        rows = batch.get("records", [])
        if (
            len(rows) != len(expected)
            or {(r.get("book"), r.get("case"), r.get("scale")) for r in rows} != expected
            or set(batch.get("ledgers", {})) != centers
            or len(batch.get("choice", ())) != 3
            or tuple(batch["choice"]) != tuple(results["is"].get("choice", ()))
            or type(batch.get("missing_risk")) is not int
            or batch["missing_risk"] < 0
        ):
            raise ValueError(f"incomplete or inconsistent R26 evidence in {split}")
        for row in rows:
            if (
                row.get("split") != split
                or not all(_finite(row.get(k)) for k in (*_FIELDS, "scale"))
                or "pf" not in row
                or (row["pf"] is not None and not _finite(row["pf"]))
                or any(
                    not _finite(row[k])
                    for k in ("loss_weeks", "early", "recent", *PAIRS)
                    if k in row
                )
                or any(
                    k in row and row[k] != value
                    for k, value in zip(("rule", "window", "pace"), batch["choice"])
                )
            ):
                raise ValueError(f"invalid R26 score in {split}")
        records.extend(rows)
    return records


def _paths(batch, books, case):
    paths = {}
    for book in books:
        path = [engine.Trade(**t) for t in batch["ledgers"][f"{book}/{case}"]]
        symbols = (book,) if book in ("5751", *PAIRS) else PAIRS
        if book in ("Joint", "5751+B"):
            symbols = (*PAIRS, "5751")
        if any(
            t.symbol not in symbols
            or t.side not in (-1, 1)
            or not isinstance(t.entry_ns, Integral)
            or not isinstance(t.exit_ns, Integral)
            or not isinstance(t.late_flat, bool)
            or not all(_finite(v) for v in (t.net, t.swap, t.risk))
            or t.risk < 0
            for t in path
        ):
            raise ValueError(f"invalid R26 trade in {book}/{case}")
        paths[book] = path
    if "Joint" in paths:
        native = paths["5751"]
        added = paths["B_portfolio"]
        joint = paths["Joint"]
        # Joint carries the pre-entry risk. The original R8 ledger has no risk column.
        admitted = Counter(replace(t, risk=0.0) for t in joint if t.symbol == "5751")
        if (
            admitted - Counter(replace(t, risk=0.0) for t in native)
            or [t for t in joint if t.symbol != "5751"] != added
            or Counter(paths["5751+B"]) != Counter(native + added)
        ):
            raise ValueError(f"inconsistent R26 portfolio paths in {case}")
    return paths


def _gates(results, records, positive, counts, integrated):
    rows = {(r["split"], r["book"], r["case"], r["scale"]): r for r in records}
    failures = original.control_checks(rows)
    if positive["5751"] != 11:
        failures.append("5751 yearly parity")
    if integrated:
        failures.extend(leg_failures([r for r in records if r["book"] == "B_portfolio"]))
    else:
        failures.append("integration blocked: Joint, B_portfolio and 5751+B untested")
    target = "Joint" if integrated else "FX"
    comparisons = ("Joint", "5751+B") if integrated else ("FX",)
    for split in WINDOWS:
        if integrated and results[split]["missing_risk"]:
            failures.append(f"missing native risk {split}")
        for case in COSTS:
            fx = rows[split, "FX", case, 1]
            if fx["net"] <= 0:
                if integrated:
                    raise ValueError("integration without positive standalone FX centers")
                failures.append(f"FX {case} {split}")
            if fx["late"] or fx["charged"]:
                failures.append(f"FX flat/overnight {case} {split}")
            for book in ("FX", "Joint") if integrated else ("FX",):
                if rows[split, book, case, 1]["dd_pct"] > 15:
                    failures.append(f"{book} DD >15% {case} {split}")
        for scale in SCALES:
            if scale != 1 and rows[split, "FX", "base", scale]["net"] <= 0:
                failures.append(f"FX stability {split} {scale}")
        anchor = rows[split, "5751", "base", 1]
        for book in comparisons:
            base = rows[split, book, "base", 1]
            for field in ("net", "pos_pct"):
                if base[field] <= anchor[field]:
                    failures.append(f"{book} {field} not higher than native {split}")
            if base["dd_pct"] > 22:
                failures.append(f"{book} DD >22% base {split}")
        if rows[split, target, "base", 1]["dd_pct"] >= anchor["dd_pct"]:
            failures.append(f"{target} DD not lower than native {split}")
    for book in comparisons:
        if positive[book] < max(11, positive["5751"]):
            failures.append(f"{book} positive years")
    for row in counts:
        if row["book"] == target and not row["perfect"]:
            failures.append(
                f"{target} profitable weeks {row['split']} {row['case']} "
                f"{row['wins']}/{row['total']}"
            )
    return dict(
        decision="NO_PROMOTION" if failures else "PROMOTE_TO_SHADOW",
        failures=failures,
        live_promotion="BLOCKED",
    )


def summarize(results, out, integrated):
    """Reconcile every center before writing. Pair diagnostics never replace FX."""
    if not isinstance(integrated, bool):
        raise ValueError("explicit integration status required")
    books = BOOKS + PORTFOLIOS if integrated else BOOKS
    records = _validate(results, books)
    centers = {(r["split"], r["book"], r["case"]): r for r in records if r["scale"] == 1}
    paths = {(s, c): _paths(results[s], books, c) for s, c in product(WINDOWS, COSTS)}
    positive = {}
    counts, detail, merged, years, growth = [], [], [], [], []
    for book, case in product(books, COSTS):
        trades = []
        for split in WINDOWS:
            path = paths[split, case][book]
            bounds = split_bounds(split)
            row = centers[split, book, case]
            actual = engine.score(path, *bounds)
            stats, bins = weekly(path, *bounds)
            if split == "is" and book == "FX":
                extra = dict(
                    early=sum(t.net for t in path if t.exit_ns < SPLIT_BLOCK),
                    recent=sum(t.net for t in path if t.exit_ns >= SPLIT_BLOCK),
                    **{s: sum(t.net for t in path if t.symbol == s) for s in PAIRS},
                )
                actual.update({k: value for k, value in extra.items() if k in row})
            if any(row[k] != v for k, v in actual.items()) or (
                "loss_weeks" in row and row["loss_weeks"] != stats["losses"]
            ):
                raise ValueError(f"center ledger mismatch {book}/{case} {split}")
            counts.append(dict(book=book, case=case, split=split, **stats))
            detail.extend(dict(book=book, case=case, split=split, **b) for b in bins)
            trades.extend(path)
        stats, _ = weekly(trades, split_bounds("holdout")[0], split_bounds("oos")[1])
        merged.append(dict(book=book, case=case, **stats))
        annual = {y: 0.0 for y in range(2011, 2027)}
        for trade in trades:
            annual[pd.Timestamp(trade.exit_ns, tz="UTC").year] += trade.net
        years.extend(
            dict(book=book, case=case, year=y, net=round(net, 2)) for y, net in annual.items()
        )
        if case == "base":
            positive[book] = sum(round(net, 2) > 0 for net in annual.values())
        start = split_bounds("is")[0].value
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
    verdict = _gates(results, records, positive, counts, integrated)
    for name, rows in (
        ("comparison", records),
        ("weekly", detail),
        ("week_counts", counts),
        ("unique_weeks", merged),
        ("yearly", years),
        ("compounding", growth),
    ):
        pd.DataFrame(rows).to_csv(out / f"{name}.csv", index=False, mode="x")
    return dict(
        choice=results["is"]["choice"],
        positive_years=positive,
        integrated=integrated,
        replacement=verdict,
        live_promotion="BLOCKED",
    )
