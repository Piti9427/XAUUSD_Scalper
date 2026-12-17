"""Reuse the Market-Data-Lab pin. Missing metadata is a pin failure, not a free pass."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.research.data import REVISION

SOURCE_REVISION = REVISION
HEADER = b"timestamp,open,high,low,close"


def month_count(year: int) -> int:
    if year < 2010 or year > 2026:
        raise ValueError(f"pinned source does not cover {year}")
    return 8 if year == 2026 else 12


def expected_names(years) -> list[str]:
    names = []
    for year in years:
        for month in range(1, month_count(year) + 1):
            for side in ("bid", "ask"):
                names.append(f"xauusd_{side}_m1_{year}_{month:02}.csv")
    return names


def verify_source_file(csv_path: Path, revision: str = SOURCE_REVISION) -> dict:
    if revision != SOURCE_REVISION:
        raise ValueError("refusing a source revision other than the pinned Market-Data-Lab commit")
    csv_path = Path(csv_path)
    meta_path = csv_path.with_suffix(".source.json")
    if not csv_path.is_file() or not meta_path.is_file():
        raise FileNotFoundError(f"missing pinned source or metadata: {csv_path.name}")
    raw = csv_path.read_bytes()
    if not raw.startswith(HEADER):
        raise ValueError(f"unexpected source schema: {csv_path.name}")
    meta = json.loads(meta_path.read_text())
    digest = hashlib.sha256(raw).hexdigest()
    if meta.get("sha256") != digest or meta.get("file") != csv_path.name:
        raise ValueError(f"source hash mismatch: {csv_path.name}")
    if SOURCE_REVISION not in str(meta.get("url", "")):
        raise ValueError(f"source pin mismatch: {csv_path.name}")
    return meta


def inspect_cache(cache: Path, years) -> dict:
    cache = Path(cache)
    names = expected_names(years)
    missing = [name for name in names if not (cache / name).is_file()]
    if missing:
        return {"status": "DATA_ABSENT", "missing": missing, "source_revision": SOURCE_REVISION}
    for name in names:
        verify_source_file(cache / name)
    return {"status": "READY", "files": len(names), "source_revision": SOURCE_REVISION}
