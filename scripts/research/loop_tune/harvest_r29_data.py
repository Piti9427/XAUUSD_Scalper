"""Sealed research inputs. No caller can request a reserved split from this loader."""

from hashlib import sha256
from pathlib import Path
import io
import json

import numpy as np
import pandas as pd

from .harvest_r21_data import load_costs, load_h1
from .harvest_r25_data import load_extra
from .weekly_challengers import split_bounds

ROOT = Path(__file__).resolve().parents[3]
FX = ("EURUSD", "USDJPY")
SIGNAL_ONLY = ("GBPUSD", "AUDUSD")
ANCHOR = "results/r15-weekly-harvest-inputs/xau_5751_trades_r8live_2011_2026.csv"
PRIOR = ROOT / "runs/weekly-harvest-r28-20261219/registration.json"


def digest(path):
    with path.open("rb") as f:
        import hashlib

        return hashlib.file_digest(f, "sha256").hexdigest()


def frame_digest(frame):
    content = pd.util.hash_pandas_object(frame, index=True).values.tobytes()
    return sha256(str(tuple(frame.columns)).encode() + content).hexdigest()


def bounded_anchor(path, *, archived_utc=False):
    lo, hi = split_bounds("is")
    start, end = (d.date().isoformat().encode() for d in (lo, hi))
    with path.open("rb") as f:
        header = f.readline().decode("utf-8-sig").strip()
        if header != "entry_time,exit_time,net_usd,direction,swap,mult,why":
            raise ValueError("R8 schema")
        rows = []
        for line in f:
            if start <= line[:10] < end:
                if not start <= line.split(b",", 2)[1][:10] < end:
                    raise ValueError("R8 split crossing")
                rows.append(line)
    if not rows:
        raise ValueError("empty R8")
    df = pd.read_csv(io.BytesIO(b"".join(rows)), names=header.split(","), dtype=str)
    for k in ("entry_time", "exit_time"):
        ts = pd.to_datetime(df[k], format="ISO8601")
        # R8 stores UTC wall times without offsets. Only that pinned source has this schema.
        if archived_utc and ts.dt.tz is None:
            ts = ts.dt.tz_localize("UTC")
        if str(ts.dt.tz) != "UTC" or not ((ts >= lo) & (ts < hi)).all():
            raise ValueError("expected UTC R8")
        df[k] = ts.dt.as_unit("ns")
    for k in ("net_usd", "swap", "mult"):
        df[k] = df[k].astype(float)
        if not np.isfinite(df[k]).all():
            raise ValueError("invalid R8 amount")
    if (
        df.entry_time.duplicated().any()
        or (df.exit_time < df.entry_time).any()
        or not df.mult.isin([1, 2]).all()
        or not df.direction.isin(["BUY", "SELL"]).all()
        or df.why.isna().any()
    ):
        raise ValueError("invalid R8 entry")
    return df.sort_values("entry_time", ignore_index=True)


def check_access(window, access="development"):
    if window != "is" or access != "development":
        raise PermissionError("reserved inputs unavailable to IS")


def load_window(kit, window="is", access="development"):
    check_access(window, access)
    lo, hi = split_bounds(window)
    costs = load_costs(kit)
    for sym in FX:
        if costs[sym].lot_min != 0.01 or not costs[sym].verified:
            raise ValueError("unsupported FX contract")
    frames = {s: load_h1(kit, s, lo, hi) for s in (*FX, "XAUUSD")}
    frames.update({s: load_extra(kit, s, lo, hi) for s in SIGNAL_ONLY})
    anchor = bounded_anchor(kit / ANCHOR, archived_utc=True)
    view = {s: frame_digest(f) for s, f in frames.items()}
    view["R8"] = frame_digest(anchor)
    return frames, costs, anchor, view


def verify_prior(kit):
    """Check archived code and cost pins without hashing mixed market histories."""
    reg = json.loads(PRIOR.read_text())
    names = {}
    while reg:
        names.update({k: v for k, v in reg.get("source", reg).items() if k.endswith(".py")})
        if "prior" not in reg:
            break
        reg = reg["prior"]
    for k, v in names.items():
        if digest(Path(__file__).parent / k) != v:
            raise ValueError(f"source drift {k}")
    for key in (
        "results/exness_live_specs.json",
        "results/r15-weekly-harvest-inputs/r10_live_costs_normalized.json",
    ):
        if digest(kit / key) != reg[Path(key).name]:
            raise ValueError("broker contract drift")
    return digest(PRIOR)
