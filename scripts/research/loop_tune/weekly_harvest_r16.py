"""Round-16 weekly harvest: challengers W1-W5 on the Round-15 fill, cost, and metric engine.

Research fills only. Nothing here sends orders, reads the live 5751 release, or edits a live
config. The best verdict is PROMOTE_TO_SHADOW; live promotion stays BLOCKED.

Round-15 variants (A0, P1, P2, P3, P8, V1-V5) replay on `weekly_harvest.run_harvest`, which
this module does not change. A Round-16 variant replays on the same event loop with the
additions below. With none of them in use the loop returns the Round-15 result exactly:
`as_r16` wraps a Round-15 variant so tests and the runner can hold it to that. Fills, costs,
swap, weeks, drawdowns, and metrics are the Round-15 functions themselves.

Additions, with one canonical parameter set on every symbol:

- Signal filters (`R16Sleeve.filters`) read the last D1 bar closed at or before the signal.
  `DriftQuality` (W2) keeps an F15 signal when the D1 EMA10 is on the trade side of EMA20
  (the rule already needs EMA20 against EMA50) and the signal H1 bar's body is at least 40% of
  its range. `RegimeRoute` (W4) keeps a signal by the D1 Kaufman efficiency ratio ER(20)
  against 0.25. `TurnOfWeekBlackout` (W3) drops swing entries from 24 h before the Friday
  21:00 UTC rollover until Monday 08:00 UTC.
- Intraday profit lock (W2): `R16Sleeve.trail_tf = "H1"` makes `ExitPlan.trail_atr` ratchet on
  H1 closes instead of H4 closes. The F15 plan arms at +1.0R: the stop moves to break-even on
  the next M1 bar and then to each H1 close minus 0.8 H1 ATR, never looser. Target, 8 h cap,
  and the 20:00 UTC flat are unchanged, so the sleeve still pays no swap.
- USD-factor budget (W3): net USD exposure of open research trades stays within one unit.
  Long USDJPY is +1; long EURUSD, GBPUSD, AUDUSD is -1; metals, indices, and energy are 0
  and never refused. Candidates at one instant are taken strongest first by the absolute
  20-day return over 60-day volatility, so symbol order decides nothing.
- Sizing overlay (W1): every trade risks the same USD at its stop, so lots are inverse to
  ATR. The budget is 1.5% of book capital (start equity x lot-policy multiplier) times a
  drawdown cushion 1 - drawdown / 25%, clipped to 0..1. Drawdown is measured against the
  capital that sizes the book: start equity under fixed min-lot, the running peak under
  compounding. Lots floor to the lot step, never go below the Exness minimum lot, and never
  exceed 8 ladder units. Under Comp_Step500_Cap8_DD12 the policy's own 12% throttle still
  applies before the overlay.
- Book guard (W5): weekly lock and brake at 3.75% of book capital. That is the verified G2
  15 USD lock on the 400 USD base; it follows the lot ladder under compounding and stays
  live in a fixed min-lot book whose equity has outgrown it. The 5751 anchor is exempt.

Every W primary runs on the ISPos7 universe with a `_Live4` twin, and each of the two has
its own ring of +/-20% one-lever neighbors on its own universe.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, fields, replace
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

from .weekly_challengers import (
    _EPOCH_WEEKDAY,
    ENTRY_MAX_DELAY_NS,
    MAX_RISK_PCT,
    NS_PER_DAY,
    NS_PER_HOUR,
    START_EQUITY,
    CostScenario,
    ExitPlan,
    Market,
    SymbolCost,
    _drawdowns,
    _floor_lots,
    _ns,
    adverse_swap,
    simulate_trade,
    week_key,
)
from .weekly_harvest import (
    CONTROL_TAGS,
    EARLIEST_ROLLOVER_UTC_H,
    F15_PLAN,
    F15_RULE,
    FIXED_MIN_LOT,
    G0,
    UNIVERSES,
    HarvestGuard,
    HarvestMarket,
    HarvestResult,
    HarvestSleeve,
    HarvestVariant,
    LotPolicy,
    SessionDriftRule,
    XsConfirm,
    _d1_ema,
    _marked_curve,
    _tag,
    build_harvest_variants,
    harvest_sleeves,
    last_closed,
    peak_drawdown_pct,
    run_harvest,
    variant_tables,
    xs_score,
)

RANK_COL = "rank_key"
TRAIL_TIMEFRAMES = ("H4", "H1")
# Hours from Monday 00:00 UTC to the earliest Friday rollover, when the trading week ends.
WEEK_CLOSE_H = 4 * 24 + EARLIEST_ROLLOVER_UTC_H
REFERENCE_ROLE = "reference"


# --------------------------------------------------------------------------------------
# Signal filters
# --------------------------------------------------------------------------------------


def efficiency_ratio(d1: pd.DataFrame, days: int) -> np.ndarray:
    """Kaufman ER per D1 row: |close - close[-days]| over the summed |daily change|."""
    close = d1.close
    path = close.diff().abs().rolling(days, min_periods=days).sum()
    net = (close - close.shift(days)).abs()
    return (net / path.where(path > 0)).to_numpy(float)


def body_ratio(bars: pd.DataFrame, rows: np.ndarray) -> np.ndarray:
    """|close - open| / (high - low) for the given bar rows; NaN on a zero-range bar."""
    span = (bars.high.to_numpy(float) - bars.low.to_numpy(float))[rows]
    body = np.abs(bars.close.to_numpy(float) - bars.open.to_numpy(float))[rows]
    return np.divide(body, span, out=np.full(len(rows), np.nan), where=span > 0)


def _cached(hm: HarvestMarket, key: tuple, build) -> np.ndarray:
    if key not in hm._cache:
        hm._cache[key] = build()
    return hm._cache[key]


def _at_signal(hm: HarvestMarket, values: np.ndarray, table: pd.DataFrame) -> np.ndarray:
    return last_closed(hm.d1.close_ns.to_numpy(np.int64), values, table.time_ns.to_numpy(np.int64))


@dataclass(frozen=True)
class DriftQuality:
    """W2: stacked D1 EMAs in the trade direction and a decisive signal bar."""

    ema_confirm: int = 10
    min_body: float = 0.40

    def __post_init__(self):
        if self.ema_confirm < 2 or not 0.0 < self.min_body <= 1.0:
            raise ValueError("invalid drift quality settings")

    def mask(self, hm: HarvestMarket, table: pd.DataFrame, rule) -> np.ndarray:
        if not isinstance(rule, SessionDriftRule) or self.ema_confirm >= rule.ema_fast:
            raise ValueError("drift quality needs a session rule with ema_confirm < ema_fast")
        lead = _at_signal(hm, _d1_ema(hm.d1, self.ema_confirm).to_numpy(float), table)
        fast = _at_signal(hm, _d1_ema(hm.d1, rule.ema_fast).to_numpy(float), table)
        stacked = np.where(table.direction.to_numpy() == 1, lead > fast, lead < fast)
        body = body_ratio(hm.h1, table.bar_i.to_numpy(np.int64))
        return stacked & (body >= self.min_body)


@dataclass(frozen=True)
class RegimeRoute:
    """W4: keep a signal when the D1 efficiency ratio is on this sleeve's side of `er_min`.

    `trend=True` keeps ER >= er_min and `trend=False` keeps ER < er_min. An unknown ER
    (warmup, or a flat path) keeps nothing.
    """

    er_days: int = 20
    er_min: float = 0.25
    trend: bool = True

    def __post_init__(self):
        if self.er_days < 2 or not 0.0 < self.er_min < 1.0:
            raise ValueError("invalid regime route settings")

    def mask(self, hm: HarvestMarket, table: pd.DataFrame, rule) -> np.ndarray:
        ratio = _cached(hm, ("er", self.er_days), lambda: efficiency_ratio(hm.d1, self.er_days))
        er = _at_signal(hm, ratio, table)
        return er >= self.er_min if self.trend else er < self.er_min


@dataclass(frozen=True)
class TurnOfWeekBlackout:
    """W3: no entry from `carry_h` hours before the weekly close until `reopen_h` into Monday.

    The weekly close is the Friday 21:00 UTC rollover; the week starts Monday 00:00 UTC.
    """

    carry_h: float = 24.0
    reopen_h: float = 8.0

    def __post_init__(self):
        if not (self.carry_h > 0 and 0 <= self.reopen_h < WEEK_CLOSE_H - self.carry_h):
            raise ValueError("blackout must leave part of the week open")

    def mask(self, hm: HarvestMarket, table: pd.DataFrame, rule) -> np.ndarray:
        t = table.time_ns.to_numpy(np.int64)
        weekday = (t // NS_PER_DAY + _EPOCH_WEEKDAY) % 7
        week_h = weekday * 24.0 + (t % NS_PER_DAY) / NS_PER_HOUR
        return (week_h >= self.reopen_h) & (week_h < WEEK_CLOSE_H - self.carry_h)


# --------------------------------------------------------------------------------------
# USD-factor budget, sizing overlay, book guard
# --------------------------------------------------------------------------------------


def usd_side(cost: SymbolCost) -> int:
    """USD exposure of a long: +1 with USD as base, -1 as quote, 0 outside USD FX."""
    if cost.bucket != "usd_fx":
        return 0
    symbol = cost.symbol.upper()
    if symbol.startswith("USD"):
        return 1
    return -1 if symbol.endswith("USD") else 0


@dataclass(frozen=True)
class UsdFactorBudget:
    """W3: |net USD units| of open research trades may not exceed `max_net`.

    A trade that offsets the open exposure is always allowed. Same-instant candidates are
    ordered by `rank_key`, the strongest vol-scaled D1 trend first.
    """

    max_net: int = 1
    rank_days: int = 20
    rank_vol_days: int = 60

    def __post_init__(self):
        if self.max_net < 1 or self.rank_days < 2 or self.rank_vol_days < 5:
            raise ValueError("invalid USD budget settings")

    def allows(self, open_units: int, units: int) -> bool:
        return units == 0 or abs(open_units + units) <= self.max_net

    def rank_key(self, hm: HarvestMarket, table: pd.DataFrame) -> np.ndarray:
        xs = XsConfirm(lookback_days=self.rank_days, vol_days=self.rank_vol_days)
        score = _cached(
            hm,
            ("rank", self.rank_days, self.rank_vol_days),
            lambda: xs_score(hm.d1, xs).to_numpy(float),
        )
        return -np.abs(np.nan_to_num(_at_signal(hm, score, table)))


@dataclass(frozen=True)
class KellyVolTarget:
    """W1: equal stop risk per trade, scaled by the drawdown cushion, floored at min lot."""

    risk_frac: float = 0.015
    dd_budget: float = 0.25
    max_units: float = 8.0

    def __post_init__(self):
        if not 0.0 < self.risk_frac <= MAX_RISK_PCT:
            raise ValueError("risk fraction must be positive and inside the 10% hard cap")
        if not 0.0 < self.dd_budget < 1.0 or self.max_units < 1:
            raise ValueError("invalid drawdown budget or unit cap")

    def scalar(self, balance: float, peak: float, base_equity: float, compounding: bool) -> float:
        """1.0 at an equity high, falling linearly to 0.0 at a `dd_budget` drawdown."""
        capital = peak if compounding else base_equity
        if not capital > 0:
            return 0.0
        drawdown = max(0.0, peak - balance) / capital
        return min(1.0, max(0.0, 1.0 - drawdown / self.dd_budget))

    def size(
        self,
        cost: SymbolCost,
        policy: LotPolicy,
        balance: float,
        peak: float,
        base_equity: float,
        risk_per_lot: float,
    ) -> tuple[float, float, str]:
        """(lots, cushion scalar, binding limit: "floor", "cap", or "")."""
        scalar = self.scalar(balance, peak, base_equity, policy.compounding)
        budget = self.risk_frac * base_equity * policy.multiplier(balance, peak) * scalar
        want = _floor_lots(budget / risk_per_lot, cost)
        cap = max(
            cost.lot_min, _floor_lots(self.max_units * policy.lots(cost, balance, peak), cost)
        )
        if want < cost.lot_min:
            return cost.lot_min, scalar, "floor"
        if want > cap:
            return cap, scalar, "cap"
        return want, scalar, ""


@dataclass(frozen=True)
class BookGuard(HarvestGuard):
    """W5: weekly lock and brake as fractions of book capital (start equity x multiplier)."""

    book_lock_pct: float | None = None
    book_brake_pct: float | None = None

    def __post_init__(self):
        super().__post_init__()
        for value in (self.book_lock_pct, self.book_brake_pct):
            if value is not None and not value > 0:
                raise ValueError("book guard thresholds must be positive")


def weekly_stop(
    guard: HarvestGuard, week_start_equity: float, week_pnl: float, book_capital: float
) -> str | None:
    """Skip reason when the week is locked or braked; Round-15 checks run first, in order."""
    if guard.weekly_lock_usd is not None and week_pnl >= guard.weekly_lock_usd:
        return "weekly_lock"
    if guard.weekly_lock_pct is not None and week_pnl >= guard.weekly_lock_pct * week_start_equity:
        return "weekly_lock"
    if (
        guard.weekly_brake_pct is not None
        and week_pnl <= -guard.weekly_brake_pct * week_start_equity
    ):
        return "weekly_brake"
    if isinstance(guard, BookGuard):
        if guard.book_lock_pct is not None and week_pnl >= guard.book_lock_pct * book_capital:
            return "weekly_lock"
        if guard.book_brake_pct is not None and week_pnl <= -guard.book_brake_pct * book_capital:
            return "weekly_brake"
    return None


# --------------------------------------------------------------------------------------
# Sleeves, variants, tables
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class R16Sleeve(HarvestSleeve):
    filters: tuple = ()
    trail_tf: str = "H4"

    def __post_init__(self):
        if self.trail_tf not in TRAIL_TIMEFRAMES:
            raise ValueError(f"trail timeframe must be one of {TRAIL_TIMEFRAMES}")


@dataclass(frozen=True)
class R16Variant(HarvestVariant):
    sizing: KellyVolTarget | None = None
    budget: UsdFactorBudget | None = None


def as_r16(variant: HarvestVariant) -> R16Variant:
    """The same variant routed through the Round-16 loop; results must not change."""
    if isinstance(variant, R16Variant):
        return variant
    return R16Variant(**{f.name: getattr(variant, f.name) for f in fields(HarvestVariant)})


def trail_view(hm: HarvestMarket, timeframe: str) -> Market:
    """Fill view of the same M1 bars whose trailing stop ratchets on `timeframe` closes."""
    if timeframe == "H4":
        return hm
    key = ("trail_view", timeframe)
    if key not in hm._cache:
        hm._cache[key] = Market(
            symbol=hm.symbol,
            times=hm.times,
            open=hm.open,
            high=hm.high,
            low=hm.low,
            close=hm.close,
            features=hm.h1,
        )
    return hm._cache[key]


def variant_tables_r16(
    variant: HarvestVariant,
    markets: Mapping[str, HarvestMarket],
    external: pd.DataFrame | None,
    panel_cache: dict | None = None,
) -> list[pd.DataFrame]:
    """Round-15 candidate tables, then each sleeve's filters and the budget's rank key."""
    budget = getattr(variant, "budget", None)
    out = []
    for sleeve, table in zip(
        variant.sleeves, variant_tables(variant, markets, external, panel_cache)
    ):
        if not sleeve.anchor:
            hm = markets[sleeve.symbol]
            for flt in getattr(sleeve, "filters", ()):
                table = table[flt.mask(hm, table, sleeve.rule)].reset_index(drop=True)
            if budget is not None:
                table = table.assign(**{RANK_COL: budget.rank_key(hm, table)})
        out.append(table)
    return out


# --------------------------------------------------------------------------------------
# Portfolio engine
# --------------------------------------------------------------------------------------


def run_harvest_r16(
    variant: HarvestVariant,
    markets: Mapping[str, HarvestMarket],
    costs: Mapping[str, SymbolCost],
    scen: CostScenario,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    external: pd.DataFrame | None = None,
    lot_policy: LotPolicy = FIXED_MIN_LOT,
    price_basis: str = "mid",
    split: str = "",
    start_equity: float = START_EQUITY,
    external_scale: float = 1.0,
    panel_cache: dict | None = None,
) -> HarvestResult:
    """Replay one variant over [start, end). Round-15 variants run on `run_harvest` itself."""
    if not isinstance(variant, R16Variant):
        return run_harvest(
            variant,
            markets,
            costs,
            scen,
            start,
            end,
            external=external,
            lot_policy=lot_policy,
            price_basis=price_basis,
            split=split,
            start_equity=start_equity,
            external_scale=external_scale,
            panel_cache=panel_cache,
        )
    start_ns, end_ns = _ns(start), _ns(end)
    guard, sizing, budget = variant.guard, variant.sizing, variant.budget
    tables = variant_tables_r16(variant, markets, external, panel_cache)
    cands: list[tuple[int, int, float, int, int]] = []
    end_index: dict[str, int] = {}
    for s_i, (sleeve, table) in enumerate(zip(variant.sleeves, tables)):
        times = (table.entry_ns if sleeve.anchor else table.time_ns).to_numpy(np.int64)
        if not sleeve.anchor and sleeve.symbol not in end_index:
            mkt = markets[sleeve.symbol]
            end_index[sleeve.symbol] = int(np.searchsorted(mkt.times, end_ns, side="left")) - 1
        rows = np.flatnonzero((times >= start_ns) & (times < end_ns))
        rank = table[RANK_COL].to_numpy(float) if RANK_COL in table.columns else None
        cands.extend(
            (int(times[r]), sleeve.priority, 0.0 if rank is None else float(rank[r]), s_i, int(r))
            for r in rows
        )
    cands.sort()

    balance = peak = start_equity
    heap: list[tuple[int, int, float]] = []
    seq = 0
    weeks: dict[int, list[float]] = {}
    events: list[tuple[int, float]] = []
    open_pos: list[tuple[int, int, int]] = []
    trades: list[dict] = []
    marks_ns: list[np.ndarray] = []
    marks_usd: list[np.ndarray] = []
    skips: dict[str, int] = {}
    flags: dict[str, int] = {"zero_swap_breach": 0, "risk_over_cap": 0, "session_trades": 0}
    if sizing is not None:
        flags.update(size_floor=0, size_cap=0)

    def skip(reason: str) -> None:
        skips[reason] = skips.get(reason, 0) + 1

    def apply_until(limit_ns: int) -> None:
        nonlocal balance, peak
        while heap and heap[0][0] < limit_ns:
            when, _, usd = heapq.heappop(heap)
            balance += usd
            peak = max(peak, balance)
            state = weeks.get(week_key(when))
            if state is not None:
                state[1] += usd

    def push(when: int, usd: float) -> None:
        nonlocal seq
        seq += 1
        heapq.heappush(heap, (when, seq, usd))
        events.append((when, usd))

    for when, _, _, s_i, row in cands:
        sleeve = variant.sleeves[s_i]
        table = tables[s_i]
        protected = sleeve.anchor and guard.protect_anchor
        open_pos = [p for p in open_pos if p[0] >= when]
        if not protected and any(p[1] == s_i for p in open_pos):
            skip("busy_sleeve")
            continue
        if not protected and guard.max_concurrent is not None:
            if len(open_pos) >= guard.max_concurrent:
                skip("concurrency")
                continue
        wk = week_key(when)
        apply_until((wk - 1) * NS_PER_DAY)
        state = weeks.setdefault(wk, [balance, 0.0])
        apply_until(when)
        if balance <= 0:
            skip("ruin")
            continue
        mult = lot_policy.multiplier(balance, peak)
        if not protected:
            reason = weekly_stop(guard, state[0], state[1], start_equity * mult)
            if reason is not None:
                skip(reason)
                continue
        if sleeve.anchor:
            exit_ns = min(int(table.exit_ns.iat[row]), end_ns - 1)
            scale = external_scale * (mult if lot_policy.scale_anchor else 1.0)
            net = float(table.net_usd.iat[row]) * scale
            push(exit_ns, net)
            open_pos.append((exit_ns, s_i, 0))
            trades.append(
                {
                    "sleeve": sleeve.name,
                    "family": sleeve.family,
                    "symbol": sleeve.symbol,
                    "direction": int(table.direction.iat[row]) if "direction" in table else 0,
                    "entry_time": pd.Timestamp(when, tz="UTC"),
                    "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                    "lot_mult": scale,
                    "net_usd": net,
                    "reason": "EXTERNAL",
                }
            )
            continue
        symbol = sleeve.symbol
        mkt = markets[symbol]
        cost = costs[symbol]
        end_i = end_index[symbol]
        entry_i = int(np.searchsorted(mkt.times, when, side="left"))
        if entry_i > end_i or mkt.times[entry_i] - when > ENTRY_MAX_DELAY_NS:
            skip("no_entry_bar")
            continue
        entry_ns = int(mkt.times[entry_i])
        direction = int(table.direction.iat[row])
        atr = float(table.atr.iat[row])
        plan = sleeve.plan
        carry = sleeve.carry_plan is not None and adverse_swap(cost, direction)
        if carry:
            plan = sleeve.carry_plan
        flat_ns = int(table.flat_ns.iat[row])
        session = flat_ns > 0
        if session:
            if entry_ns >= flat_ns:
                skip("session_closed")
                continue
            room_h = (flat_ns - entry_ns) / NS_PER_HOUR
            if plan.max_hold_h is None or plan.max_hold_h > room_h:
                plan = replace(plan, max_hold_h=room_h)
        usd_units = 0 if budget is None else direction * usd_side(cost)
        if budget is not None and not budget.allows(sum(p[2] for p in open_pos), usd_units):
            skip("usd_budget")
            continue
        stop_dist = plan.sl_atr * atr
        price = float(mkt.open[entry_i])
        stop_move = stop_dist + cost.slippage * scen.slip_mult
        scalar = 1.0
        if sizing is None:
            lots = lot_policy.lots(cost, balance, peak)
        else:
            lots, scalar, bound = sizing.size(
                cost, lot_policy, balance, peak, start_equity, stop_move * cost.usd_per_price(price)
            )
            if bound:
                flags[f"size_{bound}"] += 1
        risk_usd = stop_move * lots * cost.usd_per_price(price)
        if risk_usd > MAX_RISK_PCT * balance + 1e-9:
            flags["risk_over_cap"] += 1
        out = simulate_trade(
            trail_view(mkt, getattr(sleeve, "trail_tf", "H4")),
            cost,
            scen,
            entry_i=entry_i,
            end_i=end_i,
            direction=direction,
            stop_dist=stop_dist,
            plan=plan,
            lots=lots,
            target_dist=None if plan.tp_atr is None else plan.tp_atr * atr,
            price_basis=price_basis,
        )
        if out is None:
            skip("target_unreachable")
            continue
        exit_ns = int(mkt.times[out.exit_i])
        breach = session and (exit_ns // NS_PER_DAY != entry_ns // NS_PER_DAY or out.swap_usd != 0)
        flags["session_trades"] += int(session)
        flags["zero_swap_breach"] += int(breach)
        if out.partial_i is not None:
            push(int(mkt.times[out.partial_i]), out.partial_usd)
        push(exit_ns, out.final_usd)
        open_pos.append((exit_ns, s_i, usd_units))
        marks_ns.append(out.mark_ns)
        marks_usd.append(out.mark_usd)
        trades.append(
            {
                "sleeve": sleeve.name,
                "family": sleeve.family,
                "symbol": symbol,
                "direction": direction,
                "entry_time": pd.Timestamp(entry_ns, tz="UTC"),
                "exit_time": pd.Timestamp(exit_ns, tz="UTC"),
                "entry": out.entry,
                "exit": out.exit,
                "stop_dist": out.stop_dist,
                "target_dist": out.target_dist,
                "lots": out.lots,
                "lot_mult": mult,
                "swap_usd": out.swap_usd,
                "cost_usd": out.cost_usd,
                "net_usd": out.net_usd,
                "reason": out.reason,
                "r_multiple": out.net_usd
                / (out.stop_dist * out.lots * cost.usd_per_price(out.entry)),
                "mae_r": out.mae_r,
                "mfe_r": out.mfe_r,
                "carry_plan": carry,
                "session_flat": session,
                "zero_swap_breach": breach,
                "risk_usd": risk_usd,
                "size_scalar": scalar,
                "usd_units": usd_units,
            }
        )
    apply_until(np.iinfo(np.int64).max)

    if events:
        ev = np.array(events, dtype=[("t", np.int64), ("usd", float)])
        ev.sort(order="t", kind="stable")
        ev_ns, ev_usd = ev["t"], ev["usd"]
    else:
        ev_ns, ev_usd = np.zeros(0, np.int64), np.zeros(0)
    max_dd, max_dd_realized = _drawdowns(start_equity, ev_ns, ev_usd, marks_ns, marks_usd)
    realized = start_equity + np.cumsum(ev_usd)
    marked = _marked_curve(start_equity, ev_ns, ev_usd, marks_ns, marks_usd)
    peak_pct = max(
        peak_drawdown_pct(marked, start_equity), peak_drawdown_pct(realized, start_equity)
    )
    return HarvestResult(
        variant=variant.name,
        split=split,
        scenario=scen.name,
        start_ns=start_ns,
        end_ns=end_ns,
        trades=trades,
        event_ns=ev_ns,
        event_usd=ev_usd,
        max_dd_usd=max_dd,
        max_dd_realized_usd=max_dd_realized,
        ending_equity=start_equity + float(ev_usd.sum()),
        skips=skips,
        start_equity=start_equity,
        lot_policy=lot_policy.name,
        max_dd_peak_pct=peak_pct,
        flags=flags,
    )


# --------------------------------------------------------------------------------------
# Preregistered catalog
# --------------------------------------------------------------------------------------

W1_SIZING = KellyVolTarget()
W2_QUALITY = DriftQuality()
W2_PLAN = replace(F15_PLAN, be_r=1.0, trail_atr=0.8)
W3_BUDGET = UsdFactorBudget()
W3_BLACKOUT = TurnOfWeekBlackout()
W4_ROUTE = RegimeRoute()
# 15 USD on the 400 USD base: the verified G2 weekly lock, expressed per unit of book capital.
W5_BAND_PCT = 0.0375
W5_GUARD = BookGuard("G5_book_band", book_lock_pct=W5_BAND_PCT, book_brake_pct=W5_BAND_PCT)

R16_RATIONALE = {
    "W1": (
        "At min lot the XAU sleeves carry several times the stop risk of the FX and index "
        "sleeves, so one symbol decides most weeks. Sizing every trade to the same stop risk "
        "(inverse ATR: Moreira & Muir 2017 volatility-managed portfolios; Maillard, Roncalli & "
        "Teiletche 2010 equal risk contribution) lets each sleeve count. The budget is a small "
        "fixed fraction of book capital at an equity high and shrinks linearly with the "
        "drawdown cushion (fractional Kelly: MacLean, Thorp & Ziemba 2010; drawdown-constrained "
        "growth: Grossman & Zhou 1993), so size comes off through a losing run and returns at a "
        "new high. Lots never go below the Exness minimum."
    ),
    "W2": (
        "Session drift pays when the trend holds on several horizons and the signal bar shows "
        "one-sided flow. Stacked D1 EMA10 > EMA20 > EMA50 drops young and fading trends "
        "(Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen 2017). A body of at least 40% "
        "of the 12:00 UTC bar's range drops doji and rejection bars; intraday momentum follows "
        "decisive early flow (Gao, Han, Li & Zhou 2018). From +1.0R the stop moves to "
        "break-even and ratchets on H1 closes, because stop rules add value when returns are "
        "serially correlated (Kaminski & Lo 2014). The sleeve is still flat by 20:00 UTC and "
        "pays no swap."
    ),
    "W3": (
        "USDJPY, EURUSD, GBPUSD, and AUDUSD load on one dollar factor (Lustig, Roussanov & "
        "Verdelhan 2011; Verdelhan 2018), so same-side USD trades are one bet taken several "
        "times. Net USD exposure of open research trades is capped at one unit and goes to the "
        "strongest vol-scaled trend; XAU, index, and energy sleeves are not capped. F01 opens "
        "no swing from 24 h before the Friday rollover until Monday 08:00 UTC: those entries "
        "have no session left to work, sit through the weekend gap (French 1980), and their "
        "stops fill at the reopen."
    ),
    "W4": (
        "Breakout TSMOM bleeds in range-bound markets through false breaks, spread, and swap. "
        "Kaufman's efficiency ratio is |20-day change| over the summed |daily changes|; a "
        "random walk averages 1/sqrt(20) = 0.22 (the variance-ratio logic of Lo & MacKinlay "
        "1988), so ER >= 0.25 marks a path straighter than noise. F01 trades only then; below "
        "it the book is the zero-swap F15 session sleeve alone."
    ),
    "W4x": (
        "Strict router reading of W4: F01 only when ER >= 0.25 and F15 only when ER < 0.25, so "
        "a symbol never holds a swing and a session trade on the same trend. Both sleeves draw "
        "on time-series momentum (Moskowitz, Ooi & Pedersen 2012); this tests whether session "
        "drift adds anything inside a trend that F01 already trades."
    ),
    "W5": (
        "The orthogonal levers together: W2 drift quality with the +1R lock (entry and exit), "
        "the W4 ER gate on F01 (regime), the W3 USD-factor budget (correlation), and a weekly "
        "lock and brake at 3.75% of book capital. That band is the verified G2 15 USD lock on "
        "the 400 USD base, scaled with the lot ladder so it stays live once equity outgrows a "
        "min-lot book. The 5751 anchor is exempt from every guard."
    ),
}


@dataclass(frozen=True)
class Design:
    """One preregistered configuration, expanded with the same parameters on every symbol."""

    guard: HarvestGuard = G0
    sizing: KellyVolTarget | None = None
    budget: UsdFactorBudget | None = None
    drift_plan: ExitPlan = F15_PLAN
    drift_filters: tuple = ()
    drift_trail: str = "H4"
    tsmom_filters: tuple = ()


def r16_sleeves(
    symbols: Sequence[str], design: Design, *, use_5751: bool, drift: SessionDriftRule = F15_RULE
) -> tuple[R16Sleeve, ...]:
    """The Round-15 sleeve layout (anchor, then F01 and F15 per symbol) with R16 options."""
    extra = {
        "F15": {"filters": design.drift_filters, "trail_tf": design.drift_trail},
        "F01": {"filters": design.tsmom_filters},
    }
    base = harvest_sleeves(symbols, use_5751=use_5751, drift=drift, drift_plan=design.drift_plan)
    return tuple(
        R16Sleeve(
            **{f.name: getattr(s, f.name) for f in fields(HarvestSleeve)},
            **extra.get(s.family, {}),
        )
        for s in base
    )


def _scaled(obj, lever: str, k: float):
    """Copy of a parameter object with one lever multiplied by k (an int lever stays int)."""
    value = getattr(obj, lever)
    moved = int(round(value * k)) if isinstance(value, int) else round(value * k, 10)
    return replace(obj, **{lever: moved})


def _move(design: Design, part, lever: str, k: float) -> tuple[Design, float]:
    """`design` with one lever scaled by k, and the lever's new value.

    `part` is a Design field name, or a filter class to move wherever that filter is used.
    """
    if isinstance(part, str):
        moved = _scaled(getattr(design, part), lever, k)
        return replace(design, **{part: moved}), getattr(moved, lever)

    def swap(filters):
        return tuple(_scaled(f, lever, k) if isinstance(f, part) else f for f in filters)

    out = replace(
        design, drift_filters=swap(design.drift_filters), tsmom_filters=swap(design.tsmom_filters)
    )
    hit = next(f for f in out.drift_filters + out.tsmom_filters if isinstance(f, part))
    return out, getattr(hit, lever)


def _ring(design: Design, *levers: tuple) -> tuple[tuple[str, Design], ...]:
    """-20% and +20% neighbors for each (tag, part, lever), one lever moved at a time."""
    out = []
    for tag, part, lever in levers:
        for k in (0.8, 1.2):
            moved, value = _move(design, part, lever, k)
            out.append((f"{tag}{_tag(value)}", moved))
    return tuple(out)


W1 = Design(sizing=W1_SIZING)
W2 = Design(drift_plan=W2_PLAN, drift_filters=(W2_QUALITY,), drift_trail="H1")
W3 = Design(budget=W3_BUDGET, tsmom_filters=(W3_BLACKOUT,))
W4 = Design(tsmom_filters=(W4_ROUTE,))
W4X = Design(tsmom_filters=(W4_ROUTE,), drift_filters=(replace(W4_ROUTE, trend=False),))
W5 = Design(
    guard=W5_GUARD,
    budget=W3_BUDGET,
    drift_plan=W2_PLAN,
    drift_filters=(W2_QUALITY,),
    drift_trail="H1",
    tsmom_filters=(W4_ROUTE,),
)


@dataclass(frozen=True)
class Challenger:
    """A preregistered design with its ring. `key` names the rationale and the neighbors."""

    key: str
    name: str
    design: Design
    ring: tuple[tuple[str, Design], ...]
    family: str = ""
    role: str = "primary"
    live4_twin: bool = True


CHALLENGERS: tuple[Challenger, ...] = (
    Challenger(
        "W1", "W1_FRACTIONAL_KELLY_VOLTARGET", W1,
        _ring(W1, ("risk", "sizing", "risk_frac"), ("dd", "sizing", "dd_budget")),
    ),
    Challenger(
        "W2", "W2_MULTI_HORIZON_DRIFT_CONFIRM", W2,
        _ring(
            W2, ("body", DriftQuality, "min_body"), ("ema", DriftQuality, "ema_confirm"),
            ("lock", "drift_plan", "be_r"), ("trail", "drift_plan", "trail_atr"),
        ),
    ),
    Challenger(
        "W3", "W3_WEEKDAY_AND_CORR_BUDGET", W3,
        _ring(W3, ("carry", TurnOfWeekBlackout, "carry_h"), ("rank", "budget", "rank_days")),
    ),
    Challenger(
        "W4", "W4_REGIME_SWITCH_TREND_DRIFT", W4,
        _ring(W4, ("er", RegimeRoute, "er_min"), ("days", RegimeRoute, "er_days")),
    ),
    Challenger(
        "W4x", "W4x_REGIME_EXCLUSIVE_ROUTER", W4X,
        _ring(W4X, ("er", RegimeRoute, "er_min"), ("days", RegimeRoute, "er_days")),
        family="W4", role="extension", live4_twin=False,
    ),
    Challenger(
        "W5", "W5_COMBINED_HARVEST_CHAMPION", W5,
        _ring(
            W5, ("body", DriftQuality, "min_body"), ("er", RegimeRoute, "er_min"),
            ("lock", "guard", "book_lock_pct"), ("brake", "guard", "book_brake_pct"),
        ),
    ),
)  # fmt: skip


def build_r16_challengers(
    *, use_5751: bool = True, f15_signal_hour: int = 12
) -> tuple[R16Variant, ...]:
    """W1-W5 on ISPos7, their `_Live4` twins, the W4x extension, and a ring for each."""
    drift = replace(F15_RULE, signal_close_hour=f15_signal_hour)
    variants: list[R16Variant] = []

    def add(name, family, role, universe, design, rationale, of=None):
        sleeves = r16_sleeves(UNIVERSES[universe], design, use_5751=use_5751, drift=drift)
        variants.append(
            R16Variant(
                name, family, role, universe, sleeves, design.guard, rationale, of,
                sizing=design.sizing, budget=design.budget,
            )
        )  # fmt: skip

    for c in CHALLENGERS:
        books = [("ISPos7", "", c.role)]
        if c.live4_twin:
            books.append(("Live4", "_Live4", "extension"))
        for universe, suffix, role in books:
            anchor = f"{c.name}{suffix}"
            add(anchor, c.family or c.key, role, universe, c.design, R16_RATIONALE[c.key])
            for tag, neighbor in c.ring:
                name = f"{c.key}n_{tag}{suffix}"
                add(name, c.family or c.key, "neighbor", universe, neighbor, "", anchor)
    return tuple(variants)


def build_r16_variants(
    *, use_5751: bool = True, f15_signal_hour: int = 12, r15_reference: bool = True
) -> tuple[HarvestVariant, ...]:
    """Round-15 controls and the P2 ring, V1-V5 as references, then the W catalog.

    Controls and references are the Round-15 catalog's own objects (references only change
    role), so they replay on the Round-15 engine with Round-15 parameters.
    """
    r15 = build_harvest_variants(use_5751=use_5751, f15_signal_hour=f15_signal_hour)
    core = CONTROL_TAGS["P2"]
    variants = [v for v in r15 if v.role == "control" or v.neighbors_of == core]
    if r15_reference:
        variants += [
            replace(v, role=REFERENCE_ROLE) for v in r15 if v.role in ("primary", "extension")
        ]
    variants += build_r16_challengers(use_5751=use_5751, f15_signal_hour=f15_signal_hour)
    names = [v.name for v in variants]
    if len(names) != len(set(names)):
        raise ValueError("duplicate variant names")
    return tuple(variants)
