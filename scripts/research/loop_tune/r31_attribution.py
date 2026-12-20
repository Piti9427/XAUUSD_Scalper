"""Post-replay attribution of original 5751 entries to first observed blockers.

The native ledger is used only after the account has made every decision.
An excluded native result describes a historical contribution. Changing a rule
also changes the account path, so these sums do not estimate a rule's effect.
"""

from collections import defaultdict
from math import fsum, isclose

import numpy as np
import pandas as pd

from .r31_account import CODES, REASONS


def _key(event):
    return int(event["t"]), int(event["side"])


def _amounts(rows):
    values = [r["native_net"] for r in rows]
    gains = [x for x in values if x > 0]
    losses = [x for x in values if x < 0]
    return dict(
        original_trades=len(values),
        positive_trades=len(gains),
        negative_trades=len(losses),
        flat_trades=len(values) - len(gains) - len(losses),
        native_positive=fsum(gains),
        native_negative=fsum(losses),
        native_net=fsum(values),
    )


def _validate(anchor, stack, ids, codes, tiers, reasons):
    if (
        anchor.ndim != 1
        or np.any(anchor["sym"] != 2)
        or not np.isfinite(anchor["net"]).all()
        or len({_key(r) for r in anchor}) != len(anchor)
        or stack.ndim != 2
        or len(stack) != 3
    ):
        raise ValueError("invalid native ledger or tier stack")
    n = stack.shape[1]
    if (
        any(a.shape != (n,) or a.dtype.kind not in "iu" for a in (codes, tiers, reasons))
        or np.any((tiers < 0) | (tiers >= 3))
        or np.any((reasons < 0) | (reasons >= len(REASONS)))
        or not np.array_equal(np.asarray(CODES)[reasons], codes)
        or ids.dtype.kind not in "iu"
        or not np.array_equal(np.flatnonzero(codes == 0), ids)
    ):
        raise ValueError("inconsistent decision trace")
    gold = stack[0]["sym"] == 2
    if (
        np.any(tiers[gold] != 0)
        or not np.isin(stack[0]["sym"], [0, 1, 2]).all()
        or any(np.any(stack[k] != stack[0][k]) for k in ("t", "side", "sym"))
    ):
        raise ValueError("inconsistent event identities")


def attribute(anchor, stack, ids, codes, tiers, reasons):
    """Return a reconciled summary, grouped missed entries and all native entry rows.

    Amounts are signed USD with no display rounding. Positive and negative trades
    refer to native trade net, independently of the weekly profit threshold.
    """
    _validate(anchor, stack, ids, codes, tiers, reasons)
    signals = {}
    for j in np.flatnonzero(stack[0]["sym"] == 2):
        key = _key(stack[0, j])
        if key in signals:
            raise ValueError("ambiguous strict gold signal")
        signals[key] = REASONS[int(reasons[j])]
    selected = stack[tiers[ids], ids]
    if not np.isfinite(selected["net"]).all():
        raise ValueError("nonfinite selected net")
    chosen = {_key(r): float(r["net"]) for r in selected[selected["sym"] == 2]}
    extras = chosen.keys() - {_key(r) for r in anchor}
    entries = []
    blocked = defaultdict(list)
    for r in anchor:
        key = _key(r)
        t, side = key
        native = float(r["net"])
        actual = chosen.get(key, 0.0)
        row = dict(
            entry_ns=t,
            entry_utc=pd.Timestamp(t, unit="ns", tz="UTC").isoformat(),
            side=side,
            reason=signals.get(key, "no_strict_signal"),
            native_net=native,
            selected_net=actual,
            net_delta=actual - native,
        )
        entries.append(row)
        if key not in chosen:
            blocked[row["reason"]].append(row)
    by_rule = []
    for reason, group in sorted(blocked.items()):
        totals = _amounts(group)
        by_rule.append(dict(reason=reason, **totals, net_delta=-totals["native_net"]))
    retained = [r for r in entries if r["reason"] == "chosen"]
    native_net = fsum(anchor["net"])
    joint_net = fsum(selected["net"])
    summary = dict(
        signals=len(signals),
        original=len(anchor),
        retained=len(retained),
        missing=len(entries) - len(retained),
        extra=len(extras),
        native_net=native_net,
        retained_native=fsum(r["native_net"] for r in retained),
        kept_delta=fsum(r["net_delta"] for r in retained),
        extra_usd=fsum(chosen[k] for k in extras),
        foregone_net=fsum(r["native_net"] for r in by_rule),
        foregone_positive=fsum(r["native_positive"] for r in by_rule),
        foregone_negative=fsum(r["native_negative"] for r in by_rule),
        gold_usd=fsum(chosen.values()),
        fx_usd=fsum(selected["net"][selected["sym"] != 2]),
        joint_net=joint_net,
        net_delta=joint_net - native_net,
    )
    bridge = (
        summary["kept_delta"] + summary["extra_usd"] - summary["foregone_net"] + summary["fx_usd"]
    )
    if summary["missing"] != sum(r["original_trades"] for r in by_rule) or not isclose(
        bridge, summary["net_delta"], abs_tol=1e-8, rel_tol=0
    ):
        raise ValueError("gold attribution does not reconcile")
    return summary, by_rule, entries


def matched(before, after):
    """Cross first blockers for the same native entries, including unchanged labels.

    net_delta is the change in realized contribution from these native identities.
    New gold entries and FX are reported separately in each path's summary.
    """
    indices = []
    for summary, _, entries in (before, after):
        index = {(r["entry_ns"], r["side"]): r for r in entries}
        if len(index) != len(entries) or len(index) != summary["original"]:
            raise ValueError("duplicate or missing native entries")
        indices.append(index)
    left, right = indices
    if left.keys() != right.keys():
        raise ValueError("different native identities")
    groups = defaultdict(list)
    for key, a in left.items():
        b = right[key]
        if a["native_net"] != b["native_net"]:
            raise ValueError("different native ledger")
        groups[a["reason"], b["reason"]].append(
            dict(native_net=a["native_net"], net_delta=b["selected_net"] - a["selected_net"])
        )
    return [
        dict(
            before_reason=a,
            after_reason=b,
            **_amounts(rows),
            net_delta=fsum(r["net_delta"] for r in rows),
        )
        for (a, b), rows in sorted(groups.items())
    ]
