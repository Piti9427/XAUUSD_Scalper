"""R34 v3 timestamp-only audit of the registered event and FMS decision clocks."""

from bisect import bisect_right
from collections import Counter
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import r34_events as E
from . import r34_fms as FMS
from .r34v2_clock import index_digest

NEW_YORK = ZoneInfo("America/New_York")
LONDON = ZoneInfo("Europe/London")
COUNTS = {"scheduled": 47, "unscheduled": 6, "minutes": 48, "NFP": 72, "CPI": 72}
FOMC = {"scheduled", "unscheduled", "minutes"}
PRICE = {"scheduled", "NFP", "CPI"}
YEARS = range(2015, 2021)


def _reference(et):
    """True UTC plus excess US daylight saving on legacy release dates only."""
    instant = et.to_pydatetime().astimezone(timezone.utc)
    if et.year < 2019:
        instant += instant.astimezone(NEW_YORK).dst() - instant.astimezone(LONDON).dst()
    return pd.Timestamp(instant).value


def _slot(closes, end):
    """Eligible M15 close by time alone. A banned first close has no replacement."""
    i = bisect_right(closes, end)
    if i == len(closes) or closes[i] > end + 30 * E.MINUTE:
        return -1
    close = pd.Timestamp(closes[i], unit="ns", tz="UTC")
    if close.weekday() >= 5 or close.hour >= 21 or (close.weekday() == 4 and close.hour >= 18):
        return -1
    return i


def _validate(events, index):
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "UTC":
        raise ValueError("expected UTC M1 labels")
    ns = E._timestamps(index, E.MINUTE)
    if Counter(e.kind for e in events) != COUNTS or len({(e.kind, e.et) for e in events}) != 245:
        raise ValueError("changed R34 release denominator")
    for e in events:
        if (
            str(e.et.tz) != "America/New_York"
            or e.et.year not in YEARS
            or e.et.value % E.MINUTE
            or e.tape_ns % E.MINUTE
            or not E.LO <= e.tape_ns < E.HI
        ):
            raise ValueError("invalid R34 release label")
    # A missing minute is a coverage observation. An absent year or truncated
    # source cannot support an audit. The runner also compares the v2 digest.
    for year in YEARS:
        times = [_reference(e.et) for e in events if e.et.year == year]
        lo, hi = ns.searchsorted([pd.Timestamp(y, 1, 1, tz="UTC").value for y in (year, year + 1)])
        if not times or lo == hi or ns[lo] > min(times) or ns[hi - 1] < max(times) + 20 * E.MINUTE:
            raise ValueError(f"M1 labels do not span {year} releases")
    return ns


def _summary(rows):
    counts = {key: sum(int(row[key]) for row in rows) for key in rows[0]}
    passed = not (counts["mapping_errors"] or counts["end_errors"] or counts["slot_errors"])
    return dict(events=len(rows), passed=passed, **counts)


def audit(events, index: pd.DatetimeIndex) -> dict:
    """Check every pinned event without reading market values or surprises."""
    events = tuple(events)
    ns = _validate(events, index)
    # Every non-empty M15 bucket is observed, including partial bars. Supply
    # synthetic positive ATR solely to isolate the time predicates in _slots.
    opens = np.unique(ns // E.BAR) * E.BAR
    closes = opens + E.BAR
    tape = FMS.Market(ns, np.empty((0, 4)), opens, np.ones(len(opens)))
    fomc = [i for i, e in enumerate(events) if e.kind in FOMC]
    if FMS._fomc_indices(events) != fomc:
        raise ValueError("changed FMS event selection")
    slots = FMS._slots(tape, np.array([events[i].tape_ns for i in fomc], dtype=np.int64))
    actual = dict(zip(fomc, slots, strict=True))
    years = {str(y): [] for y in YEARS}
    eras = {"2015-18": [], "2019-20": []}
    strata = {f"{era}_{dst}": [] for era in eras for dst in ("mismatch", "other")}
    rows = []
    for i, e in enumerate(events):
        t = _reference(e.et)
        end = _reference(e.et + timedelta(minutes=20))
        expected = _slot(closes, end) if i in actual else -1
        # A valid ±10 pair has consecutive observations and a *right* endpoint
        # in [T−10,T+10], including the pair (T−11,T−10].
        lo, hi = ns.searchsorted([t - 11 * E.MINUTE, t + 11 * E.MINUTE])
        nearby = ns[lo:hi]
        missing_t = t not in nearby
        missing_prev = t - E.MINUTE not in nearby
        row = dict(
            mapping_errors=e.tape_ns != t,
            end_errors=e.tape_ns + 20 * E.MINUTE != end,
            slot_checks=i in actual,
            slot_errors=i in actual and actual[i] != expected,
            slots_available=expected >= 0,
            missing_t=missing_t,
            missing_t_minus_1=missing_prev,
            missing_t_pair=missing_t or missing_prev,
            missing_pair_10=not (np.diff(nearby) == E.MINUTE).any(),
        )
        rows.append(row)
        years[str(e.et.year)].append(row)
        era = "2015-18" if e.et.year < 2019 else "2019-20"
        eras[era].append(row)
        dt = e.et.to_pydatetime()
        dst = "mismatch" if dt.dst() != dt.astimezone(LONDON).dst() else "other"
        strata[f"{era}_{dst}"].append(row)
    if not all(strata.values()):
        raise ValueError("missing DST stratum")
    total = _summary(rows)
    invariants = dict(
        exact_event_mapping=total["mapping_errors"] == 0,
        exact_window_end=total["end_errors"] == 0,
        exact_fms_slots=total["slot_checks"] == 101 and total["slot_errors"] == 0,
    )
    return dict(
        passed=all(invariants.values()),
        index_sha256=index_digest(index),
        invariants=invariants,
        total=total,
        years={key: _summary(group) for key, group in years.items()},
        eras={key: _summary(group) for key, group in eras.items()},
        strata={key: _summary(group) for key, group in strata.items()},
        price=_summary([row for row, e in zip(rows, events) if e.kind in PRICE]),
        fomc=_summary([rows[i] for i in fomc]),
    )
