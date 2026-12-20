"""Frozen R29 score and risk functions shared by the ledger and compiled replay."""

from math import tanh, isfinite
from numba.extending import register_jitable


@register_jitable
def allowance(balance, peak, sleeve, high, limit):
    d = 1 - balance / peak
    rate = max(0.01, 0.04 - 0.03 * d / 0.12)
    floor = (100 - limit) / 100
    return (
        max(
            0.0,
            min(
                min(0.10, rate) * min(balance, sleeve),
                balance - floor * peak,
                sleeve - floor * high,
            ),
        )
        / 1.25
    )


@register_jitable
def adjustment(count, total):
    return 0.0 if count < 20 else 10.0 * tanh(total / (count + 20.0))


@register_jitable
def minimum(mode, stretch, dd, weekly):
    if mode == 2:
        return 0.0
    if mode == 1:
        return 50.0
    return 50.0 + 10.0 * stretch + 10.0 * min(1.0, dd / 0.15) + 5.0 * (weekly > 0.005)


@register_jitable
def quality(stretch, load, estimate, room, shift):
    fixed = 100.0 * (1.0 - (stretch + load + min(1.0, estimate / room)) / 3.0)
    return min(100.0, max(0.0, fixed + shift))


def training(records, cut):
    totals = [0.0] * 4
    counts = [0] * 4
    for exit_ns, known, bucket, net, risk in records:
        if max(exit_ns, known) < cut and isfinite(risk) and risk > 0:
            counts[bucket] += 1
            totals[bucket] += net / risk
    return tuple(map(adjustment, counts, totals))
