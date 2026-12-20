"""R34 v2. Validate recorded session restarts without changing any tape or event label."""

from collections import Counter
from hashlib import sha256
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

from . import r34_events as E
from . import r34_lock as V1

SWITCH = "2018-12-16"
GAP = re.compile(rb"Gap of \d+s found between (\d{14}) and (\d{14})\.")


def match_report(csv, report):
    """Check both time endpoints against adjacent M1 labels, independently of DST."""
    endpoints = GAP.findall(report)
    if not endpoints or report.count(b"Gap of ") != len(endpoints):
        raise ValueError("missing or malformed provider gap report")
    pairs = {(a[:12], b[:12]): b[-6:].decode("ascii") for a, b in endpoints}
    if len(pairs) != len(endpoints):
        raise ValueError("ambiguous provider gap endpoints")
    unseen = set(pairs)
    previous = None
    for line in csv:
        current = line[:8] + line[9:13]
        unseen.discard((previous, current))
        previous = current
    if unseen:
        raise ValueError("provider gap endpoints do not bracket consecutive M1 labels")
    return {(a.decode("ascii"), b.decode("ascii")): t for (a, b), t in pairs.items()}


def _rate(hits, total):
    return {"hits": hits, "breaks": total, "passed": total > 0 and 10 * hits >= 9 * total}


def coverage(pairs, report):
    ends = Counter(report[pair] for pair in pairs if pair in report)
    result = _rate(sum(ends.values()), len(pairs))
    return dict(
        result,
        missing=len(pairs) - result["hits"],
        end_times=dict(sorted(ends.items())),
        report_pairs=len(report),
    )


def restarts(index):
    """Use the v1 denominator. Predict the feed's restart, never move a timestamp."""
    ns = E._timestamps(index, E.MINUTE)
    missing = np.diff(ns) // E.MINUTE - 1
    day = ns[1:] // E.DAY
    take = (
        (missing >= 30)
        & (day == ns[:-1] // E.DAY)
        & ((day + 3) % 7 < 4)
        & (ns[1:] % E.DAY >= 1200 * E.MINUTE)
    )
    longest = {}
    for i in np.flatnonzero(take):
        d = day[i]
        if d not in longest or missing[i] > missing[longest[d]]:
            longest[d] = i
    positions = np.asarray(list(longest.values()), dtype=np.int64)
    observed = ns[positions + 1]
    dates = pd.to_datetime(observed, unit="ns", utc=True).normalize().tz_localize(None)
    ny = (dates + pd.Timedelta(hours=18)).tz_localize(E.NY)
    expected = E.utc_to_tape(ny).asi8 + (dates < SWITCH).astype(np.int64) * E.MINUTE
    offsets = (observed - expected) // E.MINUTE
    mismatch = np.array([d.dst() != d.tz_convert(E.LONDON).dst() for d in ny], dtype=bool)
    years, pairs = {}, {}
    for y in range(2015, 2021):
        select = dates.year == y
        diffs = offsets[select]
        row = _rate(int((diffs == 0).sum()), len(diffs))
        for key, subset in (("mismatch", mismatch), ("other", ~mismatch)):
            sample = offsets[select & subset]
            row[key] = _rate(int((sample == 0).sum()), len(sample))
            row["passed"] &= row[key]["passed"]
        row["offset_minutes"] = {str(k): v for k, v in sorted(Counter(diffs).items())}
        years[str(y)] = row
        if y <= 2018:
            # Invert the frozen tape mapping using London wall time minus five hours.
            def labels(values):
                wall = pd.to_datetime(values, unit="ns", utc=True).tz_convert(E.LONDON)
                return (wall.tz_localize(None) - pd.Timedelta(hours=5)).strftime("%Y%m%d%H%M")

            pairs[str(y)] = list(
                zip(labels(ns[positions[select]]), labels(observed[select]), strict=True)
            )
    return years, pairs


def index_digest(index):
    return sha256(index.as_unit("ns").asi8.astype("<i8", copy=False).tobytes()).hexdigest()


def evidence(original):
    """Reproduce v1 offsets, then check v2 against archive metadata and observed M1 opens."""
    parts, reports = [], {}
    for y, path in enumerate(V1.N.source_paths()[1:], 2015):
        if y <= 2018:
            name = f"DAT_ASCII_XAUUSD_M1_{y}"
            with ZipFile(path) as z:
                with z.open(name + ".csv") as f:
                    reports[str(y)] = match_report(f, z.read(name + ".txt"))
                with z.open(name + ".csv") as f:
                    parts.append(V1._stamps(f))
        else:
            parts.append(V1._stamps(path))
    idx = parts[0].append(parts[1:]).unique().sort_values()
    if E.structural_check(idx) != original:
        raise ValueError("v1 structural evidence changed")
    years, pairs = restarts(idx)
    for year, row in years.items():
        if row["breaks"] != original["years"][year]["breaks"]:
            raise ValueError("changed v1 break denominator")
        if year in reports:
            row["provider"] = coverage(pairs[year], reports[year])
            row["passed"] &= row["provider"]["passed"]
    return {
        "years": years,
        "passed": all(row["passed"] for row in years.values()),
        "switch": SWITCH,
        "index_sha256": index_digest(idx),
    }
