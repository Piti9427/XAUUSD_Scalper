"""R34 v3. Measure release-window concentration without treating it as a time reference."""

from collections import Counter
from hashlib import sha256

import numpy as np

from . import harvest_r29_native as N
from . import r34_events as E


def bins(offsets):
    """Disjoint bins. Pre-release peaks remain hits under the original rule."""
    x = np.asarray([np.nan if t is None else t for t in offsets])
    return dict(
        missing=int(np.isnan(x).sum()),
        early=int((x < -2).sum()),
        before=int(((x >= -2) & (x < 0)).sum()),
        on_time=int((x == 0).sum()),
        after=int(((x > 0) & (x <= 2)).sum()),
        late=int((x > 2).sum()),
    )


def _peaks(m, times):
    """Evaluate each distinct timestamp once. Preserve repeated assignments and missing peaks."""
    ns, close = E._gold(m)
    changes = np.r_[np.nan, np.abs(close[1:] / close[:-1] - 1)]
    changes[1:][np.diff(ns) != E.MINUTE] = np.nan
    unique, inverse = np.unique(times, return_inverse=True)
    offsets = np.asarray([E._peak(ns, changes, int(t), 10) for t in unique], dtype=float)
    positions = ns.searchsorted(unique)
    present = (positions < len(ns)) & (ns[positions.clip(max=len(ns) - 1)] == unique)
    moves = np.full(len(unique), np.nan)
    moves[present] = changes[positions[present]]
    lookup = inverse.reshape(times.shape)
    return offsets[lookup], moves[lookup]


def immediate(moves, observed, fallback):
    """Within-event midrank of the absolute return on the bar labelled T."""
    actual, other = moves[0], moves[1:]
    valid = ~fallback & np.isfinite(other)
    n = valid.sum(axis=0)
    lower = ((other < actual) & valid).sum(axis=0)
    ties = ((other == actual) & valid).sum(axis=0)
    available = np.isfinite(actual)
    ranks = np.full(len(actual), np.nan)
    np.divide(lower + 0.5 * ties, n, out=ranks, where=available & (n > 0))

    def describe(mask):
        values = ranks[mask & np.isfinite(ranks)]
        return dict(
            events=int(mask.sum()),
            missing_t_pair=int((mask & ~available).sum()),
            no_reference=int((mask & available & (n == 0)).sum()),
            ranked=len(values),
            median_rank=float(np.median(values)) if len(values) else None,
        )

    hit = np.abs(observed) <= 2
    return dict(all=describe(np.ones_like(hit)), hit=describe(hit), miss=describe(~hit))


def _summary(peaks, moves, fallback):
    observed, controls = peaks[0], peaks[1:]
    hits = int((np.abs(observed) <= 2).sum())
    counts = (np.abs(controls) <= 2).sum(axis=1)
    return {
        "events": len(observed),
        "hits": hits,
        "bins": bins(observed),
        "immediate": immediate(moves, observed, fallback),
        "date_reference": {
            "draws": len(counts),
            "at_least": int((counts >= hits).sum()),
            "median_hits": float(np.median(counts)),
            "max_hits": int(counts.max()),
            "missing_peaks": int(np.isnan(controls).sum()),
            "fallback_events": int(fallback.sum()),
            "hit_histogram": {str(k): v for k, v in sorted(Counter(counts).items())},
        },
    }


def measure(m, events, previous, draws):
    """The decision is the frozen four-stratum rule. Draw statistics never select."""
    qa = E.alignment_qa(m, events)
    if qa != previous:
        raise ValueError("price alignment differs from pinned v2 evidence")
    selected = [i for i, e in enumerate(events) if e.kind in ("scheduled", "NFP", "CPI")]
    keys = qa["events"]
    actual = np.asarray([events[i].tape_ns for i in selected], dtype=np.int64)
    times = np.vstack([actual, draws[:, selected]])
    peaks, moves = _peaks(m, times)
    expected = np.asarray([row["offset_10"] for row in keys], dtype=float)
    if not np.array_equal(peaks[0], expected, equal_nan=True):
        raise ValueError("cached price offsets differ from the direct calculation")
    fallback = times[1:] == actual
    groups = {"all": _summary(peaks, moves, fallback)}
    for field in ("kind", "stratum"):
        labels = np.array([row[field] for row in keys])
        for value in np.unique(labels):
            # Each draw is paired to the original event, even when a target spans DST.
            mask = labels == value
            groups[str(value)] = _summary(peaks[:, mask], moves[:, mask], fallback[:, mask])
    for key, cell in qa["strata"].items():
        row = groups[key]
        if (row["hits"], row["events"]) != (cell["hits"], cell["total"]):
            raise ValueError("stratum reconciliation failed")
    return {
        "passed": qa["passed"],
        "strata": qa["strata"],
        "groups": groups,
        "histogram_90": qa["histogram_90"],
        "draws_sha256": sha256(draws.tobytes()).hexdigest(),
    }


def audit(m, events, previous):
    draws = E.shuffle_dates(events, N._bars(m))
    if draws.shape != (9999, len(events)):
        raise ValueError("incomplete A1.6 date reference")
    return measure(m, events, previous, draws)
