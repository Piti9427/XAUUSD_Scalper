"""R34 Track A/V/P. Re-admit 5751 after exclusions. Never authorize a reserved read."""

from dataclasses import replace
from hashlib import sha256
from math import isclose

import numpy as np

from . import harvest_r29_native as N
from . import r33_fill as F
from . import r33_screen as R
from . import r34_series as S
from .r34_events import EVENT_DRAWS

CONTROLS = {"G5": "G6", "P1": "P1c", "P2": "P2c"}
DIAGNOSTICS = ("G1", "G2", "G3", "G4")
YEARS = tuple(range(2015, 2021))
ALPHA = 0.05 / 4


def _stress(g):
    return g.net - 0.22 - 0.30 * abs(g.swap)


def _totals(trades):
    # Real and placebo S must use identical reductions, including exact ties.
    return {"base": sum(g.net for g in trades), "stress": sum(_stress(g) for g in trades)}


def _year(g):
    return int(R.YEARS0.searchsorted(g.exit_ns, side="right")) - 1


def metrics(trades):
    """A1.2 uses >0.005 even though the R33 sleeve has a smaller tolerance."""
    result = {"trades": len(trades), "swap": sum(g.swap for g in trades)}
    for cost, net in _totals(trades).items():
        weekly = [0.0] * R.N_WEEKS
        yearly = [0.0] * len(YEARS)
        cash = peak = 400.0
        dd = 0.0
        for g in trades:
            if not N.LO <= g.decision_ns <= g.entry_ns <= g.exit_ns < N.HI:
                raise ValueError("invalid native trade timestamps")
            x = g.net if cost == "base" else _stress(g)
            weekly[(g.exit_ns // N.DAY + 3) // 7 - R.FIRST] += x
            yearly[_year(g)] += x
            cash += x
            peak = max(peak, cash)
            dd = max(dd, 1 - cash / peak)
        result[cost] = dict(
            net=net,
            dd_pct=100 * dd,
            weekly=weekly,
            yearly=yearly,
            worst_week=min(weekly),
            worst_week_index=int(np.argmin(weekly)),
            pos_weeks=sum(x > 0.005 for x in weekly),
            pos_years=sum(x > 0.005 for x in yearly),
        )
    return result


def native_parity(candidates):
    """Published R33 fill anchor and R31 original IS weeks/DD, unchanged."""
    trades = N.native_control(candidates)
    native = metrics(trades)
    expected = {"base": (347.24071428573086, 13.47), "stress": (295.26671428573087, 15.32)}
    if (
        len(candidates) != 199
        or len(trades) != 128
        or any(a.decision_ns > b.decision_ns for a, b in zip(candidates, candidates[1:]))
        or any(not np.isfinite([g.sl, g.net, g.swap]).all() for g in candidates)
    ):
        raise ValueError("legacy 5751 stream mismatch")
    for cost, (net, dd) in expected.items():
        book = native[cost]
        if (
            not isclose(book["net"], net, rel_tol=0, abs_tol=1e-9)
            or round(book["dd_pct"], 2) != dd
            or book["pos_weeks"] != 31
        ):
            raise ValueError(f"legacy 5751 {cost} parity mismatch")
    return trades, native


def _hard_candidates(candidates, m):
    """R33 native options, archived gaps, 1.5× spread/slippage. Reporting only."""
    f = N.features(N._bars(m), strict=False)
    a = np.array([g.leg == "A" for g in candidates])
    side = np.array([g.side for g in candidates])
    n = len(candidates)
    entry, exit_ns, known, reason, pnl, swap = F.path_many(
        np.array([g.decision_ns for g in candidates]),
        side,
        np.array([g.sl for g in candidates]),
        np.where(side == 1, 4.0, 3.0),
        np.where(a, 99.0, 0.75),
        np.where(a, 1.35, 2.0),
        (a & (side == -1)) | (~a & (side == 1)),
        ~a,
        np.full(n, 14 * N.DAY, np.int64),
        np.zeros(n, bool),
        True,
        m.index.as_unit("ns").asi8,
        m.to_numpy(float),
        f.index.as_unit("ns").asi8,
        f.atr.to_numpy(float),
        1.5 * F.SPREAD,
        1.5 * F.SLIP,
        F.SWAP_BUY,
    )
    if (
        (reason < 0).any()
        or (reason == 5).any()
        or not np.array_equal(entry, [g.entry_ns for g in candidates])
    ):
        raise ValueError("unresolved or missing strict-cost native path")
    return tuple(
        replace(
            g,
            exit_ns=int(exit_ns[i]),
            known_ns=int(known[i]),
            reason=F.REASONS[reason[i]],
            net=float((pnl[i] + swap[i]) * g.mult),
            swap=float(swap[i] * g.mult),
        )
        for i, g in enumerate(candidates)
    )


def admitted(candidates, mask):
    if mask.dtype != np.bool_ or mask.shape != (len(candidates),):
        raise ValueError("expected one boolean veto per candidate")
    return N.native_control(g for g, skip in zip(candidates, mask, strict=True) if not skip)


def _row(key, mask, candidates, hard, control, native):
    book = metrics(admitted(candidates, mask))
    removed = [g for g, skip in zip(candidates, mask, strict=True) if skip and g in control]
    delta = {c: book[c]["net"] - native[c]["net"] for c in R.COSTS}
    annual = {
        c: [x - y for x, y in zip(book[c]["yearly"], native[c]["yearly"], strict=True)]
        for c in R.COSTS
    }
    loyo = [min(sum(v[:i] + v[i + 1 :]) for v in annual.values()) for i in range(len(YEARS))]
    return dict(
        id=key,
        mask_sha256=sha256(mask.tobytes()).hexdigest(),
        removed_candidates=int(mask.sum()),
        removed_trades=len(removed),
        active_years=sorted({YEARS[_year(g)] for g in removed}),
        delta=delta,
        S=min(delta.values()),
        annual_delta=annual,
        loyo=loyo,
        hard=metrics(admitted(hard, mask)),
        status="DIAGNOSTIC",
        **book,
    )


def _placebo(row, scores):
    if not scores or not np.isfinite(scores).all():
        raise ValueError("missing or invalid placebo scores")
    n = sum(x >= row["S"] for x in scores)
    row.update(draws=len(scores), at_least=n, p=(1 + n) / (1 + len(scores)))


def qualify(row, native, control_score):
    """Only A1.7 gates and their sole union are eligible."""
    if row["id"] not in (*CONTROLS, "union"):
        raise ValueError("diagnostic cannot pass")
    years = len(row["active_years"])
    checks = dict(
        net=row["S"] > 0,
        weeks=all(row[c]["pos_weeks"] > native[c]["pos_weeks"] for c in R.COSTS),
        dd=all(row[c]["dd_pct"] <= min(native[c]["dd_pct"], 15) for c in R.COSTS),
        years=all(row[c]["pos_years"] >= native[c]["pos_years"] for c in R.COSTS),
        worst=all(row[c]["worst_week"] >= native[c]["worst_week"] for c in R.COSTS),
        consistency=years >= 4
        and min(row["loyo"]) > 0
        and all(min(v) >= 0 for v in row["annual_delta"].values()),
        testable=row["removed_trades"] >= 10 and years >= 3,
        significant=row["p"] < ALPHA,
        beats_control=row["S"] > control_score,
    )
    status = "PASS" if all(checks.values()) else "FAIL"
    row.update(
        checks=checks,
        control_S=control_score,
        status=status if checks["testable"] else "NOT_TESTABLE",
    )


def _correlation(m, series):
    days = np.unique(m.index.as_unit("ns").asi8 // N.DAY) * N.DAY
    x, y = [series[k].veto(days, np.ones(len(days))) for k in ("G5", "G6")]
    r = float(np.corrcoef(x, y)[0, 1]) if x.std() and y.std() else None
    return {"days": len(days), "correlation": r}


def _combine(passing, rows, native, masks, shifted, result, score):
    if not passing:
        return None
    if len(passing) == 1:
        return rows[passing[0]]
    union = result("union", np.logical_or.reduce([masks[k] for k in passing]))
    # Same j in every range, ending at the shortest (no component wraps).
    joint = zip(*(shifted[k] for k in passing))
    _placebo(union, [score(np.logical_or.reduce(draw)) for draw in joint])
    # A1.5 excludes controls from combinations. Beat every paired control.
    union["controls"] = [CONTROLS[k] for k in passing]
    qualify(union, native, max(rows[c]["S"] for c in union["controls"]))
    return union


def run(candidates, m, gvz, cot, treasury, event_masks, event_draws):
    """Compute only after the lock, clock, alignment and R33 fill checks pass."""
    trades, native = native_parity(candidates)
    hard = _hard_candidates(candidates, m)
    native["hard"] = metrics(N.native_control(hard))
    control = set(trades)
    decisions = np.array([g.decision_ns for g in candidates])
    sides = np.array([g.side for g in candidates])
    series = S.build(m, gvz, cot, treasury)
    if set(event_masks) != set(DIAGNOSTICS):
        raise ValueError("unexpected event diagnostics")
    masks = {k: s.veto(decisions, sides) for k, s in series.items()}
    masks.update(event_masks)

    def result(key, mask):
        return _row(key, mask, candidates, hard, control, native)

    def score(mask):
        totals = _totals(admitted(candidates, mask))
        return min(totals[c] - native[c]["net"] for c in R.COSTS)

    rows = {k: result(k, mask) for k, mask in masks.items()}
    shifted = {}
    for k, s in series.items():
        draws = [s.veto(decisions, sides, i) for i in s.shifts]
        _placebo(rows[k], [score(v) for v in draws])
        rows[k]["observations"] = len(s.values)
        if k in CONTROLS:
            shifted[k] = draws

    scores = {k: [] for k in DIAGNOSTICS}
    for draw in event_draws:
        if set(draw) != set(DIAGNOSTICS):
            raise ValueError("incomplete event placebo")
        for k in DIAGNOSTICS:
            scores[k].append(score(draw[k]))
    for k, draws in scores.items():
        if len(draws) != EVENT_DRAWS:
            raise ValueError("event placebo count drift")
        _placebo(rows[k], draws)

    for k, paired in CONTROLS.items():
        qualify(rows[k], native, rows[paired]["S"])
    passing = sorted(
        (k for k in CONTROLS if rows[k]["status"] == "PASS"),
        key=lambda k: (rows[k]["p"], -rows[k]["S"], k),
    )
    union = _combine(passing, rows, native, masks, shifted, result, score)
    return dict(
        native=native,
        rows=rows,
        passing=passing,
        union=union,
        years=YEARS,
        first_monday_day=R.FIRST * 7 - 3,
        g5_g6=_correlation(m, series),
    )
