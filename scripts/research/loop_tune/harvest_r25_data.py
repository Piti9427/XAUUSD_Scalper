"""H1 inputs for signal coverage only. These instruments lack verified cost snapshots."""

from pathlib import Path

import numpy as np
import pandas as pd

from .harvest_r21_data import _OHLC, _bounds

EXTRA = ("GBPUSD", "AUDUSD", "NSXUSD", "XAGUSD")


def load_extra(kit: Path, symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Return only observed H1 opens in [start, end), with no imputation or price fallback."""
    start, end = _bounds(start, end)
    if symbol not in EXTRA or start != start.floor("h") or end != end.floor("h"):
        raise ValueError("expected an R25 coverage symbol and whole UTC hour bounds")
    frame = pd.read_parquet(
        kit / "data/h1" / f"{symbol}_2011_2026_H1.parquet",
        columns=_OHLC,
        filters=[("t", ">=", start), ("t", "<", end)],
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
    if any(dtype.kind not in "iuf" for dtype in frame[_OHLC].dtypes):
        raise ValueError(f"{symbol} nonnumeric H1 OHLC")
    frame = frame[_OHLC].astype(float).sort_index()
    values = frame.to_numpy()
    o, high, low, c = values.T
    if (
        not np.isfinite(values).all()
        or (low <= 0).any()
        or (low > np.minimum(o, c)).any()
        or (high < np.maximum(o, c)).any()
    ):
        raise ValueError(f"{symbol} invalid H1 OHLC")
    return frame
