"""Reserved gold sources for the coordinator's one locked R30 audit.

The original HistData importer kept the first source occurrence of each
converted UTC minute. This convention reproduces the historical comparator.
An ambiguous CSV is ineligible for Joint unless independently authenticated.
"""

from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd

from . import harvest_r22_minutes as pinned
from . import harvest_r29_native as native
from .weekly_challengers import split_bounds


def _blocks(split):
    if split == "holdout":
        for y in range(2010, 2015):
            path = native.ARCHIVE / f"regime-search-20261128/hd/x{y}.zip"
            with ZipFile(path) as archive:
                yield path.name, archive.read(f"DAT_ASCII_XAUUSD_M1_{y}.csv")
    else:
        for period in (*range(2021, 2026), *range(202601, 202612)):
            path = native.ARCHIVE / "histdata" / f"DAT_ASCII_XAUUSD_M1_{period}.csv"
            yield path.name, path.read_bytes()


def _validate(frame, *, unique=True):
    index = frame.index
    if (
        frame.empty
        or not isinstance(index, pd.DatetimeIndex)
        or str(index.tz) != "UTC"
        or index.hasnans
        or not index.equals(index.floor("min"))
        or (unique and (not index.is_unique or not index.is_monotonic_increasing))
    ):
        raise ValueError("invalid XAUUSD UTC M1 index")
    if any(t.kind not in "iuf" for t in frame.dtypes):
        raise ValueError("nonnumeric XAUUSD M1 prices")
    values = frame.to_numpy()
    o, h, low, c = values.T
    if (
        not np.isfinite(values).all()
        or (low <= 0).any()
        or (low > np.minimum(o, c)).any()
        or (h < np.maximum(o, c)).any()
    ):
        raise ValueError("invalid XAUUSD M1 prices")


def _first_occurrence(source):
    """Count conflicting timestamps separately from redundant copies of retained prices."""
    _validate(source, unique=False)
    repeated = source.index.duplicated(keep="first")
    first = source.loc[~repeated]
    extra = source.loc[repeated]
    changed = (first.reindex(extra.index).to_numpy() != extra.to_numpy()).any(axis=1)
    conflicts = extra.index[changed].unique().sort_values()
    diagnostic = dict(
        source_rows=len(source),
        unique_rows=len(first),
        removed_rows=len(extra),
        identical=int((~changed).sum()),
        conflicting_rows=int(changed.sum()),
        conflicting_times=len(conflicts),
        conflict_times_sha256=sha256(conflicts.as_unit("ns").asi8.tobytes()).hexdigest(),
        joint_blocked=bool(len(conflicts)),
        reason="conflicting minute data" if len(conflicts) else "no conflicting prices",
        policy="first occurrence in sorted source-file and physical row order before UTC sort",
    )
    return first.sort_index(), diagnostic


def minutes(split):
    """Historical reference tape, source commitments and duplicate evidence.

    Call only after the R30 audit marker. OOS includes IS warmup. The 2010
    history is for reproducing the original holdout control only.
    """
    if split not in ("holdout", "oos"):
        raise ValueError("reserved gold window required")
    lo, hi = split_bounds(split)
    start = lo if split == "oos" else pd.Timestamp("2010-01-01", tz="UTC")
    blocks = []
    sources = {}
    for name, raw in _blocks(split):
        if name in sources:
            raise ValueError("duplicate source name")
        sources[name] = sha256(raw).hexdigest()
        block = pd.read_csv(
            BytesIO(raw),
            sep=";",
            header=None,
            names=["stamp", *native.OHLC, "vol"],
            usecols=["stamp", *native.OHLC],
        )
        # load.py and build_hold.py determine London offset at the shifted instant.
        idx = pd.DatetimeIndex(pd.to_datetime(block.pop("stamp"), format="%Y%m%d %H%M%S", utc=True))
        idx = idx + pd.Timedelta(hours=5)
        summer = idx.tz_convert("Europe/London").tz_localize(None) != idx.tz_localize(None)
        block.index = (idx - pd.to_timedelta(summer.astype(int), unit="h")).as_unit("ns")
        if block.index.hasnans:
            raise ValueError("missing M1 timestamp")
        blocks.append(block.loc[(block.index >= start) & (block.index < hi)])
    frame, diagnostic = _first_occurrence(pd.concat(blocks))
    if frame.index.max() < lo:
        raise ValueError("no observations in requested window")
    if split == "oos":
        frame = pd.concat([native._minutes(), frame])
    _validate(frame)
    return frame, sources, diagnostic


def authenticated_oos(raw, h1):
    """Authenticate the original R22 payload once, then validate both split views."""
    lo, cut = split_bounds("is")
    _, hi = split_bounds("oos")
    payload = pinned.M1_PATH.read_bytes()
    if sha256(payload).hexdigest() != pinned.M1_SHA256:
        raise ValueError("XAUUSD M1 SHA-256 mismatch")
    # Never pass the mutable path to pandas or decode a different payload.
    source = pd.read_pickle(BytesIO(payload))
    del payload
    if (
        not isinstance(source, pd.DataFrame)
        or not isinstance(source.index, pd.DatetimeIndex)
        or str(source.index.tz) != "UTC"
    ):
        raise ValueError("XAUUSD M1 requires UTC")
    frame = source.loc[(source.index >= lo) & (source.index < hi), list(native.OHLC)].copy()
    del source
    frame.index = frame.index.as_unit("ns")
    _validate(frame)
    original = native._minutes()
    ins = frame.loc[frame.index < cut]
    oos = frame.loc[frame.index >= cut]
    if not (
        ins.index.equals(original.index) and np.array_equal(ins.to_numpy(), original.to_numpy())
    ):
        raise ValueError("pinned M1 fails independent IS gold reconstruction")
    if not isinstance(h1.index, pd.DatetimeIndex) or str(h1.index.tz) != "UTC":
        raise ValueError("XAUUSD H1 requires UTC")
    for name, view, start, end in (("IS", ins, lo, cut), ("OOS", oos, cut, hi)):
        hourly = h1.loc[(h1.index >= start) & (h1.index < end)]
        if view.empty or hourly.empty:
            raise ValueError(f"empty {name} gold history")
        try:
            pinned._check_parity(view, hourly)
        except ValueError as exc:
            raise ValueError(f"pinned M1 fails {name} H1 parity") from exc
    _validate(raw)
    csv = raw.loc[(raw.index >= cut) & (raw.index < hi), list(native.OHLC)]
    if csv.empty:
        raise ValueError("missing raw OOS gold history")
    overlap = oos.index.intersection(csv.index)
    diff = (oos.loc[overlap].to_numpy() != csv.loc[overlap].to_numpy()).any(axis=1)
    diagnostic = dict(
        sha256=pinned.M1_SHA256,
        is_rows=len(ins),
        oos_rows=len(oos),
        is_h1_match=True,
        oos_h1_match=True,
        is_gold_match=True,
        overlap=len(overlap),
        different=int(diff.sum()),
        pinned_only=len(oos) - len(overlap),
        raw_only=len(csv) - len(overlap),
        joint_blocked=False,
        reason="R22 pin verified before decoding, exact IS M1 and separate IS and OOS H1 parity",
    )
    return frame, diagnostic
