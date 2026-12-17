"""Account simulation under the pinned Exness scenario. Research fills only."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .cost_policy import COST_POLICY, CostScenario, Policy, swap_usd
from .signals import Intent


@dataclass
class SimResult:
    trades: list[dict] = field(default_factory=list)
    max_dd_usd: float = 0.0
    max_dd_pct_start: float = 0.0
    longest_flat_days: float = 0.0
    ending_equity: float = COST_POLICY.start_equity
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None


def size_position(equity: float, stop_distance: float, policy: Policy = COST_POLICY):
    """Floor to the lot step. Never round up through the risk cap or the minimum lot."""
    if policy != COST_POLICY:
        raise ValueError("cost policy pin mismatch")
    if equity <= 0 or stop_distance <= 0:
        return None
    # Stop fill pays extra slippage, so the cap is sized on that worse distance.
    risk_usd = equity * policy.risk_cap
    raw_oz = risk_usd / (stop_distance + policy.slippage_stop_or_time)
    raw_lots = raw_oz / policy.contract_oz
    steps = math.floor((raw_lots / policy.lot_step) + 1e-12)
    lots = steps * policy.lot_step
    if lots + 1e-12 < policy.lot_min:
        return None
    oz = lots * policy.contract_oz
    worse = stop_distance + policy.slippage_stop_or_time
    if oz * worse > risk_usd + 1e-6:
        return None
    return lots, oz


def _longest_flat(trades: list[dict], start: pd.Timestamp, end: pd.Timestamp) -> float:
    cursor = start
    best = 0.0
    for trade in trades:
        gap = (trade["entry_time"] - cursor).total_seconds() / 86400.0
        best = max(best, gap)
        cursor = trade["exit_time"]
    best = max(best, (end - cursor).total_seconds() / 86400.0)
    return best


def simulate(
    m1: pd.DataFrame,
    intents: list[Intent],
    scenario: CostScenario,
    window_start: pd.Timestamp,
    window_end: pd.Timestamp,
    policy: Policy = COST_POLICY,
) -> SimResult:
    """One open position. Window starts flat at 400 USD and liquidates at the end."""
    if policy != COST_POLICY:
        raise ValueError("cost policy pin mismatch")
    if m1.index.tz is None or window_start.tzinfo is None or window_end.tzinfo is None:
        raise ValueError("M1 index and window bounds must be UTC")
    idx = m1.index
    start_i = int(idx.searchsorted(window_start))
    end_i = int(idx.searchsorted(window_end, side="left")) - 1
    if start_i >= len(idx) or end_i < start_i:
        raise ValueError("window has no M1 bars")
    window_last = idx[end_i]
    pending = [
        item
        for item in sorted(intents, key=lambda item: (item.available_time, item.spec_name))
        if window_start <= item.available_time <= window_last
    ]
    opens = m1.open.to_numpy(float)
    highs = m1.high.to_numpy(float)
    lows = m1.low.to_numpy(float)
    closes = m1.close.to_numpy(float)
    half = scenario.half_spread
    balance = policy.start_equity
    peak = balance
    max_dd = 0.0
    day = None
    day_start = balance
    day_losses = 0
    day_halted = False
    cooldown_until = window_start
    post_loss_until = window_start
    busy_until = window_start - pd.Timedelta(minutes=1)
    prev_mark = balance
    trades: list[dict] = []

    def note(equity: float) -> None:
        nonlocal peak, max_dd
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)

    def locate(stamp: pd.Timestamp):
        pos = int(idx.searchsorted(stamp))
        if pos < len(idx) and idx[pos] == stamp and start_i <= pos <= end_i:
            return pos
        return None

    def finish(pos, exit_price, reason, direction, entry, oz, lots, stop, target, swap, entry_i):
        nonlocal \
            balance, \
            day_losses, \
            day_halted, \
            cooldown_until, \
            post_loss_until, \
            prev_mark, \
            busy_until
        if direction == 1:
            gross = (exit_price - entry) * oz
        else:
            gross = (entry - exit_price) * oz
        net = gross + swap
        if policy.commission:
            raise ValueError("commission must stay pinned at 0")
        balance += net
        note(balance)
        exit_time = idx[pos]
        trades.append(
            {
                "entry_time": idx[entry_i],
                "exit_time": exit_time,
                "direction": direction,
                "entry": entry,
                "exit": exit_price,
                "stop": stop,
                "target": target,
                "oz": oz,
                "lots": lots,
                "gross": gross,
                "swap": swap,
                "net": net,
                "reason": reason,
            }
        )
        prev_mark = balance
        busy_until = exit_time
        cooldown_until = exit_time + policy.cooldown
        # A daily-stop flat ends the UTC day even when the trade is still green vs entry.
        if reason == "DAILY_STOP":
            day_halted = True
        if net < 0:
            day_losses += 1
            post_loss_until = exit_time + policy.post_loss_wait
            if balance <= day_start * (1.0 - policy.daily_stop):
                day_halted = True
        return

    for intent in pending:
        entry_i = locate(intent.available_time)
        if entry_i is None:
            continue
        entry_time = idx[entry_i]
        if entry_time <= busy_until or entry_time < cooldown_until or entry_time < post_loss_until:
            continue
        if day != entry_time.date():
            day = entry_time.date()
            day_start = prev_mark
            day_losses = 0
            day_halted = False
        if day_halted or day_losses >= policy.max_losses_per_utc_day:
            continue
        sized = size_position(balance, intent.stop_distance, policy)
        if sized is None:
            continue
        lots, oz = sized
        mid_open = opens[entry_i]
        if intent.direction == 1:
            entry = mid_open + half + policy.slippage_entry
            stop = entry - intent.stop_distance
            target = entry + intent.stop_distance * intent.reward_risk
        elif intent.direction == -1:
            entry = mid_open - half - policy.slippage_entry
            stop = entry + intent.stop_distance
            target = entry - intent.stop_distance * intent.reward_risk
        else:
            continue
        swap = 0.0
        last_swap_date = entry_time.date()
        closed = False
        for pos in range(entry_i, end_i + 1):
            ts = idx[pos]
            if ts.date() != day:
                day = ts.date()
                day_start = prev_mark
                day_losses = 0
                day_halted = False
            crossed = (ts.date() - last_swap_date).days
            if crossed > 0:
                swap += swap_usd(oz, crossed, intent.direction, scenario, policy)
                last_swap_date = ts.date()
            bid_open = opens[pos] - half
            ask_open = opens[pos] + half
            bid_high = highs[pos] - half
            ask_high = highs[pos] + half
            bid_low = lows[pos] - half
            ask_low = lows[pos] + half
            bid_close = closes[pos] - half
            ask_close = closes[pos] + half
            mark_open = bid_open if intent.direction == 1 else ask_open
            if intent.direction == 1:
                equity_open = balance + (mark_open - entry) * oz + swap
            else:
                equity_open = balance + (entry - mark_open) * oz + swap
            if equity_open <= day_start * (1.0 - policy.daily_stop):
                slip = policy.slippage_stop_or_time
                price = mark_open - slip if intent.direction == 1 else mark_open + slip
                finish(
                    pos,
                    price,
                    "DAILY_STOP",
                    intent.direction,
                    entry,
                    oz,
                    lots,
                    stop,
                    target,
                    swap,
                    entry_i,
                )
                closed = True
                break
            if intent.direction == 1:
                gap_stop = bid_open <= stop
                gap_tp = bid_open >= target
                hit_stop = bid_low <= stop
                hit_tp = bid_high >= target
                if gap_stop and gap_tp:
                    price = bid_open - policy.slippage_stop_or_time
                    reason = "SL_GAP"
                elif gap_tp:
                    price, reason = target, "TP_OPEN"
                elif gap_stop:
                    price = bid_open - policy.slippage_stop_or_time
                    reason = "SL_GAP"
                elif hit_stop:
                    price = stop - policy.slippage_stop_or_time
                    reason = "SL"
                elif hit_tp:
                    price, reason = target, "TP"
                else:
                    price = None
            else:
                gap_stop = ask_open >= stop
                gap_tp = ask_open <= target
                hit_stop = ask_high >= stop
                hit_tp = ask_low <= target
                if gap_stop and gap_tp:
                    price = ask_open + policy.slippage_stop_or_time
                    reason = "SL_GAP"
                elif gap_tp:
                    price, reason = target, "TP_OPEN"
                elif gap_stop:
                    price = ask_open + policy.slippage_stop_or_time
                    reason = "SL_GAP"
                elif hit_stop:
                    price = stop + policy.slippage_stop_or_time
                    reason = "SL"
                elif hit_tp:
                    price, reason = target, "TP"
                else:
                    price = None
            if price is not None:
                finish(
                    pos,
                    price,
                    reason,
                    intent.direction,
                    entry,
                    oz,
                    lots,
                    stop,
                    target,
                    swap,
                    entry_i,
                )
                closed = True
                break
            if intent.direction == 1:
                prev_mark = balance + (bid_close - entry) * oz + swap
            else:
                prev_mark = balance + (entry - ask_close) * oz + swap
            note(prev_mark)
        if not closed:
            last = end_i
            slip = policy.slippage_stop_or_time
            if intent.direction == 1:
                price = (closes[last] - half) - slip
            else:
                price = (closes[last] + half) + slip
            crossed = (idx[last].date() - last_swap_date).days
            if crossed > 0:
                swap += swap_usd(oz, crossed, intent.direction, scenario, policy)
            finish(
                last,
                price,
                "END_OF_WINDOW",
                intent.direction,
                entry,
                oz,
                lots,
                stop,
                target,
                swap,
                entry_i,
            )
    result = SimResult(
        trades=trades,
        max_dd_usd=max_dd,
        max_dd_pct_start=(max_dd / policy.start_equity) * 100.0,
        longest_flat_days=_longest_flat(trades, window_start, window_end),
        ending_equity=balance,
        start=window_start,
        end=window_end,
    )
    return result
