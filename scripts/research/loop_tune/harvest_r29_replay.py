"""Scalar IS reference. Outcome fields are isolated from eligibility and released on settlement."""

import math
from hashlib import blake2b
from itertools import groupby
from operator import itemgetter

import numpy as np
import pandas as pd

from .harvest_r21 import DAY, HOUR, week
from .harvest_r22 import fill
from .harvest_r29_scoring import allowance, minimum, quality, training
from .weekly_challengers import true_range, wilder, STRESS

# Fixed width for immutable memory maps. No timestamps stored as floats.
DTYPE = np.dtype(
    [(k, "i8") for k in ("t", "decision", "ex", "known", "tie")]
    + [(k, "f8") for k in ("stretch", "load", "est", "risk", "net", "swap")]
    + [(k, "i1") for k in ("sym", "side", "bucket", "invalid", "late", "guard", "session", "why")],
    align=True,
)
YEAR = np.array([pd.Timestamp(y, 1, 1, tz="UTC").value for y in range(2015, 2022)], dtype=np.int64)
SYMS = ("EURUSD", "USDJPY", "5751")
WHY = (
    "session",
    "no_open",
    "friction",
    "cap",
    "SL_GAP",
    "TP_GAP",
    "LATE_TIME",
    "SL",
    "TP",
    "TIME",
    "END_MARK",
    "sl",
    "tp",
    "time_stop_24h",
    "other",
)
SKIPS = (
    "chosen",
    "warmup",
    "session",
    "no_open",
    "friction",
    "cap",
    "busy",
    "brake",
    "pace",
    "native",
    "filter",
    "outranked",
)
WHY_CODES = {k: i for i, k in enumerate(WHY)}


def event(
    t,
    decision,
    ex,
    known,
    key,
    v,
    friction,
    sl,
    est,
    risk,
    net,
    swap,
    sym,
    side,
    invalid,
    late,
    guard,
    session,
    reason,
):
    if v is None or not 0 < v < math.inf:
        v = 1.0
        invalid = 1
    load = friction / (friction + sl)
    tie = int.from_bytes(blake2b(str(key).encode(), digest_size=8).digest(), "big") >> 1
    if not invalid and (
        not (0 < risk < math.inf and 0 < est < math.inf)
        or not math.isfinite(net)
        or not decision <= t <= ex <= known
    ):
        raise ValueError("invalid event")
    return (
        t,
        decision,
        ex,
        known,
        tie,
        min(1.0, abs(math.log2(v))),
        load,
        est,
        risk,
        net,
        swap,
        sym,
        side,
        2 * int(v >= 1) + int(load >= 0.1),
        invalid,
        late,
        guard,
        session,
        WHY_CODES.get(reason, 14),
    )


def fx_events(orders, tapes, costs, scenario, cache=None):
    """R22 fixed size. SL bounds the pre-deadline adverse mark below the daily stop."""
    records = []
    for o in orders:
        t, s, d, sl, tp, session, rule, v, price = o
        c = costs[s]
        if not c.verified:
            raise ValueError("unverified FX")
        key = o[:5]
        r = cache.get(key) if cache is not None else None
        if r is None:
            # Independent price geometry only. Enforce actual balance and risk at admission.
            r = fill("A", t, d, sl, tp, tapes[s], c, scenario, 1e8, 1e7)
            if cache is not None:
                cache[key] = r
        f = c.spread * scenario.spread_mult + 2 * c.slippage * scenario.slip_mult
        entry = (
            price
            + (c.spread * scenario.spread_mult if d == 1 else 0)
            + d * c.slippage * scenario.slip_mult
        )
        estimate = (
            (sl + f)
            * c.lot_min
            * c.usd_per_price(min(entry, entry - d * (sl + c.slippage * scenario.slip_mult)))
        )
        if isinstance(r, str):
            ex, risk, net, swap, late, why, invalid = t, 0.0, 0.0, 0.0, False, r, SKIPS.index(r)
        else:
            if r.reason == "DAILY":
                raise ValueError("cash-dependent FX fill")
            ex, risk, net, swap, late, why, invalid = (
                r.exit_ns,
                r.risk,
                r.net,
                r.swap,
                r.late_flat,
                r.reason,
                0,
            )
        records.append(
            event(
                t,
                t,
                ex,
                ex,
                (key, session, rule),
                v,
                f,
                sl,
                estimate,
                risk,
                net,
                swap,
                SYMS.index(s),
                d,
                invalid,
                late,
                False,
                ("tokyo", "london", "new_york").index(session),
                why,
            )
        )
    return np.array(records, dtype=DTYPE)


def gold_events(gold, h1, scenario):
    tr = true_range(h1)
    ratio = (wilder(tr, 14) / wilder(tr, 56)).to_numpy()
    ends = h1.index.as_unit("ns").asi8 + HOUR
    f = 0.24 * scenario.spread_mult + 2 * 0.10 * scenario.slip_mult
    rows = []
    for g in gold:
        i = ends.searchsorted(g.decision_ns - HOUR // 4, side="right") - 1
        risk = (g.sl + f) * g.mult
        net = g.net - (0.22 + 0.30 * abs(g.swap) if scenario == STRESS else 0.0)
        rows.append(
            event(
                g.entry_ns,
                g.decision_ns,
                g.exit_ns,
                g.known_ns,
                (g.entry_ns, "5751", g.side, g.leg),
                ratio[i] if i >= 0 else None,
                f,
                g.sl,
                risk,
                risk,
                net,
                g.swap * scenario.swap_mult,
                2,
                g.side,
                0,
                False,
                g.leg == "A" or g.side == 1,
                3,
                g.reason,
            )
        )
    return np.array(rows, dtype=DTYPE)


def merge(*sources):
    raw = np.concatenate(sources)
    return raw[np.lexsort((raw["tie"], raw["t"]))]


def reference(rows, mode, filt, policy, D, weekly):
    """Independent scalar path. Update history only from known exits before each annual cut."""
    cash = peak = fx = high = 400.0
    halted = used = last_loss = busy = -1
    losses = {}
    profit = {}
    selected = []
    reasons = np.zeros(len(rows), np.int8)
    observed = []
    if mode == 1:
        observed = [
            (r["ex"], r["known"], r["bucket"], r["net"], r["risk"])
            for r in rows
            if not r["invalid"] and r["risk"] <= 40.0
        ]
    fitted = None
    pending = None
    for t, cluster in groupby(range(len(rows)), key=lambda i: rows[i]["t"]):
        indices = list(cluster)
        if pending is not None and pending["known"] < t:
            r = pending
            cash += r["net"]
            peak = max(peak, cash)
            if r["sym"] != 2:
                fx += r["net"]
                high = max(high, fx)
            wk = week(r["ex"])
            profit[wk] = profit.get(wk, 0.0) + r["net"]
            if r["net"] < 0:
                losses[wk] = losses.get(wk, 0) + 1
                last_loss = r["ex"]
                halted = last_loss // DAY
            if mode == 2:
                observed.append((r["ex"], r["known"], r["bucket"], r["net"], r["risk"]))
            busy = r["ex"] + HOUR // 2
            pending = None
        year = int(YEAR.searchsorted(t, side="right")) - 1
        if year != fitted:
            shift = training(observed, YEAR[year]) if mode and year >= 2 else (0.0,) * 4
            fitted = year
        wk = week(t)
        slot = wk if weekly else t // DAY
        pnl = profit.get(wk, 0.0)
        valid = []
        for i in indices:
            r = rows[i]
            gold = r["sym"] == 2
            decision = r["decision"]
            if pending is not None or t < busy or decision < busy:
                code = 6
            elif t // DAY == halted or losses.get(wk, 0) >= 2 or pnl >= 15:
                code = 7
            elif (not gold and used == slot) or (pnl > 0.005 and (not gold or policy == 0)):
                code = 8
            elif gold and (
                decision // DAY == halted or (r["guard"] and decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r["invalid"]:
                code = r["invalid"]
            else:
                room = allowance(cash, peak, cash if gold else fx, peak if gold else high, D)
                if r["risk"] > room or room <= 0:
                    code = 5
                else:
                    q = quality(r["stretch"], r["load"], r["est"], room, shift[r["bucket"]])
                    if q < minimum(filt, r["stretch"], 1.0 - cash / peak, pnl):
                        code = 10
                    else:
                        valid.append((-q, r["risk"] / room, r["tie"], i))
                        code = 11
            reasons[i] = code
        if valid:
            i = min(valid)[-1]
            reasons[i] = 0
            selected.append(i)
            pending = rows[i]
            if pending["sym"] != 2:
                used = slot
    return selected, reasons


def oracle_metrics(rows):
    cash = peak = 400.0
    max_dd = 0.0
    totals = {}
    for r in sorted(rows, key=itemgetter("ex")):
        cash += r["net"]
        peak = max(peak, cash)
        max_dd = max(max_dd, 1.0 - cash / peak)
        w = week(r["ex"])
        totals[w] = totals.get(w, 0.0) + r["net"]
    return dict(
        net=sum(rows["net"]),
        dd_pct=100.0 * max_dd,
        wins=sum(x > 0.005 for x in totals.values()),
        losses=sum(x < -0.005 for x in totals.values()),
    )
