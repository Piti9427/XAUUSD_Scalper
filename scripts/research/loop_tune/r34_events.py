"""R34 A1 event clock, calendar diagnostics and shared date placebos (IS only)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .harvest_r29_native import BAR, DAY, HI, LO, MINUTE

NY = "America/New_York"
LONDON = "Europe/London"
KINDS = ("scheduled", "unscheduled", "minutes", "NFP", "CPI")
SEEDS = {name: 3407 + idx for idx, name in enumerate(KINDS, 1)}
EVENT_DRAWS = 9_999
ROOT = Path("data/research_cache/r34_external")


def utc_to_tape(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Map true instants to historical M1 labels, including COT publication times."""
    et = index.tz_convert(NY)
    utc = index.tz_convert("UTC").as_unit("ns")
    # Reproduce _read_minutes on ET wall time only for the first source era.
    shifted = et.tz_localize(None).tz_localize("UTC") + pd.Timedelta(hours=5)
    summer = shifted.tz_convert(LONDON).tz_localize(None) != shifted.tz_localize(None)
    legacy = shifted - pd.to_timedelta(summer.astype(int), unit="h")
    return utc.where(et.year >= 2019, legacy).as_unit("ns")


def _timestamps(index: pd.DatetimeIndex, step: int) -> np.ndarray:
    ns = index.tz_convert("UTC").as_unit("ns").asi8
    if (
        not len(ns)
        or ns[0] < LO
        or ns[-1] >= HI
        or (ns % step).any()
        or not index.is_monotonic_increasing
        or not index.is_unique
    ):
        raise ValueError("R34 requires ordered, unique IS tape timestamps")
    return ns


def structural_check(index: pd.DatetimeIndex) -> dict:
    """Check 17:00 ET break's 18:00 ET restart, without reading any prices.

    Detect pauses independently of the proposed clock. Use the largest late-day
    same-date gap per Mon–Thu with >=30 missing minutes. Friday closes for the
    weekend. A year with no observations cannot validate the clock.
    """
    ns = _timestamps(index, MINUTE)
    missing = np.diff(ns) // MINUTE - 1
    days = ns[1:] // DAY
    take = (
        (missing >= 30)
        & (days == ns[:-1] // DAY)
        & ((days + 3) % 7 < 4)
        & (ns[1:] % DAY >= 1200 * MINUTE)
    )
    resumes = {}
    for i in np.flatnonzero(take):
        day = days[i]
        if day not in resumes or missing[i] > missing[resumes[day]]:
            resumes[day] = i
    actual = ns[1:][list(resumes.values())]
    dates = pd.to_datetime(actual, unit="ns", utc=True).normalize().tz_localize(None)
    predicted = utc_to_tape((dates + pd.Timedelta(hours=18)).tz_localize(NY))
    offsets = (actual - predicted.asi8) // MINUTE
    years = {}
    for year in range(2015, 2021):
        diffs = offsets[dates.year == year]
        hits = int((diffs == 0).sum())
        years[str(year)] = dict(
            breaks=len(diffs),
            hits=hits,
            passed=bool(len(diffs) and 10 * hits >= 9 * len(diffs)),
            offset_minutes={str(k): v for k, v in sorted(Counter(diffs).items())},
        )
    return dict(passed=all(row["passed"] for row in years.values()), years=years)


@dataclass(frozen=True)
class Event:
    kind: str
    et: pd.Timestamp
    tape_ns: int
    UST2Y: float = np.nan
    MP1: float = np.nan
    ED4: float = np.nan


def load_events(root: Path = ROOT) -> tuple[Event, ...]:
    """Only the four IS input files. Assert coverage before excluding the Sunday action."""
    clean = root / "clean"
    surprises = ["UST2Y", "MP1", "ED4"]
    columns = ["date_time_et", *surprises]
    statements = pd.read_csv(
        clean / "usmpd_statements_2015_2020.csv", usecols=[*columns, "Unscheduled"]
    )
    statements["kind"] = statements.Unscheduled.map({0: "scheduled", 1: "unscheduled"})
    minutes = pd.read_csv(clean / "usmpd_minutes_2015_2020.csv", usecols=columns)
    minutes["kind"] = "minutes"
    fed = pd.concat([statements, minutes])
    if not np.isfinite(fed[surprises]).all().all() or (minutes.MP1 != 0).any():
        raise ValueError("invalid or changed USMPD surprises")

    bls = pd.read_csv(clean / "bls_calendar_2015_2020.csv")
    bls["kind"] = bls.release.map({"EmploymentSituation": "NFP", "CPI": "CPI"})
    bls["date_time_et"] = bls.release_date_et + " " + bls.release_time_et + ":00"
    frame = pd.concat([fed, bls], ignore_index=True)
    frame["et"] = pd.to_datetime(frame.date_time_et, format="%Y-%m-%d %H:%M:%S").dt.tz_localize(NY)
    frame["ordinal"] = frame.kind.map(SEEDS)
    frame.sort_values(["ordinal", "et"], inplace=True)
    frame["tape_ns"] = utc_to_tape(pd.DatetimeIndex(frame.et)).asi8
    if (
        Counter(frame.kind) != dict(zip(KINDS, (47, 7, 48, 72, 72)))
        or frame.duplicated(["kind", "et"]).any()
        or not frame.tape_ns.between(LO, HI, inclusive="left").all()
        or (frame.tape_ns % MINUTE != 0).any()
        or not (bls.release_time_et == "08:30").all()
    ):
        raise ValueError("R34 IS event set drift")

    calendar = pd.read_csv(root / "fomc_calendar_2015_2020.csv")
    days = calendar[(calendar.event == "statement") & (calendar.scheduled == 1)].date_et
    actual = frame[frame.kind == "scheduled"].et.dt.strftime("%Y-%m-%d %H:%M:%S")
    if sorted(days + " 14:00:00") != sorted(actual):
        raise ValueError("scheduled statements differ from Fed calendar")

    sunday = frame.et == pd.Timestamp("2020-03-15 17:00", tz=NY)
    if list(frame[sunday].kind) != ["unscheduled"]:
        raise ValueError("missing or ambiguous Sunday exclusion")
    return tuple(
        Event(r.kind, r.et, r.tape_ns, r.UST2Y, r.MP1, r.ED4) for r in frame[~sunday].itertuples()
    )


def _gold(m):
    ns = _timestamps(m.index, MINUTE)
    close = m.close.to_numpy(dtype=float)
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("invalid R34 M1 close")
    return ns, close


def _peak(ns, returns, t, radius):
    lo = np.searchsorted(ns, t - radius * MINUTE)
    hi = np.searchsorted(ns, t + radius * MINUTE, side="right")
    sample = returns[lo:hi]
    if not np.isfinite(sample).any():
        return None
    # Ties use the earliest M1 open, never the observation closest to the event.
    return int((ns[lo + np.nanargmax(sample)] - t) // MINUTE)


def alignment_qa(m: pd.DataFrame, events: tuple[Event, ...]) -> dict:
    """A1.3 price QA. A missing peak is a miss, never removed from the denominator."""
    ns, close = _gold(m)
    returns = np.r_[np.nan, np.abs(close[1:] / close[:-1] - 1)]
    returns[1:][np.diff(ns) != MINUTE] = np.nan
    strata = {f"{era}_{dst}": [] for era in ("2015-18", "2019-20") for dst in ("mismatch", "other")}
    rows = []
    for e in events:
        if e.kind not in ("scheduled", "NFP", "CPI"):
            continue
        era = "2015-18" if e.et.year < 2019 else "2019-20"
        dst = "mismatch" if e.et.dst() != e.et.tz_convert(LONDON).dst() else "other"
        key = f"{era}_{dst}"
        peak = _peak(ns, returns, e.tape_ns, 10)
        wide = _peak(ns, returns, e.tape_ns, 90)
        strata[key].append(peak)
        rows.append(
            dict(
                kind=e.kind,
                et=e.et.isoformat(),
                tape_ns=e.tape_ns,
                stratum=key,
                offset_10=peak,
                offset_90=wide,
            )
        )
    summary = {}
    for key, peaks in strata.items():
        hits = sum(p is not None and abs(p) <= 2 for p in peaks)
        # 80% requires all observations for n=1 or 2. Empty strata fail closed.
        summary[key] = dict(
            hits=hits, total=len(peaks), passed=bool(peaks and 5 * hits >= 4 * len(peaks))
        )
    return dict(
        passed=all(s["passed"] for s in summary.values()),
        strata=summary,
        events=rows,
        histogram_90=dict(Counter(str(r["offset_90"]) for r in rows)),
    )


def event_moves(m: pd.DataFrame, events: tuple[Event, ...]) -> list[dict]:
    """Diagnostic USD changes from T+20 to each FMS horizon. No gap filling."""
    ns, close = _gold(m)

    def price(at):
        # M1 is open-labelled. The close at t belongs to the bar stamped t-1.
        i = np.searchsorted(ns, at - MINUTE)
        return float(close[i]) if i < len(ns) and ns[i] == at - MINUTE else None

    rows = []
    for e in events:
        if e.kind not in ("scheduled", "unscheduled", "minutes"):
            continue
        end = e.tape_ns + 20 * MINUTE
        initial = price(end)
        signs = {v: int(np.sign(getattr(e, v))) for v in ("UST2Y", "MP1", "ED4")}
        changes = {}
        for h in (1, 4, 24):
            final = price(end + h * 60 * MINUTE)
            changes[f"{h}h"] = None if initial is None or final is None else final - initial
        rows.append(
            dict(
                kind=e.kind,
                et=e.et.isoformat(),
                window_end_ns=end,
                surprise_signs=signs,
                gold_change=changes,
            )
        )
    return rows


def _targets(events, bars):
    ns = _timestamps(bars.index, BAR)
    days, counts = np.unique(ns // DAY, return_counts=True)
    allowed = set(days[counts >= 40]) - {e.tape_ns // DAY for e in events}
    weeks = np.r_[-8:0, 1:9]
    wall = pd.DatetimeIndex([e.et for e in events]).tz_localize(None)
    # Re-localize after shifting wall dates. Adding 7*24h to aware events
    # directly would move their local hour when crossing a DST transition.
    shifted = wall.repeat(len(weeks)) + pd.to_timedelta(np.tile(weeks * 7, len(wall)), unit="D")
    targets = utc_to_tape(shifted.tz_localize(NY)).asi8.reshape(len(events), len(weeks))
    return [
        {j: (int(t // DAY), int(t)) for j, t in enumerate(row) if t // DAY in allowed}
        for row in targets
    ]


def _proposals(seed):
    """One continuous PCG64 stream per kind, ascending week offsets with zero omitted."""
    rng = np.random.Generator(np.random.PCG64(seed))
    while True:
        yield from rng.integers(16, size=8192).tolist()


def shuffle_dates(events: tuple[Event, ...], bars: pd.DataFrame) -> np.ndarray:
    """A1.6 shared matrix [draw, event]. FMS uses its first 1,000 rows."""
    options = _targets(events, bars)
    streams = {kind: _proposals(seed) for kind, seed in SEEDS.items()}
    ordered = sorted(range(len(events)), key=lambda i: (SEEDS[events[i].kind], events[i].et))
    matrix = np.empty((EVENT_DRAWS, len(events)), dtype=np.int64)
    for row in matrix:
        used = set()
        for i in ordered:
            candidates = options[i]
            if not any(day not in used for day, _ in candidates.values()):
                row[i] = events[i].tape_ns
                continue
            stream = streams[events[i].kind]
            while True:
                target = candidates.get(next(stream))
                if target is not None and target[0] not in used:
                    day, row[i] = target
                    used.add(day)
                    break
    return matrix


def _indices(events):
    kinds = np.array([e.kind for e in events])
    return (
        kinds == "scheduled",
        np.isin(kinds, ("NFP", "CPI")),
        np.isin(kinds, ("scheduled", "NFP")),
    )


def _window(decisions, releases):
    """At least one T in [decision-60, decision+30], inclusive at both ends."""
    times = np.sort(releases)
    return np.searchsorted(times, decisions + 30 * MINUTE, side="right") > np.searchsorted(
        times, decisions - 60 * MINUTE
    )


def _masks(indices, decisions, times):
    fed, bls, whole = indices
    g1, g2 = _window(decisions, times[fed]), _window(decisions, times[bls])
    return dict(G1=g1, G2=g2, G3=g1 | g2, G4=np.isin(decisions // DAY, times[whole] // DAY))


def event_masks(events, decision_ns, times=None) -> dict[str, np.ndarray]:
    """Diagnostic-only gates. Unscheduled actions and minutes never block 5751."""
    if times is None:
        times = [e.tape_ns for e in events]
    return _masks(
        _indices(events), np.asarray(decision_ns, dtype=np.int64), np.asarray(times, dtype=np.int64)
    )


def event_placebos(events, decision_ns, draws):
    if draws.shape != (EVENT_DRAWS, len(events)):
        raise ValueError("expected one complete A1.6 date matrix")
    indices = _indices(events)
    decisions = np.asarray(decision_ns, dtype=np.int64)
    for times in draws:
        yield _masks(indices, decisions, times)


def event_windows(events, candidate_ns, accepted_ns) -> list[dict]:
    """Count control decisions, including repeated windows, for reporting only."""
    decisions = {"candidates": np.asarray(candidate_ns), "trades": np.asarray(accepted_ns)}
    rows = []
    for e in events:
        if e.kind not in ("scheduled", "NFP", "CPI"):
            continue
        window = {key: int(_window(d, [e.tape_ns]).sum()) for key, d in decisions.items()}
        day = None
        if e.kind != "CPI":
            day = {key: int((d // DAY == e.tape_ns // DAY).sum()) for key, d in decisions.items()}
        rows.append(
            dict(kind=e.kind, et=e.et.isoformat(), tape_ns=e.tape_ns, window=window, whole_day=day)
        )
    return rows
