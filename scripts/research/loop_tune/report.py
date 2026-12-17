"""Write iteration logs. A data-absent run has status fields and no performance numbers."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .cost_policy import execution_review
from .metrics import COMPARISON_COLUMNS
from .preregister import EXTERNAL_CONTEXT, GRID_HASH, ITERATION_ID, grid_payload
from .source_pin import SOURCE_REVISION


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def write_data_absent(output: Path, missing: list[str]) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    payload = {
        "event": "data_absent",
        "iteration": ITERATION_ID,
        "grid_hash": GRID_HASH,
        "source_revision": SOURCE_REVISION,
        "status": "DATA_ABSENT",
        "measured": False,
        "missing_file_count": len(missing),
        "missing_files_sample": missing[:12],
        "cache_layout": "xauusd_{bid|ask}_m1_{year}_{month:02}.csv plus .source.json",
        "external_context_measured_by_this_harness": False,
        "execution_review": execution_review(),
    }
    _write_json(output / "DATA_ABSENT.json", payload)
    with (output / "iteration-log.jsonl").open("w") as handle:
        handle.write(
            json.dumps(
                {"event": "preregistered", "iteration": ITERATION_ID, "grid_hash": GRID_HASH}
            )
            + "\n"
        )
        handle.write(json.dumps(payload) + "\n")
    return payload


def comparison_row(family: str, spec: str, role: str, scenario: str, summary: dict) -> dict:
    if summary.get("measured") is False:
        raise ValueError("refusing an unmeasured comparison row")
    row = {
        "iteration": ITERATION_ID,
        "family": family,
        "spec": spec,
        "role": role,
        "cost_scenario": scenario,
        "measured": True,
    }
    for column in COMPARISON_COLUMNS:
        if column in row:
            continue
        if column not in summary:
            raise ValueError(f"measured summary missing {column}")
        row[column] = summary[column]
    return row


def write_comparison(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COMPARISON_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: "" if row.get(key) is None else row.get(key) for key in COMPARISON_COLUMNS}
            )


def write_preregistration(output: Path) -> None:
    _write_json(
        output / "preregistration.json",
        {
            "grid_hash": GRID_HASH,
            "grid": grid_payload(),
            "external_context": EXTERNAL_CONTEXT,
            "source_revision": SOURCE_REVISION,
            "execution_review": execution_review(),
        },
    )
