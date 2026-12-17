"""Run iteration 0. Exits 2 when the pinned M1 cache is absent. Never fabricates metrics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from scripts.research.data import acquire, load_year

from .cost_policy import SELECTION_SCENARIO, execution_review, scenarios
from .pipeline import (
    component_neighbor_ok,
    iter_specs,
    measured_record,
    prepare_market,
    router_intents_for,
    run_window,
    score_selected,
    select_family,
    selection_record,
)
from .preregister import GRID_HASH, ITERATION_ID, ROUTER
from .report import comparison_row, write_comparison, write_data_absent, write_preregistration
from .signals import intents_for_spec
from .source_pin import SOURCE_REVISION, inspect_cache
from .windows import WARMUP_YEARS, OOS_YEARS, HOLDOUT_YEARS, TRAIN_YEARS

RUN_YEARS = tuple(range(2010, 2027))
SCENARIO_NAMES = tuple(item.name for item in scenarios())


def _load(cache: Path):
    frames = []
    audits = []
    for year in RUN_YEARS:
        paired, audit = load_year(cache, year)
        frames.append(paired)
        audits.append(audit)
    combined = pd.concat(frames).sort_index()
    if combined.index.has_duplicates:
        raise ValueError("duplicate M1 timestamps across pinned months")
    return combined, audits


def _evaluate_book(m1, intents, cache_train=None):
    """Return train, walk-forward, oos, and holdout simulations for one intent book."""
    if cache_train is None:
        train = run_window(m1, intents, SELECTION_SCENARIO, "train")
    else:
        train = cache_train
    return {
        "train": train,
        "wf": {
            year: run_window(m1, intents, SELECTION_SCENARIO, "walk_forward_year", year)
            for year in (2018, 2019, 2020)
        },
        "oos": {name: run_window(m1, intents, name, "oos") for name in SCENARIO_NAMES},
        "holdout": {name: run_window(m1, intents, name, "holdout") for name in SCENARIO_NAMES},
    }


def execute(cache: Path, output: Path, download: bool = False) -> dict:
    cache = Path(cache)
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite research output: {output}")
    if download:
        acquire(cache, RUN_YEARS, download=True)
    try:
        inspection = inspect_cache(cache, RUN_YEARS)
    except (ValueError, FileNotFoundError) as exc:
        output.mkdir(parents=True, exist_ok=False)
        payload = {
            "event": "source_pin_fail",
            "iteration": ITERATION_ID,
            "grid_hash": GRID_HASH,
            "source_revision": SOURCE_REVISION,
            "status": "SOURCE_PIN_FAIL",
            "measured": False,
            "error": str(exc),
            "execution_review": execution_review(),
        }
        (output / "SOURCE_PIN_FAIL.json").write_text(json.dumps(payload, indent=2) + "\n")
        payload["exit_code"] = 3
        return payload
    if inspection["status"] != "READY":
        payload = write_data_absent(output, inspection["missing"])
        payload["exit_code"] = 2
        return payload
    paired, audits = _load(cache)
    frames, m1 = prepare_market(paired)
    intents = {spec.name: intents_for_spec(spec, frames) for spec in iter_specs()}
    train = {
        spec.name: run_window(m1, intents[spec.name], SELECTION_SCENARIO, "train")
        for spec in iter_specs()
    }
    winners = {family: select_family(family, train) for family in ("trend", "range", "compression")}
    neighbor_rows = {
        spec.name: selection_record(spec.name, train[spec.name]) for spec in iter_specs()
    }
    rings = component_neighbor_ok(
        {family: row["name"] for family, row in winners.items()},
        neighbor_rows,
    )
    output.mkdir(parents=True)
    write_preregistration(output)
    rows = []
    family_gates = {}
    books = {}
    for family, winner in winners.items():
        name = winner["name"]
        book = _evaluate_book(m1, intents[name], cache_train=train[name])
        books[name] = book
        gate = score_selected(
            oos=book["oos"],
            holdout=book["holdout"],
            wf=book["wf"],
            neighbor_ok=rings[family],
        )
        family_gates[family] = {"spec": name, **gate}
        rows.extend(_rows_for(family, name, book))
    router_name = ROUTER["name"]
    routed = router_intents_for(
        frames,
        winners["trend"]["name"],
        winners["range"]["name"],
        winners["compression"]["name"],
    )
    router_book = _evaluate_book(m1, routed)
    books[router_name] = router_book
    router_gate = score_selected(
        oos=router_book["oos"],
        holdout=router_book["holdout"],
        wf=router_book["wf"],
        neighbor_ok=all(rings.values()),
    )
    family_gates["router"] = {
        "spec": router_name,
        "components": {family: row["name"] for family, row in winners.items()},
        **router_gate,
    }
    rows.extend(_rows_for("router", router_name, router_book))
    write_comparison(output / "comparison.csv", rows)
    _write_trades(output, books)
    manifest = {
        "event": "measured",
        "iteration": ITERATION_ID,
        "grid_hash": GRID_HASH,
        "source_revision": SOURCE_REVISION,
        "status": "MEASURED",
        "measured": True,
        "selection_scenario": SELECTION_SCENARIO,
        "winners": {family: row["name"] for family, row in winners.items()},
        "gates": family_gates,
        "oos_last_bar": str(m1.index[-1]),
        "oos_through_2026_12_31": bool(m1.index[-1] >= pd.Timestamp("2026-12-31", tz="UTC")),
        "data_audit": audits,
        "execution_review": execution_review(),
        "external_context_measured_by_this_harness": False,
        "warmup_years": list(WARMUP_YEARS),
        "train_years": list(TRAIN_YEARS),
        "holdout_years": list(HOLDOUT_YEARS),
        "oos_years": list(OOS_YEARS),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    with (output / "iteration-log.jsonl").open("w") as handle:
        handle.write(
            json.dumps(
                {"event": "preregistered", "iteration": ITERATION_ID, "grid_hash": GRID_HASH}
            )
            + "\n"
        )
        handle.write(json.dumps({"event": "result", "gates": family_gates}, default=str) + "\n")
    (output / "COMPLETE").write_text(
        "Pinned source verified and every preregistered window measured.\n"
    )
    manifest["exit_code"] = 0
    return manifest


def _rows_for(family: str, name: str, book: dict) -> list[dict]:
    rows = [
        comparison_row(family, name, "is_train", SELECTION_SCENARIO, _with_measured(book["train"]))
    ]
    for year, result in book["wf"].items():
        rows.append(
            comparison_row(family, name, f"wf_{year}", SELECTION_SCENARIO, _with_measured(result))
        )
    for role in ("oos", "holdout"):
        for scenario_name, result in book[role].items():
            rows.append(comparison_row(family, name, role, scenario_name, _with_measured(result)))
    return rows


def _with_measured(result) -> dict:
    summary = measured_record(result)
    summary["measured"] = True
    return summary


def _write_trades(output: Path, books: dict) -> None:
    trade_dir = output / "trades"
    trade_dir.mkdir()
    for name, book in books.items():
        _dump(trade_dir / f"{name}__is_train__{SELECTION_SCENARIO}.csv", book["train"])
        for year, result in book["wf"].items():
            _dump(trade_dir / f"{name}__wf_{year}__{SELECTION_SCENARIO}.csv", result)
        for role in ("oos", "holdout"):
            for scenario_name, result in book[role].items():
                _dump(trade_dir / f"{name}__{role}__{scenario_name}.csv", result)


def _dump(path: Path, result) -> None:
    frame = pd.DataFrame(result.trades)
    frame.to_csv(path, index=False)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args(argv)
    if args.download and args.cache is None:
        parser.error("--download still requires the pinned cache directory")
    result = execute(args.cache, args.output, download=args.download)
    print(json.dumps({"status": result["status"], "exit_code": result["exit_code"]}))
    return int(result["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
