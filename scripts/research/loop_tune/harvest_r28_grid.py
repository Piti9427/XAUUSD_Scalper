"""Full R28 IS grid. Coverage is descriptive and never controls an order."""

from collections import defaultdict
from itertools import product, chain
import math

from . import harvest_r28_signals as signals
from .harvest_r21 import week
from .harvest_r28_replay import Replay
from .run_harvest_r22 import COSTS, SPLIT_BLOCK
from .run_harvest_r25 import evidence
from .run_harvest_r26 import FX, risk
from .weekly_challengers import split_bounds

SCALES = signals.SCALES
RULES = ("off", *signals.RULES)
SCHEDULES = tuple(c for c in product(RULES, repeat=3) if any(r != "off" for r in c))
GRID = tuple((*c, p, pace) for c, p, pace in product(SCHEDULES, signals.PROFILES, risk.PACES))
CHOICE = (*signals.SESSIONS, "profile", "pace")


def collect(frames, lo, hi, scale):
    """All local-session directions before entry quote, cost and portfolio checks."""
    groups = {(session, rule): [] for session in signals.SESSIONS for rule in RULES}
    for sym, frame in frames.items():
        f = signals.features(frame, scale)
        valid = (f.index >= lo) & (f.index < hi) & f.session.ne("")
        for rule in signals.RULES:
            rows = f.loc[valid & f[rule].ne(0), ["session", rule, "atr"]]
            for t, session, side, atr in rows.itertuples(name=None):
                if not (side in (-1, 1) and math.isfinite(atr) and atr > 0):
                    raise ValueError("invalid session order")
                groups[session, rule].append((t.value, sym, int(side), float(atr)))
    return groups


def observed(frames, lo, hi):
    return {
        s: set(f.index[(f.index >= lo) & (f.index < hi)].as_unit("ns").asi8)
        for s, f in frames.items()
    }


def parts(groups, schedule):
    return [groups[k] for k in zip(signals.SESSIONS, schedule, strict=True)]


def coverage(groups, available, scale):
    weeks = {k: {s: set() for s in available} for k in groups}
    for k, rows in groups.items():
        for t, s, _, _ in rows:
            if t in available[s]:
                weeks[k][s].add(week(t))
    result = []
    for schedule in SCHEDULES:
        sessions = parts(weeks, schedule)
        by_pair = {s: set.union(*(x[s] for x in sessions)) for s in available}
        priced = len(set.union(*(by_pair[s] for s in FX)))
        result.append(
            dict(
                zip(signals.SESSIONS, schedule),
                scale=scale,
                priced_weeks=priced,
                all_signal_weeks=len(set.union(*by_pair.values())),
                **{s: len(w) for s, w in by_pair.items()},
            )
        )
    return result


def opportunity_summary(groups, available, schedule):
    counts = {}
    weeks = {}
    for s, opens in available.items():
        times = [t for t, sym, _, _ in chain.from_iterable(parts(groups, schedule)) if sym == s]
        actual = [t for t in times if t in opens]
        weeks[s] = {week(t) for t in actual}
        counts[s] = dict(
            signals=len(times),
            exact_opens=len(actual),
            weeks=len(weeks[s]),
            priced=s in FX,
            hours=len(opens),
        )
    return counts, dict(
        priced_weeks=len(set.union(*(weeks[s] for s in FX))),
        all_signal_weeks=len(set.union(*weeks.values())),
    )


def distances(groups, profile, scale):
    stop, target = signals.PROFILES[profile]
    return {
        k: [(t, s, d, stop * scale * atr, target * scale * atr) for t, s, d, atr in rows if s in FX]
        for k, rows in groups.items()
    }


def merge(groups, schedule):
    return sorted(chain.from_iterable(parts(groups, schedule)))


def stream(frames, lo, hi, scale, choice):
    groups = collect({s: frames[s] for s in FX}, lo, hi, scale)
    return merge(distances(groups, choice[3], scale), choice[:3])


def sweep(args):
    """Isolated cache per scale, distance profile and cost view. No audit prices here."""
    groups, scale, tapes, costs = args
    lo, hi = split_bounds("is")
    records = []
    for profile in signals.PROFILES:
        priced = distances(groups, profile, scale)
        engines = {name: Replay(tapes, costs, sc) for name, sc in COSTS.items()}
        for schedule in SCHEDULES:
            orders = merge(priced, schedule)
            for pace, case in product(risk.PACES, COSTS):
                trades, skips = engines[case].replay(orders, pace)
                if len(trades) + sum(skips.values()) != len(orders):
                    raise ValueError("unaccounted session order")
                ledger = [t for _, t in trades]
                row = dict(
                    zip(signals.SESSIONS, schedule),
                    profile=profile,
                    pace=pace,
                    split="is",
                    book="FX",
                    case=case,
                    scale=scale,
                    **evidence(ledger, lo, hi),
                    early=sum(t.net for t in ledger if t.exit_ns < SPLIT_BLOCK),
                    recent=sum(t.net for t in ledger if t.exit_ns >= SPLIT_BLOCK),
                    **{s: sum(t.net for t in ledger if t.symbol == s) for s in FX},
                )
                records.append(row)
    return records


def rank(rows):
    batches = defaultdict(dict)
    for row in rows:
        cfg = tuple(row[k] for k in CHOICE)
        cell = row["case"], row["scale"]
        if (
            row["split"] != "is"
            or row["book"] != "FX"
            or cell in batches[cfg]
            or any(
                not math.isfinite(row[k])
                for k in (
                    "net",
                    "dd_pct",
                    "loss_weeks",
                    "pos_pct",
                    "late",
                    "charged",
                    "early",
                    "recent",
                    *FX,
                )
            )
            or not math.isclose(row["early"] + row["recent"], row["net"], abs_tol=1e-8)
            or not math.isclose(sum(row[k] for k in FX), row["net"], abs_tol=1e-8)
        ):
            raise ValueError("invalid IS evidence")
        batches[cfg][cell] = row
    expected = set(product(COSTS, SCALES))
    if set(batches) != set(GRID) or any(set(cells) != expected for cells in batches.values()):
        raise ValueError("incomplete IS grid")
    ranking = []
    for cfg, cells in batches.items():
        centers = [cells[c, 1] for c in COSTS]
        active = sum(k != "off" for k in cfg[:3])
        both = all(cells["stress", 1][k] > 0 for k in ("early", "recent"))
        positive = all(r["net"] > 0 for r in centers)
        stable = all(cells["base", s]["net"] > 0 for s in SCALES)
        safe = all(r["dd_pct"] <= 15 and not (r["charged"] or r["late"]) for r in centers)
        passes = both and positive and stable and safe
        freq = min(r["pos_pct"] for r in centers)
        worst = max(r["dd_pct"] for r in centers)
        losses = max(r["loss_weeks"] for r in centers)
        stress_scales = sum(cells["stress", s]["net"] > 0 for s in SCALES)
        breadth = sum(all(r[s] > 0 for r in centers) for s in FX)
        key = (
            active < 2,
            not passes,
            not both,
            not positive,
            not stable,
            not safe,
            -freq,
            worst,
            losses,
            -stress_scales,
            -breadth,
            *cfg,
        )
        ranking.append(
            dict(
                zip(CHOICE, cfg),
                active=active,
                both_blocks=both,
                positive=positive,
                stable=stable,
                safe=safe,
                is_economic=passes,
                min_positive_pct=freq,
                worst_dd=worst,
                losses=losses,
                stress_scales=stress_scales,
                pairs=breadth,
                key=key,
            )
        )
    return sorted(ranking, key=lambda r: r["key"])
