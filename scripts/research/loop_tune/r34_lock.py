"""Write once, verify from scratch. Locking never aligns events or evaluates a book."""

import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import numba
import numpy as np
import pandas as pd
import pyarrow

from . import harvest_r29_native as N
from . import r33_joint as J
from . import r33_screen as R
from . import r34_events as E
from .r32_screen import KIT

HERE = Path(__file__).resolve().parent
ROOT = R.ROOT
DOC = ROOT / "docs/research/2026-12-20/weekly-harvest-r34/PREREGISTER.md"
OUT = ROOT / "runs/weekly-harvest-r34-20261220"
LOCK = OUT / "lock.json"
DATA = ROOT / "data/research_cache/r34_external"
R29 = ROOT / "runs/weekly-harvest-r29-20261219-v2/registration.json"
R31 = J.R31
EXTERNAL = (
    "fomc_calendar_2015_2020.csv",
    "clean/bls_calendar_2015_2020.csv",
    "clean/usmpd_statements_2015_2020.csv",
    "clean/usmpd_minutes_2015_2020.csv",
    "clean/gvz_2015_2020.csv",
    "clean/cot_gold_disagg_2015_2020.csv",
    "clean/treasury_10y_2015_2020.csv",
)
COSTS = (
    "results/exness_live_specs.json",
    "results/r15-weekly-harvest-inputs/r10_live_costs_normalized.json",
)


def digest(path):
    if path.is_symlink():
        raise ValueError(f"unexpected symlink: {path.name}")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _stamps(file):
    """Mirror N._read_minutes clock, projecting only column zero."""
    stamps = pd.read_csv(file, sep=";", header=None, usecols=[0])[0]
    utc = pd.DatetimeIndex(pd.to_datetime(stamps, format="%Y%m%d %H%M%S", utc=True))
    shifted = utc + pd.Timedelta(hours=5)
    summer = shifted.tz_convert("Europe/London").tz_localize(None) != shifted.tz_localize(None)
    return (shifted - pd.to_timedelta(summer.astype(int), unit="h")).as_unit("ns")


def clock():
    parts = []
    for year, path in enumerate(N.source_paths()[1:], 2015):
        if path.suffix == ".zip":
            with ZipFile(path) as archive, archive.open(f"DAT_ASCII_XAUUSD_M1_{year}.csv") as f:
                parts.append(_stamps(f))
        else:
            parts.append(_stamps(path))
    idx = parts[0].append(parts[1:])
    ordered = idx.unique().sort_values()
    if len(ordered) != 2_118_138 or len(idx) - len(ordered) != 120:
        raise ValueError("unexpected IS timestamp count")
    return E.structural_check(ordered)


def sources():
    """Include every R34 module/test, including new ones, and frozen replay dependencies."""
    prior = (
        "harvest_r21",
        "harvest_r21_data",
        "harvest_r29_data",
        "harvest_r29_native",
        "harvest_r29_fast",
        "harvest_r29_replay",
        "harvest_r29_scoring",
        "harvest_r29_grid",
        "run_harvest_r29",
        "r30_engine",
        "r31_account",
        "r31_joint",
        "r31_screen",
        "r31_gates",
        "r32_screen",
        "weekly_challengers",
        "windows",
    )
    paths = [HERE / f"{name}.py" for name in prior]
    paths.extend(HERE.glob("r33_*.py"))
    paths.extend((ROOT / "tests").glob("test_r34*.py"))
    for path in HERE.glob("r34_*.py"):
        if re.search(r"\bmps[^\s\"']*\.csv", path.read_text(), re.I):
            raise ValueError(f"excluded input referenced in {path.name}")
        paths.append(path)
    return {str(p.relative_to(ROOT)): digest(p) for p in sorted(paths)}


def inputs():
    """Hash only named IS inputs. No traversal of the external or journal directories."""
    R.check_costs()
    N._check_config()
    r33 = R.verify_lock()
    if digest(R.OUT / "preflight/causality.json") != r33["causality"]:
        raise ValueError("R33 anchor drift")
    native = {p.name: digest(p) for p in N.source_paths()}
    r29 = json.loads(R29.read_bytes())["manifest"]
    if native != r29["native_sources"]:
        raise ValueError("R29 IS gold source drift")
    r31 = json.loads((R31 / "joint_registration.json").read_bytes())["source"]
    for pins, names in (
        (
            r29["sources"],
            (
                "harvest_r29_native.py",
                "harvest_r29_replay.py",
                "harvest_r29_fast.py",
                "harvest_r29_scoring.py",
            ),
        ),
        (r31, ("r30_engine.py", "r31_account.py", "r31_joint.py")),
    ):
        for name in names:
            if digest(HERE / name) != pins[name]:
                raise ValueError(f"frozen source drift: {name}")
    prior = json.loads((R31 / "views.json").read_bytes())
    joint = {k: digest(R31 / k) for k in ("inputs-is/events.npy", "inputs-is/offsets.json")}
    if any(prior[k] != v for k, v in joint.items()):
        raise ValueError("R31 IS Joint input drift")
    joint["h1_is"] = json.loads((R31 / "registration.json").read_bytes())["manifest"]["inputs"][
        "XAUUSD"
    ]
    return {
        "is_gold": native,
        "r31": joint,
        "costs": {name: digest(KIT / name) for name in COSTS},
        "external": {name: digest(DATA / name) for name in EXTERNAL},
        "prior": {
            str(p.relative_to(ROOT)): digest(p)
            for p in (
                R29,
                R31 / "views.json",
                R31 / "registration.json",
                R31 / "joint_registration.json",
                R.LOCK,
            )
        },
    }


def manifest():
    from . import r34_fms as fms
    from . import r34_joint as joint

    if len(set(fms.configs())) != 144 or E.EVENT_DRAWS != 9999 or fms.DRAWS != 1000:
        raise ValueError("incomplete R34 design")
    files = inputs()
    structure = clock()
    # A failed clock is a terminal, reproducible result of the check. Freeze it too.
    return {
        "study": "weekly-harvest-r34-20261220",
        "scope": "IS 2015-2020 only",
        "registration": "LOCKED",
        "status": "READY_FOR_IS" if structure["passed"] else "NO_RESULT",
        "structural_check": structure,
        "preregister_sha256": digest(DOC),
        "sources": sources(),
        "inputs": files,
        "environment": dict(
            python=sys.version.split()[0],
            numpy=np.__version__,
            pandas=pd.__version__,
            numba=numba.__version__,
            pyarrow=pyarrow.__version__,
        ),
        "design": {
            "family": ["G5", "P1", "P2", "union"],
            "p_strict": 0.0125,
            "event_draws": E.EVENT_DRAWS,
            "event_seeds": E.SEEDS,
            "series": "all inclusive circular shifts 26..n-26 weekly, 130..n-130 daily",
            "fms_configs": len(fms.configs()),
            "scales": list(J.S.SCALES),
            "costs": list(R.COSTS),
            "mults": list(R.MULTS),
            "rng": "PCG64",
            "k1_each": fms.DRAWS,
            "k1_sign_seed": fms.SIGN_SEED,
            "k1_rank": 990,
            "joint_seeds": list(joint.SEEDS),
        },
        "live_promotion": "BLOCKED",
        "cost_status": "COST_INCONCLUSIVE",
    }


def encode(payload):
    return (json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def create():
    """Publish a complete lock atomically. No force, replacement, version or seed switch."""
    import os
    from tempfile import NamedTemporaryFile

    if LOCK.exists() or (OUT / "evaluation").exists():
        raise FileExistsError("R34 already locked or evaluation exists")
    payload = manifest()
    OUT.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=OUT) as tmp:
        tmp.write(encode(payload))
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, LOCK)
    return payload


def verify():
    if not LOCK.is_file() or LOCK.is_symlink():
        raise ValueError("missing or invalid R34 lock")
    sealed = LOCK.read_bytes()
    current = manifest()
    if sealed != encode(current):
        raise ValueError("R34 lock drift: prereg, source, input, design, clock or environment")
    return current
