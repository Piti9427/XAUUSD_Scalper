"""Bounded, read-only inputs for weekly harvest research. Never fall back to legacy costs."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .weekly_challengers import SymbolCost

SYMBOLS = ("XAUUSD", "USDJPY", "EURUSD", "SPXUSD")
_INPUTS = Path("results/r15-weekly-harvest-inputs")
_OHLC = ["open", "high", "low", "close"]


def _number(row: dict, key: str) -> float:
    value = row.get(key)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"missing or invalid numeric field {key}")
    return float(value)


def _cost(symbol: str, raw: dict, norm: dict) -> SymbolCost:
    broker = "US500m" if symbol == "SPXUSD" else symbol + "m"
    quote = "JPY" if symbol == "USDJPY" else "USD"
    triple = 4 if symbol == "SPXUSD" else 2
    if (
        raw.get("name") != broker
        or norm.get("verified") is not True
        or raw.get("currency_profit") != quote
        or norm.get("quote") != quote
        or _number(raw, "swap_mode") != 1
        or _number(raw, "swap_rollover3days") != triple + 1
        or _number(norm, "triple_weekday") != triple
    ):
        raise ValueError(f"{symbol} requires verified POINTS swaps, quote and rollover day")

    point = _number(raw, "point")
    contract = _number(raw, "trade_contract_size")
    volume = _number(raw, "volume_min")
    step = _number(raw, "volume_step")
    spread = _number(raw, "spread") * point
    # The snapshot converts the USDJPY swap debit at bid. The USD cash amount is frozen.
    fx = _number(raw, "bid") if quote == "JPY" else 1.0
    if min(point, contract, volume, step, spread, fx) <= 0:
        raise ValueError(f"{symbol} has nonpositive contract, volume, spread or conversion")
    per_point = point * contract * volume / fx
    if symbol == "XAUUSD":
        if not math.isclose(spread, 0.20):
            raise ValueError("XAUUSD snapshot spread changed")
        spread = 0.24  # Conservative 5751 comparison spread, including the slip calibration.
    expected = {
        "contract": contract,
        "lot_min": volume,
        "lot_step": step,
        "spread": spread,
        "slippage": spread * (0.10 / 0.24),
        "swap_long": _number(raw, "swap_long") * per_point,
        "swap_short": _number(raw, "swap_short") * per_point,
    }
    for key, value in expected.items():
        if not math.isclose(_number(norm, key), value, rel_tol=1e-12):
            raise ValueError(f"{symbol} {key} differs from snapshot or cost policy")
    return SymbolCost(
        symbol=symbol,
        quote=quote,
        triple_weekday=triple,
        bucket="index_metal" if symbol in ("XAUUSD", "SPXUSD") else "usd_fx",
        verified=True,
        **{key: norm[key] for key in expected},
    )


def load_costs(kit: Path) -> dict[str, SymbolCost]:
    """Validate both kit snapshots before exposing any of the four cost rows."""
    raw = json.loads((kit / "results/exness_live_specs.json").read_text(encoding="utf-8"))
    norm = json.loads(
        (kit / _INPUTS / "r10_live_costs_normalized.json").read_text(encoding="utf-8")
    )
    try:
        if raw["account"]["currency"] != "USD":
            raise ValueError("cost snapshot account must use USD")
        costs = {}
        for symbol in SYMBOLS:
            broker = "US500m" if symbol == "SPXUSD" else symbol + "m"
            costs[symbol] = _cost(symbol, raw["symbols"][broker], norm[symbol])
        return costs
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("incomplete live or normalized cost snapshot") from exc


def _bounds(start: pd.Timestamp, end: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    if start.tz is None or end.tz is None or not start < end:
        raise ValueError("expected ordered, timezone-aware bounds")
    return start.tz_convert("UTC"), end.tz_convert("UTC")


def load_h1(kit: Path, symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Load observed H1 opens in [start, end). Keep gaps and reject corrupt candles."""
    start, end = _bounds(start, end)
    if symbol not in SYMBOLS or start != start.floor("h") or end != end.floor("h"):
        raise ValueError("expected a supported symbol and whole UTC hour bounds")
    key = "time" if symbol == "XAUUSD" else "t"
    frame = pd.read_parquet(
        kit / "data/h1" / f"{symbol}_2011_2026_H1.parquet",
        columns=_OHLC,
        filters=[(key, ">=", start), (key, "<", end)],
    )
    idx = frame.index
    if (
        frame.empty
        or not isinstance(idx, pd.DatetimeIndex)
        or str(idx.tz) != "UTC"
        or idx.hasnans
        or not idx.is_unique
        or not idx.equals(idx.floor("h"))
        or idx.min() < start
        or idx.max() >= end
    ):
        raise ValueError(f"{symbol} empty or invalid UTC H1 index")
    frame.index = idx.as_unit("ns")
    frame = frame[_OHLC].astype(float).sort_index()
    o, h, low, c = frame.to_numpy().T
    if (
        not np.isfinite(frame.to_numpy()).all()
        or (low <= 0).any()
        or (low > np.minimum(o, c)).any()
        or (h < np.maximum(o, c)).any()
    ):
        raise ValueError(f"{symbol} invalid H1 OHLC")
    return frame


def load_anchor(kit: Path, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Read the frozen ledger by UTC entry prefix before converting any outcome fields."""
    start, end = _bounds(start, end)
    path = kit / _INPUTS / "xau_5751_trades_r8live_2011_2026.csv"
    first = start.date().isoformat()
    last = (end - pd.Timedelta(nanoseconds=1)).date().isoformat()
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        if header != ["entry_time", "exit_time", "net_usd", "direction", "swap", "mult", "why"]:
            raise ValueError("unexpected 5751 ledger schema")
        for row in reader:
            if not row or not first <= row[0][:10] <= last:
                continue
            entry = pd.to_datetime(row[0], format="ISO8601", utc=True)
            if not start <= entry < end:
                continue
            if len(row) != len(header):
                raise ValueError("malformed 5751 row")
            rows.append([entry, *row[1:]])
    if not rows:
        raise ValueError("empty 5751 window")
    frame = pd.DataFrame(rows, columns=header)
    frame["entry_time"] = frame.entry_time.dt.as_unit("ns")
    frame["exit_time"] = pd.to_datetime(frame.exit_time, format="ISO8601", utc=True).dt.as_unit(
        "ns"
    )
    if (
        frame.entry_time.duplicated().any()
        or frame.exit_time.isna().any()
        or (frame.exit_time < frame.entry_time).any()
        or (frame.exit_time >= end).any()
    ):
        raise ValueError("duplicate, reversed or out-of-window 5751 trade")
    for key in ("net_usd", "swap", "mult"):
        frame[key] = frame[key].astype(float)
        if not np.isfinite(frame[key]).all():
            raise ValueError(f"nonfinite 5751 {key}")
    if (frame.mult <= 0).any():
        raise ValueError("nonpositive 5751 multiplier")
    return frame.sort_values("entry_time", ignore_index=True)
