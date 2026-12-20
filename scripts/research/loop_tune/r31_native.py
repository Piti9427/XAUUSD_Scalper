"""R31 sealed gold comparator. Resolve only positions admitted by original R8 rules."""

from dataclasses import dataclass
from functools import cached_property, partial
from math import isclose
from typing import Callable

import pandas as pd

from . import harvest_r29_native as native, r29_audit as old, r30_gold as gold
from .harvest_r29_data import digest
from .run_harvest_r29 import dump, read
from .weekly_challengers import split_bounds

_COUNTS = {"holdout": 89, "oos": 185}


@dataclass(frozen=True)
class _Proposal(native.Signal):
    """native_control requests outcome fields only after assigning a pending position."""

    entry_ns: int
    resolve: Callable[[], native.Gold]

    def metadata(self):
        return dict(
            decision_ns=self.decision_ns,
            entry_ns=self.entry_ns,
            leg=self.leg,
            side=self.side,
            mult=self.mult,
            sl=self.sl,
        )

    @cached_property
    def trade(self):
        try:
            return self.resolve()
        except ValueError as exc:
            # The inherited message hardcodes IS regardless of the caller's window.
            if str(exc) != "gold path unresolved at IS boundary":
                raise
            raise _Unresolved(self.metadata()) from exc

    @property
    def known_ns(self):
        return self.trade.known_ns

    @property
    def exit_ns(self):
        return self.trade.exit_ns

    @property
    def net(self):
        return self.trade.net


class _Unresolved(Exception):
    """A position admitted by the archived control has no observed exit."""


def _bounds(split, frame, costs):
    if split not in _COUNTS:
        raise ValueError("reserved split required")
    lo, hi = split_bounds(split)
    if (
        frame.empty
        or str(frame.index.tz) != "UTC"
        or not frame.index.is_monotonic_increasing
        or not frame.index.is_unique
        or frame.index[-1] >= hi
        or frame.index[-1] < lo
        or list(frame.columns) != list(native.OHLC)
    ):
        raise ValueError("unexpected gold tape bounds or columns")
    if not isclose(costs["XAUUSD"].swap_long, -0.4725, rel_tol=0, abs_tol=1e-12):
        raise ValueError("unexpected native swap contract")
    return lo, hi


def _reconstruct(split, frame, costs, anchor):
    lo, hi = _bounds(split, frame, costs)
    legacy = native.features(native._bars(frame), strict=False)
    times = frame.index.as_unit("ns").asi8
    prices = frame.to_numpy(dtype=float)
    atr = dict(zip(legacy.index.as_unit("ns").asi8, legacy.atr, strict=True))
    quotes = []
    no_quote = 0
    for s in native._signals(legacy):
        if not lo.value <= s.decision_ns < hi.value:
            continue
        j = native.quote_index(times, s.decision_ns)
        if j is None:
            no_quote += 1
            continue
        price = partial(
            native.price, s, j, times, prices, atr, costs["XAUUSD"].swap_long, archived=True
        )
        quotes.append(_Proposal(s.decision_ns, s.side, s.mult, s.sl, s.leg, int(times[j]), price))

    observed = []
    denied = []
    proof = dict(source="original yearly ICT folds", candidate_count=len(quotes), no_quote=no_quote)
    # Use exactly the archived annual boundaries. The continuous alternative would
    # admit a different set of positions, including some the original declined.
    last_year = (hi - pd.Timedelta(days=1)).year
    try:
        for year in range(lo.year, last_year + 1):
            start = pd.Timestamp(year, 1, 1, tz="Asia/Bangkok").value
            end = pd.Timestamp(year + 1, 1, 1, tz="Asia/Bangkok").value
            fold = [q for q in quotes if start <= q.decision_ns < end]
            accepted = native.native_control(fold)
            accepted_ids = {id(q) for q in accepted}
            denied.extend(q.metadata() for q in fold if id(q) not in accepted_ids)
            # The last position has no subsequent decision to force settlement.
            observed.extend(q.trade for q in accepted)
    except _Unresolved as exc:
        return dict(
            **proof,
            matched=False,
            reason=f"{split} admitted gold path unresolved at terminal boundary",
            unresolved=exc.args[0],
            last_quote_ns=int(times[-1]),
        )
    outside = [q.metadata() for q in quotes if q.decision_ns >= end]
    if len(observed) + len(denied) + len(outside) != len(quotes):
        raise ValueError("unaccounted archived opportunity")
    result = native.compare(anchor, observed)
    if not result["matched"]:
        result["reason"] = f"{split} archived 5751 mismatch"
    return dict(**proof, **result, denied=denied, outside_ict_folds=outside)


def _claim_check(folder):
    root = folder.parent
    lock = root / "lock.json"
    local = root / "audit_started.json"
    shared = root.parent / "weekly-harvest-r31-control" / "audit_started.json"
    if (
        any(not p.is_file() or p.resolve() != p.absolute() for p in (lock, local, shared))
        or folder.is_symlink()
        or not folder.is_dir()
        or local.read_bytes() != shared.read_bytes()
        or read(local).get("lock_sha256") != digest(lock)
    ):
        raise ValueError("unverified R31 audit claim")


def control(split, h1, costs, anchor, folder):
    """Called once per reserved split after the coordinator's durable R31 claim."""
    if split not in _COUNTS:
        raise ValueError("reserved split required")
    _claim_check(folder)
    output = folder / f"{split}_native.json"
    if output.exists() or (folder / f"{split}_sources.json").exists():
        raise FileExistsError("gold evidence already started")
    try:
        frame, sources, raw = gold.minutes(split)
        dump(folder / f"{split}_sources.json", dict(sources=sources, raw=raw))
        if split == "oos":
            frame, auth = gold.authenticated_oos(frame, h1)
            if (
                auth.get("sha256") != gold.pinned.M1_SHA256
                or auth.get("joint_blocked") is not False
                or not all(
                    auth.get(k) is True for k in ("is_h1_match", "oos_h1_match", "is_gold_match")
                )
            ):
                raise ValueError("missing verified gold archive or H1 parity")
            dump(folder / "oos_authentication.json", auth)
        else:
            if raw["joint_blocked"]:
                raise ValueError("conflicting holdout gold quotes")
            lo, hi = split_bounds(split)
            gold.pinned._check_parity(frame.loc[(frame.index >= lo) & (frame.index < hi)], h1)
        proof = _reconstruct(split, frame, costs, anchor)
        if len(anchor) != _COUNTS[split]:
            proof.update(matched=False, reason=f"unexpected {split} R8 control size")
    except (ValueError, KeyError, OSError, IndexError, TypeError, ImportError) as exc:
        proof = dict(matched=False, error=type(exc).__name__, reason=str(exc))
        frame = None
    dump(output, proof)
    return proof, frame


def strict_terms(split, frame, costs):
    """Only after permission. Joint can admit a signal the archived comparator denied."""
    _bounds(split, frame, costs)
    try:
        return old.gold_for_joint(split, frame, costs)
    except ValueError as exc:
        if str(exc) == "gold path unresolved at IS boundary":
            raise ValueError(
                f"{split} strict gold candidate unresolved at terminal boundary"
            ) from exc
        raise
