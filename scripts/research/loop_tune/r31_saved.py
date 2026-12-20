"""Verify saved R31 ledgers, admission evidence and conditional windows. No quote inputs."""

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from . import harvest_r29_replay as re, r29_evidence as ev, r30_saved as old
from .harvest_r21 import DAY, HOUR, Trade, compound, rollovers, week
from .harvest_r29_data import ROOT, FX, digest
from .r29_saved import displacement, validate
from .r30_saved import close, PORTFOLIO, WINDOWS
from .r31_account import CODES, REASONS
from .run_harvest_r24 import leg_failures
from .run_harvest_r29 import dump, read, grid, causal
from .verify_harvest_r24 import compound as strict_compound
from .weekly_challengers import ZERO_WEEK_EPS

CASES = ("base", "stress")
SCALES = tuple(x / 100 for x in grid.SCALES)
YEARS = {"is": range(2015, 2021), "oos": range(2021, 2027), "holdout": range(2011, 2015)}


def expected_keys(common, integrated):
    return {
        (s, b, c, k)
        for s in WINDOWS
        for b in (
            "5751",
            *FX,
            *(("FX",) if s in common else ()),
            *(PORTFOLIO if s == "is" or integrated else ()),
        )
        for c in CASES
        for k in ((1,) if b == "5751" else SCALES)
    }


def sealed(out):
    folder = out / "audit"
    local = out / "audit_started.json"
    shared = out.parent / "weekly-harvest-r31-control" / local.name
    src = out / "lock.json"
    receipt = out / "audit_complete.json"
    if (
        out.parent.resolve() != ROOT / "runs"
        or any(p.resolve() != p.absolute() for p in (folder, local, shared, src, receipt))
        or local.read_bytes() != shared.read_bytes()
        or read(local)["lock_sha256"] != digest(src)
    ):
        raise ValueError("invalid R31 audit claim")
    lock, proof = read(src), read(receipt)
    for root, pins in (
        (out, lock["evidence"]),
        (ROOT, lock["audit_code"]),
        (out, read(out / "views.json")),
        (folder, proof["files"]),
    ):
        old.check_files(root, pins)
    if set(proof["files"]) != {p.name for p in folder.iterdir()}:
        raise ValueError("unexpected audit evidence")
    policy = {2: "separate_lock", 3: "separate_continue"}.get(lock["policy"])
    expected = dict(
        ev.labels(lock["setting_id"], lock["fx_id"]), book="Joint", weekly_policy=policy
    )
    if (
        not policy
        or lock["choice"] != expected
        or not all(lock[k] is True for k in ("is_verified", "native_parity", "full_coverage"))
        or lock["arm"] not in ("priority", "reserve")
        or lock["regime"] not in ("all", "low", "high")
        or lock["is_pass"] is not (lock["tier"] == 0)
        or proof["live_promotion"] != "BLOCKED"
        or type(proof["integrated"]) is not bool
        or proof["research_pass_possible"] is not (proof["integrated"] and lock["is_pass"])
    ):
        raise ValueError("wrong choice or promotion branch")
    for rows, count in (
        (read(out / "preflight/native.json")["causality"], 12),
        (read(out / "preflight/fx_causality.json"), 240),
        (read(folder / "full_prefix.json"), 40 * len(causal._CUTS)),
    ):
        if len(rows) != count or any(x["diffs"] for x in rows):
            raise ValueError("unverified prefixes")
    return lock, proof


class _Guards:
    """Roll forward only already settled trades and assign the first applicable brake."""

    def __init__(self, policy, weekly):
        if policy not in (0, 1, 2, 3):
            raise ValueError("unknown lock policy")
        self.policy = policy
        self.weekly = weekly
        self.profit = Counter()
        self.losses = Counter()
        self.slots = set()
        self.days = set()
        self.loss = self.after = -1

    def slot(self, t):
        return week(t) if self.weekly else t // DAY

    def settle(self, r):
        ex = int(r["ex"])
        gold = bool(r["sym"] == 2)
        if not gold:
            self.slots.add(self.slot(int(r["t"])))
        wk = week(ex)
        self.profit[wk] += r["net"]
        self.profit[wk, gold] += r["net"]
        if r["net"] < 0:
            self.loss = ex
            self.losses[wk] += 1
            self.days.add(ex // DAY)
        self.after = ex + HOUR // 2

    def blocked(self, t, metal):
        gold = metal is not None
        decision = int(metal["decision"]) if gold else t
        wk = week(t)
        if min(t, decision) < self.after:
            return "cooldown"
        if t // DAY in self.days:
            return "daily_loss"
        if self.losses[wk] >= 2:
            return "weekly_losses"
        if self.profit[wk] >= 15:
            return "weekly_target"
        if not gold and self.slot(t) in self.slots:
            return "fx_pace"
        if not gold or self.policy % 2 == 0:
            if self.policy < 2 and self.profit[wk] > ZERO_WEEK_EPS:
                return "shared_lock"
            if self.policy >= 2 and self.profit[wk, gold] > ZERO_WEEK_EPS:
                return "gold_lock" if gold else "fx_lock"
        if gold and decision // DAY in self.days:
            return "native_day"
        if gold and metal["guard"] and decision - self.loss < 8 * HOUR:
            return "native_guard"
        return None


def check_rates(rates):
    """Validate the pinned R30 minimum-lot USD swap costs even for a flat book."""
    old.check_rates(rates)
    base = rates["base"]
    if not (
        close(base["EURUSD"]["1"], -0.058)
        and close(base["EURUSD"]["-1"], 0.0)
        and close(base["USDJPY"]["1"], 0.0)
        and close(base["USDJPY"]["-1"], -0.09873507330613462)
    ):
        raise ValueError("unexpected minimum-lot swap terms")


def check_regime(events, regime):
    buckets = events["bucket"][events["sym"] != 2]
    if not np.isin(buckets, (0, 1, 2, 3)).all() or (
        regime != "all" and not np.all((buckets >= 2) == (regime == "high"))
    ):
        raise ValueError("wrong FX volatility regime")


def gold_swap(t, ex, side, swap, case):
    rate = -0.4725 * (1.3 if case == "stress" else 1.0) if side == 1 else 0.0
    cost = rate * rollovers(t, ex, 2)
    if not any(close(swap, m * cost) for m in (1, 2)):
        raise ValueError("invalid 5751 swap or size")


def check_admissions(rows, book, choice, arm, rates, policy, case="base"):
    if book != "Joint":
        old.check_admissions(rows, book, choice, arm, rates)
        return
    if (
        rows.dtype != re.DTYPE
        or rows.ndim != 1
        or arm not in ("reserve", "priority")
        or any(not np.isfinite(rows[k]).all() for k in ("net", "risk", "swap", "est"))
    ):
        raise ValueError("invalid saved events")
    guards = _Guards(policy, choice["pace"] == "weekly")
    cash = peak = fx = high = 400.0
    known = -1
    floor = (100 - choice["dd_pct"]) / 100
    for r in rows:
        t, ex = int(r["t"]), int(r["ex"])
        gold = r["sym"] == 2
        sleeve, top = (cash, peak) if gold else (fx, high)
        room = min(cash - floor * peak, sleeve - floor * top)
        taper = max(0.01, 0.04 - 0.03 * (1 - cash / peak) / 0.12)
        allowed = min(taper * min(cash, sleeve), room) / 1.25
        if not gold and arm == "reserve":
            allowed = min(allowed, room / 2.5)
        if (
            r["invalid"]
            or r["side"] not in (-1, 1)
            or r["sym"] not in (0, 1, 2)
            or not 0 <= r["why"] < len(re.WHY)
            or not 0 < r["risk"] <= min(allowed, 0.1 * cash)
            or not r["decision"] <= t <= ex <= r["known"]
            or known >= t
            or guards.blocked(t, r if gold else None)
        ):
            raise ValueError("invalid Joint fill or lock")
        if gold:
            if r["late"] or r["session"] != 3:
                raise ValueError("invalid gold clock")
            gold_swap(t, ex, r["side"], r["swap"], case)
        else:
            swap = rates[re.SYMS[r["sym"]]][str(r["side"])] * rollovers(t, ex, 2)
            if (
                not close(r["swap"], swap)
                or t != r["decision"]
                or ex != r["known"]
                or r["session"] not in (0, 1, 2)
                or r["est"] <= 0
                or r["late"] != int(ex > t // DAY * DAY + 16 * HOUR)
            ):
                raise ValueError("invalid FX fill or carry")
            fx += r["net"]
            high = max(high, fx)
        cash += r["net"]
        peak = max(peak, cash)
        known = int(r["known"])
        guards.settle(r)


def check_detail(rows, codes, detail, trace, metal, policy, weekly):
    if (
        detail.shape != codes.shape
        or detail.dtype.kind not in "iu"
        or not np.isin(detail, range(len(REASONS))).all()
        or not np.array_equal(np.take(CODES, detail), codes)
    ):
        raise ValueError("detailed reasons mismatch")
    lookup = {(int(r["t"]), int(r["side"])): r for r in metal}
    if len(lookup) != len(metal) or len(metal) != int((trace["sym"] == 2).sum()):
        raise ValueError("gold coverage mismatch")
    guards = _Guards(policy, weekly)
    settled = 0
    for i, v in enumerate(trace["t"]):
        t = int(v)
        while settled < len(rows) and rows[settled]["known"] < t:
            guards.settle(rows[settled])
            settled += 1
        source = None
        if trace["sym"][i] == 2:
            source = lookup.pop((t, int(trace["side"][i])), None)
            if source is None or not close(source["risk"], trace["risk"][i]):
                raise ValueError("missing gold opportunity")
        occupied = settled < len(rows) and rows[settled]["t"] < t
        expected = "occupied" if occupied else guards.blocked(t, source)
        if expected is None and trace["invalid"][i]:
            expected = re.SKIPS[int(trace["invalid"][i])]
        if expected is None and not 0 < trace["risk"][i] <= trace["room"][i]:
            expected = "cap"
        actual = REASONS[detail[i]]
        if (expected is not None and actual != expected) or (
            expected is None and actual not in ("chosen", "outranked", "filter")
        ):
            raise ValueError("first blocking rule mismatch")


def stress_blocks(books):
    cut = pd.Timestamp("2019-01-01", tz="UTC").value
    blocks = {}
    for b in (*FX, "FX"):
        path = books["is", b, "stress", 1]
        blocks[b] = dict(
            early=sum(t.net for t in path if t.exit_ns < cut),
            recent=sum(t.net for t in path if t.exit_ns >= cut),
        )
    return blocks


def check_integration(records, proof, blocks, common):
    centers = {(r["split"], r["book"], r["case"]): r["net"] for r in records if r["scale"] == 1}
    allowed = [s for s in WINDOWS if all(centers[s, b, c] > 0 for b, c in product(FX, CASES))]
    if sorted(common) != sorted(allowed) or "is" not in common:
        raise ValueError("shared FX evaluated despite independent pair gate or missing")
    fx = [centers[s, "FX", c] for s, c in product(WINDOWS, CASES) if s in common]
    block = blocks["FX"]
    ok = bool(len(fx) == 6 and min(*fx, *block.values()) > 0)
    if (
        min(fx[:2]) <= 0
        or not close(fx[1], block["early"] + block["recent"])
        or len(proof["centers"]) != len(fx)
        or not all(close(x, y) for x, y in zip(fx, proof["centers"], strict=True))
        or not all(close(v, proof[k]) for k, v in block.items())
        or proof["positive_centers"] != sum(v > 0 for v in fx)
        or proof["economic_permission"] is not ok
    ):
        raise ValueError("integration prerequisite discrepancy")
    return ok


def annual_and_growth(books):
    years, scaled, positive = [], [], {}
    for book, case in sorted({(b, c) for _, b, c, _ in books}):
        windows = {s: books[s, book, case, 1] for s in WINDOWS if (s, book, case, 1) in books}
        count = 0
        for split, path in windows.items():
            amounts = Counter()
            for t in path:
                amounts[pd.Timestamp(t.exit_ns, unit="ns", tz="UTC").year] += t.net
            for year in YEARS[split]:
                net = round(amounts[year], 2)
                years.append(dict(book=book, case=case, year=year, net=net))
                count += int(net > 0)
        if len(windows) == 3:
            positive[book, case] = count
        if "is" not in windows or "oos" not in windows:
            continue
        path = windows["is"] + windows["oos"]
        growth = compound(path)
        legacy = strict_compound(path, False)
        strict = strict_compound(path, True)
        if any(not close(v, legacy[k]) for k, v in growth.items()):
            raise ValueError("R19 compounding mismatch")
        scaled.append(
            dict(
                book=book,
                case=case,
                **growth,
                strict_end=strict["end"],
                strict_dd=strict["dd_pct"],
                strict_trades=strict["trades"],
                ties=strict["ties"],
                r8_risk_missing=book in ("5751", "5751+B"),
            )
        )
    if positive["5751", "base"] != 11:
        raise ValueError("annual anchor mismatch")
    annual = pd.DataFrame(years).sort_values(["book", "case", "year"], ignore_index=True)
    return positive, annual, pd.DataFrame(scaled)


def weekly_reports(weekly, integrated):
    merged = weekly.groupby(["book", "case", "monday_utc"], as_index=False)[["net", "trades"]].sum()
    merged["status"] = np.select(
        [merged.trades == 0, merged.net > ZERO_WEEK_EPS, merged.net < -ZERO_WEEK_EPS],
        ["empty", "win", "loss"],
        default="flat",
    )
    for (book, case), rows in merged.groupby(["book", "case"]):
        source = weekly.loc[(weekly.book == book) & (weekly.case == case)]
        splits = source.split.unique()
        expected = sum(old.WEEKS[s] for s in splits) - int("is" in splits) * (len(splits) - 1)
        if len(rows) != expected or not close(rows.net.sum(), source.net.sum()):
            raise ValueError("unique Monday count or net")
    changes = []
    for split, case in product(WINDOWS if integrated else ("is",), CASES):
        frame = weekly.loc[(weekly.split == split) & (weekly.case == case)]
        matrix = frame.pivot(index="monday_utc", columns="book", values="net")
        changes.append(
            dict(split=split, case=case, **displacement(matrix["5751"], matrix["Joint"]))
        )
    return merged, changes


def read_ledgers(out, lock, proof):
    folder = out / "audit"
    common, integrated = proof["common_windows"], proof["integrated"]
    keys = expected_keys(common, integrated)
    rates = read(folder / "swap_rates.json")
    check_rates(rates)
    native_ok = True
    books, records, weeks, attribution = {}, [], [], []

    def store(split, book, case, scale, trades, original=None):
        key = split, book, case, scale
        if key in books or key not in keys:
            raise ValueError(f"duplicate or prohibited cell {key}")
        validate(trades, split, book in ("5751", "5751+B"))
        stats, bins = old.stats(trades, split)
        if original is not None:
            for k, v in stats.items():
                actual = original[k]
                if v is None and actual is None:
                    continue
                if v is None or actual is None or not close(v, actual):
                    raise ValueError(f"ledger mismatch {key} {k}")
            if scale == 1:
                stats.update(old.sensitivity(stats["dd_pct"], original))
            for k in ("opportunities", "affordable_reject_weeks", "downshift", "stale_time_marks"):
                if k in original:
                    stats[k] = original[k]
        books[key] = trades
        records.append(dict(split=split, book=book, case=case, scale=scale, **stats))
        if scale == 1:
            weeks.extend(dict(split=split, book=book, case=case, **w) for w in bins)

    for split in WINDOWS:
        anchors = {
            case: [Trade(**r) for r in read(folder / f"{split}_5751_{case}.json")] for case in CASES
        }
        native_ok &= old.native_replay(folder, split, anchors)
        for case, trades in anchors.items():
            for t in trades:
                gold_swap(t.entry_ns, t.exit_ns, t.side, t.swap, case)
            store(split, "5751", case, 1, trades)
        joint = split == "is" or integrated
        if not joint and (
            (folder / f"{split}_joint.json").exists() or any(folder.glob(f"{split}_Joint_*"))
        ):
            raise ValueError("unexpected Joint audit files")
        if split not in common and any(folder.glob(f"{split}_FX_*")):
            raise ValueError("unexpected common audit files")
        for group in ("fx", "joint") if joint else ("fx",):
            for row in read(folder / f"{split}_{group}.json")["records"]:
                b, c, k = row["book"], row["case"], row["scale"]
                if (
                    row["split"] != split
                    or (split, b, c, k) not in keys
                    or b not in (("Joint",) if group == "joint" else (*FX, "FX"))
                ):
                    raise ValueError("wrong audit book")
                stem = folder / f"{split}_{b}_{c}"
                x = np.load(f"{stem}_{round(k * 100)}.npy", allow_pickle=False)
                check_regime(x, lock["regime"])
                check_admissions(x, b, lock["choice"], lock["arm"], rates[c], lock["policy"], c)
                trades = ev.trades(x)
                metal = ()
                if b == "Joint":
                    metal = np.load(folder / f"{split}_gold_{c}.npy", allow_pickle=False)
                    if not np.isin(x[x["sym"] == 2], metal).all():
                        raise ValueError("gold outside its candidate universe")
                    additions = [t for t in trades if t.symbol != "5751"]
                    store(split, "B_portfolio", c, k, additions)
                    store(split, "5751+B", c, k, anchors[c] + additions)
                store(split, b, c, k, trades, row)
                codes = np.load(f"{stem}_reasons.npy", allow_pickle=False) if k == 1 else None
                old.check_reasons(row, len(trades), codes)
                if k == 1:
                    with np.load(f"{stem}_decisions.npz", allow_pickle=False) as data:
                        trace = dict(data)
                    detail = np.load(f"{stem}_detail.npy", allow_pickle=False)
                    old.check_trace(x, codes, trace, lock["choice"]["dd_pct"], lock["arm"], row)
                    check_detail(
                        x,
                        codes,
                        detail,
                        trace,
                        metal,
                        lock["policy"],
                        lock["choice"]["pace"] == "weekly",
                    )
                    for session, sym in sorted(set(zip(x["session"], x["sym"], strict=True))):
                        leg = x[(x["session"] == session) & (x["sym"] == sym)]
                        attribution.append(
                            dict(
                                split=split,
                                book=b,
                                case=c,
                                session=("Tokyo", "London", "New York", "Gold")[session],
                                symbol=re.SYMS[sym],
                                trades=len(leg),
                                net=float(leg["net"].sum()),
                                swap=float(leg["swap"].sum()),
                            )
                        )
    if set(books) != keys:
        raise ValueError("incomplete R31 audit coverage")
    return books, records, pd.DataFrame(weeks), pd.DataFrame(attribution), native_ok


def gate_failures(records, positive, lock, proof, blocks):
    m = {(row["split"], row["book"], row["case"], row["scale"]): row for row in records}
    failures = leg_failures([r for r in records if r["book"] == "B_portfolio"])
    if not lock["is_pass"]:
        failures.append("Failed IS lock is permanently diagnostic")
    if not proof["native_parity"]:
        failures.append("Incomplete native reconstruction")
    if not proof["integrated"]:
        failures.append("Joint, B_portfolio and additive reserved windows untested")
    for b, parts in blocks.items():
        for key, net in parts.items():
            if net <= 0:
                failures.append(f"{b} IS Stress {key} block")
    for split in WINDOWS:
        joint = split == "is" or proof["integrated"]
        if split not in proof["common_windows"]:
            failures.append(f"FX {split} blocked by isolated pair gate")
        for b in (*FX, "FX", "Joint"):
            if (split, b, "base", 1) not in m:
                continue
            for c in CASES:
                row = m[split, b, c, 1]
                tag = f"{b} {split} {c}"
                if row["dd_pct"] > 15:
                    failures.append(tag + " DD >15%")
                if b != "Joint" and row["net"] <= 0:
                    failures.append(tag + " nonpositive")
                if b != "Joint" and (row["late"] or row["charged"]):
                    failures.append(tag + " flat deadline or carry")
                if b in ("FX", "Joint") and not row["perfect"]:
                    failures.append(f"{tag} weeks {row['wins']}/{row['total']}")
            if b != "Joint":
                for scale in SCALES:
                    if scale != 1 and m[split, b, "base", scale]["net"] <= 0:
                        failures.append(f"{b} {split} Base scale {round(100 * scale)}")
        if joint:
            anchor = m[split, "5751", "base", 1]
            for b in ("Joint", "5751+B"):
                r = m[split, b, "base", 1]
                for field in ("net", "wins"):
                    if r[field] <= anchor[field]:
                        failures.append(f"{b} {split} Base {field} not higher")
                if b == "Joint" and r["dd_pct"] >= anchor["dd_pct"]:
                    failures.append(f"Joint {split} Base DD not lower")
                if r["dd_pct"] > 22:
                    failures.append(f"{b} {split} legacy DD")
    for b in ("Joint", "5751+B") if proof["integrated"] else ("FX",):
        if (b, "base") not in positive:
            failures.append(f"{b} annual comparison incomplete")
        elif positive[b, "base"] < 11:
            failures.append(f"{b} positive years below 11")
    return failures


def verify(out):
    lock, proof = sealed(out)
    books, records, weeks, attr, native_ok = read_ledgers(out, lock, proof)
    blocks = stress_blocks(books)
    integration = read(out / "audit/integration.json")
    permitted = check_integration(records, integration, blocks, proof["common_windows"])
    integrated = proof["integrated"]
    blocked = any(
        (out / "audit" / f"{s}_{name}.json").exists()
        for s, name in product(("oos", "holdout"), ("joint_blocked", "blocked"))
    )
    if proof["native_parity"] != native_ok or integrated is not (
        permitted and native_ok and not blocked
    ):
        raise ValueError("inconsistent native or Joint evidence")
    positive, annual, growth = annual_and_growth(books)
    merged, changes = weekly_reports(weeks, integrated)
    failures = gate_failures(records, positive, lock, proof, blocks)
    frames = dict(
        comparison=pd.DataFrame(records),
        weekly=weeks,
        yearly=annual,
        unique_weeks=merged,
        compounding=growth,
        attribution=attr,
        displacement=pd.DataFrame(changes),
    )
    for name, frame in frames.items():
        path = out / f"{name}.csv"
        if path.is_symlink():
            raise ValueError("aliased output")
        frame.to_csv(path, index=False)
    result = old.decision(lock["is_pass"], integrated, failures)
    verdict = dict(
        decision=result,
        eligible_for_replacement=False,
        cost="COST_INCONCLUSIVE",
        live_promotion="BLOCKED",
        failures=failures,
        cells=len(books),
        split_weeks=len(weeks),
        native_replay=native_ok,
        is_choice=lock["choice"],
        arm=lock["arm"],
        regime=lock["regime"],
        common_windows=proof["common_windows"],
        integration=integration,
        integrated=integrated,
        stress_blocks=blocks,
        positive_centers={
            b: sum(r["net"] > 0 for r in records if r["book"] == b and r["scale"] == 1)
            for b in (*FX, "FX")
        },
        annual={f"{b}/{c}": int(v) for (b, c), v in positive.items()},
        paired_weeks=changes,
        sha256=digest(out / "comparison.csv"),
        tables={k: digest(out / f"{k}.csv") for k in frames},
        audit_sha256=digest(out / "audit_complete.json"),
    )
    dump(out / "verdict.json", verdict)
    print(result, len(books), "cells", len(weeks), "split-week rows", len(failures), "failures")
    return verdict


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    verify(parser.parse_args().out)
