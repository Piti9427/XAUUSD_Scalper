"""Initial risk reserves for the supplied R8 ledger, using only entry metadata."""

import csv
import math
from pathlib import Path

import pandas as pd

from .weekly_challengers import CostScenario

DIAG = (
    Path(__file__).resolve().parents[3]
    / "logs/trade-journal/research/entry-tp-audit-5751-20261204/trades_diag_all.csv"
)
_FIELDS = ("entry_ms", "side", "mult", "atr_m15", "sl_atr")


def load_risks(frame: pd.DataFrame, scenario: CostScenario, path: Path = DIAG) -> dict[int, float]:
    """Map unique UTC entry nanoseconds to planned USD risk. Missing keys block admission."""
    expected = {}
    entries = frame[["entry_time", "direction", "mult"]]
    for stamp, side, mult in entries.itertuples(index=False, name=None):
        if getattr(stamp, "tzinfo", None) is None:
            continue
        try:
            ns = pd.Timestamp(stamp).value
        except (TypeError, ValueError, OverflowError):
            continue
        if ns % 1_000_000:
            continue
        # Duplicate anchor entries are ambiguous even if their side and size agree.
        expected[ns] = None if ns in expected else (side, mult)

    friction = 0.24 * scenario.spread_mult + 2 * 0.10 * scenario.slip_mult
    risks = {}
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        if any(header.count(key) != 1 for key in _FIELDS):
            raise ValueError("missing or ambiguous 5751 entry metadata header")
        time_col, side_col, mult_col, atr_col, sl_col = (header.index(k) for k in _FIELDS)
        for row in reader:
            if len(row) <= time_col:
                continue
            ms = row[time_col]
            if len(ms) > 13 or not ms.isascii() or not ms.isdigit():
                continue
            ns = int(ms) * 1_000_000
            match = expected.get(ns)
            if match is None:
                continue
            if ns in seen:
                risks.pop(ns, None)
                continue
            seen.add(ns)
            side, size = match
            try:
                if (
                    not isinstance(side, str)
                    or side not in ("BUY", "SELL")
                    or row[side_col] != side
                ):
                    continue
                mult = float(row[mult_col])
                atr, stop = float(row[atr_col]), float(row[sl_col])
                if mult not in (1, 2) or mult != float(size) or not (atr > 0 and stop > 0):
                    continue
                # XAUUSD moves $1 per price unit per minimum lot in the R8 contract.
                risk = (atr * stop + friction) * mult
                if math.isfinite(risk) and risk > 0:
                    risks[ns] = risk
            except (IndexError, TypeError, ValueError, OverflowError):
                continue
    return risks
