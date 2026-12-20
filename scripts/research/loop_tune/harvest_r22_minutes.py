"""Pinned XAUUSD M1 fill tape for the 2015–2020 secondary execution check only."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
import pandas as pd

M1_PATH = (
    Path(__file__).resolve().parents[3]
    / "logs/trade-journal/research/f2f3-validate-20261124/m1.pkl"
)
# logs/trade-journal/mac-research/SYNC-MANIFEST.sha256, verified before decoding.
M1_SHA256 = "abe9394d05e218eacc1cee8d90eeca8be6977340287013f0160b60541643dfee"
_START = pd.Timestamp("2015-01-01", tz="UTC")
_END = pd.Timestamp("2021-01-01", tz="UTC")
_OHLC = {"open": "first", "high": "max", "low": "min", "close": "last"}


def _check_parity(minutes: pd.DataFrame, h1: pd.DataFrame) -> None:
    """Keep partial hours, including late first quotes, and omit empty hours."""
    rebuilt = minutes.resample("1h", label="left", closed="left").agg(_OHLC).dropna()
    if (
        not isinstance(h1.index, pd.DatetimeIndex)
        or str(h1.index.tz) != "UTC"
        or not rebuilt.index.equals(h1.index.tz_convert("UTC").as_unit("ns"))
        or not np.array_equal(rebuilt.to_numpy(), h1[list(_OHLC)].to_numpy())
    ):
        raise ValueError("XAUUSD M1 does not reproduce IS H1 exactly")


def load_is_minutes(h1: pd.DataFrame) -> pd.DataFrame:
    """Return observed UTC minute opens. Never round entries back to the top of an hour."""
    payload = M1_PATH.read_bytes()
    if hashlib.sha256(payload).hexdigest() != M1_SHA256:
        raise ValueError("XAUUSD M1 SHA-256 mismatch")
    # Deserialize only the exact bytes checked above, never reopen a mutable path.
    source = pd.read_pickle(io.BytesIO(payload))
    del payload
    idx = source.index
    if not isinstance(idx, pd.DatetimeIndex) or str(idx.tz) != "UTC":
        raise ValueError("XAUUSD M1 requires a UTC DatetimeIndex")
    minutes = source.loc[(idx >= _START) & (idx < _END), list(_OHLC)].copy()
    del source
    idx = minutes.index.tz_convert("UTC").as_unit("ns")
    if (
        minutes.empty
        or not idx.is_unique
        or not idx.is_monotonic_increasing
        or not idx.equals(idx.floor("min"))
    ):
        raise ValueError("empty or invalid XAUUSD IS minute index")
    minutes.index = idx
    o, h, low, c = minutes.to_numpy().T
    if (
        not np.isfinite(minutes.to_numpy()).all()
        or (low <= 0).any()
        or (low > np.minimum(o, c)).any()
        or (h < np.maximum(o, c)).any()
    ):
        raise ValueError("invalid XAUUSD IS minute prices")
    _check_parity(minutes, h1)
    return minutes
