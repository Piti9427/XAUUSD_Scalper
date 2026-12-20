"""Verify sealed R30 ledgers and report the single locked choice. No price inputs."""

import argparse
from collections import Counter
from dataclasses import replace
from itertools import product
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import harvest_r29_replay as re
from . import r29_evidence as ev
from . import run_harvest_r29 as run
from .harvest_r21 import DAY, HOUR, Trade, compound, rollovers, score, week
from .harvest_r24_weekly import weekly
from .harvest_r29_data import FX, ROOT, digest
from .r29_saved import displacement, validate
from .run_harvest_r24 import leg_failures
from .verify_harvest_r24 import compound as strict_compound
from .weekly_challengers import split_bounds

WINDOWS = ("is", "oos", "holdout")
WEEKS = {"is": 314, "oos": 307, "holdout": 209}
CONTROLS = {
    "is": (128, 347.24, 295.27),
    "oos": (185, 3094.32, 3016.06),
    "holdout": (89, 149.73, 116.54),
}
STANDALONE = ("5751", "FX", *FX)
PORTFOLIO = ("Joint", "B_portfolio", "5751+B")


def close(a, b):
    return math.isclose(a, b, abs_tol=1e-8, rel_tol=0)


def check_files(root, pins):
    if not pins:
        raise ValueError("missing source receipts")
    base = root.resolve()
    for k, h in pins.items():
        p = base / k
        if Path(k).is_absolute() or p.resolve() != p or not p.is_file() or digest(p) != h:
            raise ValueError(f"seal mismatch {k}")


def expected_keys(integrated):
    return {
        (split, book, case, scale)
        for split in WINDOWS
        for book in STANDALONE + (PORTFOLIO if integrated or split == "is" else ())
        for case in run.SCENARIOS
        for scale in ((1.0,) if book in ("5751", *FX) else tuple(s / 100 for s in run.grid.SCALES))
    }


def check_native(base, stress):
    """R8 archived sizes have no risk field. Check R20 cost transformation per record."""
    if not base or len({x.entry_ns for x in base}) != len(base):
        raise ValueError("missing or duplicate R8")
    for a, b in zip(base, stress, strict=True):
        if (
            a.symbol != "5751"
            or a.risk != 0
            or a.side not in (-1, 1)
            or a != replace(b, net=a.net, swap=a.swap)
            or not close(b.net, a.net - 0.22 - 0.30 * abs(a.swap))
            or not close(b.swap, a.swap * 1.3)
        ):
            raise ValueError("native cost mismatch")


def check_admissions(rows, book, choice, arm, rates):
    """Independently replay admission limits from settled fills, including both peaks."""
    if (
        rows.dtype != re.DTYPE
        or rows.ndim != 1
        or arm not in ("reserve", "priority")
        or any(not np.isfinite(rows[k]).all() for k in ("risk", "est", "net", "swap"))
    ):
        raise ValueError("invalid saved events")
    limit = choice["dd_pct"]
    floor = (100 - limit) / 100
    cash = peak = sleeve = high = 400.0
    known = after = loss = -1
    slots, days = set(), set()
    losses, pnl = Counter(), Counter()
    for r in rows:
        gold = r["sym"] == 2
        t, decision, ex = map(int, (r["t"], r["decision"], r["ex"]))
        wk, day = week(t), t // DAY
        slot = wk if choice["pace"] == "weekly" else day
        fx_cash, fx_peak = (cash, peak) if gold else (sleeve, high)
        rate = max(0.01, 0.04 - 0.03 * (1 - cash / peak) / 0.12)
        left = min(cash - floor * peak, fx_cash - floor * fx_peak)
        room = min(min(cash, fx_cash) * rate, left) / 1.25
        if not gold and arm == "reserve":
            room = min(room, left / 2.5)
        if (
            r["invalid"]
            or r["sym"] not in (0, 1, 2)
            or r["side"] not in (-1, 1)
            or not 0 <= r["why"] < len(re.WHY)
            or not after <= decision <= t <= ex <= r["known"]
            or t <= known
            or not 0 < r["risk"] <= min(room, 0.1 * cash)
            or day in days
            or losses[wk] >= 2
            or pnl[wk] >= 15
            or (pnl[wk] > 0.005 and (not gold or choice["weekly_policy"] == "lock"))
        ):
            raise ValueError("unsafe admission or clock")
        if gold:
            if (
                book != "Joint"
                or r["session"] != 3
                or r["late"]
                or decision // DAY in days
                or (r["guard"] and decision - loss < 8 * HOUR)
            ):
                raise ValueError("gold guard")
        else:
            symbol = re.SYMS[r["sym"]]
            swap = rates[symbol][str(r["side"])] * rollovers(t, ex, 2)
            if (
                book not in (symbol, "FX", "Joint")
                or r["session"] not in (0, 1, 2)
                or slot in slots
                or t != decision
                or ex != r["known"]
                or r["late"] != int(ex > day * DAY + 16 * HOUR)
                or not close(r["swap"], swap)
                or r["est"] <= 0
            ):
                raise ValueError("FX admission, costs or deadline")
            slots.add(slot)
            sleeve += r["net"]
            high = max(high, sleeve)
        cash += r["net"]
        peak = max(cash, peak)
        pnl[week(ex)] += r["net"]
        if r["net"] < 0:
            losses[week(ex)] += 1
            days.add(ex // DAY)
            loss = ex
        after, known = ex + HOUR // 2, int(r["known"])


def check_reasons(record, count, codes):
    skipped = record["skips"]
    if (
        sum(skipped.values()) != record["opportunities"]
        or skipped.get("chosen", 0) != count
        or set(skipped).difference(re.SKIPS)
        or any(type(k) is not int or k < 0 for k in skipped.values())
    ):
        raise ValueError("invalid skip totals")
    if codes is not None and (
        codes.ndim != 1
        or codes.dtype.kind not in "iu"
        or not np.isin(codes, range(len(re.SKIPS))).all()
        or dict(Counter(re.SKIPS[i] for i in codes)) != skipped
    ):
        raise ValueError("rejection trace mismatch")


def sensitivity(balance, record):
    """Equity marks are sampled. A failure can be observed, a pass cannot be inferred."""
    mark = record["mark_dd"]
    if (
        not math.isfinite(mark)
        or mark < 0
        or mark + 1e-8 < balance
        or record["equity"] != ("BREACH" if mark > 15 else "UNVERIFIED")
        or any(
            type(record[k]) is not int or record[k] < 0 for k in ("mark_samples", "missing_steps")
        )
    ):
        raise ValueError("invalid sampled DD")
    return dict(
        balance15=balance <= 15,
        balance12=balance <= 12,
        balance15_equity15="FAIL" if balance > 15 or mark > 15 else "UNVERIFIED",
        balance12_equity15="FAIL" if balance > 12 or mark > 15 else "UNVERIFIED",
        **{k: record[k] for k in ("mark_dd", "mark_samples", "missing_steps", "equity")},
    )


def check_integration(proof, centers, early, recent):
    allowed = bool(min(*centers, early, recent) > 0)
    if (
        len(centers) != 6
        or len(proof["centers"]) != 6
        or not all(close(x, y) for x, y in zip(centers, proof["centers"], strict=True))
        or not close(early, proof["early"])
        or not close(recent, proof["recent"])
        or not close(early + recent, centers[1])
        or proof["positive_centers"] != sum(x > 0 for x in centers)
        or proof["economic_permission"] is not allowed
    ):
        raise ValueError("integration prerequisite discrepancy")
    return allowed


def decision(is_pass, integrated, failures):
    return "RESEARCH_PASS" if is_pass and integrated and not failures else "NO_PROMOTION"


def stats(path, split):
    lo, hi = split_bounds(split)
    totals, bins = weekly(path, lo, hi)
    summary = score(path, lo, hi)
    # Derive a second calendar from weekdays independently of the R21 day-number math.
    dates = pd.date_range(lo, hi, freq="B", inclusive="left")
    mondays = (dates - pd.to_timedelta(dates.weekday, unit="D")).unique()
    ordered = sorted(path, key=lambda t: (t.exit_ns, t.symbol))
    by_week = Counter()
    cash = high = 400.0
    drawdown = 0.0
    for t in ordered:
        end = pd.Timestamp(t.exit_ns, unit="ns", tz="UTC").normalize()
        by_week[end - pd.Timedelta(days=end.weekday())] += t.net
        cash += t.net
        high = max(high, cash)
        drawdown = max(drawdown, 100 * (1 - cash / high))
    if (
        len(mondays) != WEEKS[split]
        or totals["total"] != len(mondays)
        or summary["weeks"] != len(mondays)
        or not close(summary["net"], cash - 400.0)
        or not close(summary["dd_pct"], drawdown)
        or summary["empty_weeks"] != totals["empty"]
        or any(
            x["monday_utc"] != monday.isoformat() or not close(x["net"], by_week[monday])
            for x, monday in zip(bins, mondays, strict=True)
        )
    ):
        raise ValueError("calendar or equity reconciliation failed")
    return {**summary, **totals}, bins


def sealed(out):
    folder = out / "audit"
    global_marker = out.parent / "weekly-harvest-r30-control/audit_started.json"
    local = out / "audit_started.json"
    if (
        out.resolve() != out.absolute()
        or out.parent.resolve() != ROOT / "runs"
        or any(
            p.is_symlink()
            for p in (
                folder,
                global_marker.parent,
                global_marker,
                local,
                out / "lock.json",
                out / "audit_complete.json",
            )
        )
        or local.read_bytes() != global_marker.read_bytes()
        or run.read(local)["lock_sha256"] != digest(out / "lock.json")
    ):
        raise ValueError("broken audit claim")
    lock = run.read(out / "lock.json")
    receipt = run.read(out / "audit_complete.json")
    check_files(out, lock["evidence"])
    check_files(ROOT, lock["audit_code"])
    check_files(folder, receipt["files"])
    check_files(out, run.read(out / "views.json"))
    checked = run.read(out / "selection/is_verified.json")
    if (
        set(receipt["files"]) != {p.name for p in folder.iterdir()}
        or lock["arm"] not in ("priority", "reserve")
        or lock["choice"] != ev.labels(lock["setting_id"], lock["config_id"])
        or any(lock[k] != checked[k] for k in ("arm", "setting_id", "config_id", "tier"))
        or checked["pass_is"] is not lock["is_pass"]
        or checked["verified"] is not True
        or lock["is_pass"] is not (lock["tier"] == 0)
        or receipt["live_promotion"] != "BLOCKED"
        or receipt["research_pass_possible"] is not (lock["is_pass"] and receipt["integrated"])
    ):
        raise ValueError("selection or seal drift")
    checks = run.read(out / "selection/parity.json")
    keys = {(r["place"], r["book"], r["scale_key"], r["case"]) for r in checks}
    if len(checks) != 100 or keys != set(
        product(range(5), ("FX", "Joint"), run.grid.SCALES, run.SCENARIOS)
    ):
        raise ValueError("incomplete finalist checks")
    for evidence, count in (
        (run.read(out / "preflight/native.json")["causality"], 12),
        (run.read(out / "preflight/fx_causality.json"), 240),
        (run.read(folder / "full_prefix.json"), 40 * len(run.causal._CUTS)),
    ):
        if len(evidence) != count or any(r["diffs"] for r in evidence):
            raise ValueError("incomplete or changed price prefix")
    return lock, receipt


def native_replay(folder, split, anchors):
    check_native(anchors["base"], anchors["stress"])
    count, base, stress = CONTROLS[split]
    if len(anchors["base"]) != count or any(
        round(sum(t.net for t in anchors[c]), 2) != amount
        for c, amount in (("base", base), ("stress", stress))
    ):
        raise ValueError("R8 control changed")
    path = folder / f"{split}_native.json"
    if (
        (folder / f"{split}_blocked.json").exists()
        or not path.exists()
        or not run.read(path)["matched"]
    ):
        return False
    proof = run.read(path)
    if (
        proof["expected"] != count
        or proof["observed"] != count
        or proof["differences"]
        or any(not close(proof[c], sum(t.net for t in anchors[c])) for c in run.SCENARIOS)
    ):
        raise ValueError("native proof differs from R8")
    return True


def check_rates(rates):
    for pair, side in product(FX, ("1", "-1")):
        base = rates["base"][pair][side]
        if not math.isfinite(base) or not close(run.STRESS.swap(base), rates["stress"][pair][side]):
            raise ValueError("FX rate mismatch")


def check_trace(events, codes, trace, limit, arm, record):
    """Cross-check every center decision against the strictly earlier settled prefix."""
    t = trace["t"]
    chosen = codes == 0
    gold = trace["sym"] == 2
    if (
        np.any(np.diff(t) < 0)
        or t.shape != codes.shape
        or any(
            not np.array_equal(trace[k][chosen], events[k])
            for k in ("t", "sym", "side", "risk", "invalid")
        )
        or not np.isin(t[gold & (codes == 11)], t[gold & chosen]).all()
        or (gold & (codes == 10)).any()
        or len({week(int(a)) for a in t[codes == 5]}) != record["affordable_reject_weeks"]
        or (trace["risk"][chosen] < trace["original"][chosen]).sum() != record["downshift"]
    ):
        raise ValueError("chosen ledger, gold priority or rejection discrepancy")
    settled = events["known"].searchsorted(t, side="left")

    def balances(masked):
        curve = np.cumsum(np.r_[400.0, masked])
        return curve[settled], np.maximum.accumulate(curve)[settled]

    cash, peak = balances(events["net"])
    fx, high = balances(np.where(events["sym"] == 2, 0, events["net"]))
    dd = 1 - cash / peak
    floor = (100 - limit) / 100
    sleeve = np.where(gold, cash, fx)
    headroom = np.minimum(cash - floor * peak, sleeve - floor * np.where(gold, peak, high))
    room = (
        np.maximum(
            0,
            np.minimum(
                np.maximum(0.01, 0.04 - 0.03 * dd / 0.12) * np.minimum(cash, sleeve), headroom
            ),
        )
        / 1.25
    )
    tiers = np.zeros(len(t), dtype=int)
    if arm == "reserve":
        level = np.maximum(dd, 1 - fx / high)
        span = min(limit, 15) / 100
        tiers[~gold] = (level[~gold] >= span / 3).astype(int) + (level[~gold] >= 2 * span / 3)
        room[~gold] = np.minimum(room[~gold], np.maximum(0, headroom[~gold]) / 2.5)
    expected = dict(cash=cash, peak=peak, fx=fx, high=high, room=room, tier=tiers)
    if (
        any(not np.allclose(v, trace[k], rtol=0, atol=1e-10) for k, v in expected.items())
        or ((codes == 5) & (trace["invalid"] == 0) & (trace["risk"] <= room)).any()
    ):
        raise ValueError("drawdown budget, settlement timing or profile discrepancy")


def read_ledgers(out, lock, integrated):
    folder = out / "audit"
    books, records, weeks, attribution = {}, [], [], []
    rates = run.read(folder / "swap_rates.json")
    check_rates(rates)
    native_ok = True

    def store(split, book, case, scale, path, original=None, events=None):
        key = split, book, case, scale
        if key in books:
            raise ValueError("duplicate cell")
        validate(path, split, book in ("5751", "5751+B"))
        result, bins = stats(path, split)
        if original is not None:
            for k, v in result.items():
                if v is None and original[k] is None:
                    continue
                if v is None or original[k] is None or not close(v, original[k]):
                    raise ValueError(f"ledger mismatch {key} {k}")
            codes = (
                np.load(folder / f"{split}_{book}_{case}_reasons.npy", allow_pickle=False)
                if scale == 1
                else None
            )
            check_reasons(original, len(path), codes)
            if scale == 1:
                result.update(sensitivity(result["dd_pct"], original))
                with np.load(
                    folder / f"{split}_{book}_{case}_decisions.npz", allow_pickle=False
                ) as trace:
                    check_trace(
                        events, codes, dict(trace), lock["choice"]["dd_pct"], lock["arm"], original
                    )
            result.update(
                {
                    k: original[k]
                    for k in (
                        "opportunities",
                        "affordable_reject_weeks",
                        "downshift",
                        "stale_time_marks",
                    )
                    if k in original
                }
            )
        books[key] = path
        records.append(dict(split=split, book=book, case=case, scale=scale, **result))
        if scale == 1:
            weeks.extend(dict(split=split, book=book, case=case, **b) for b in bins)

    for split in WINDOWS:
        anchors = {
            c: [Trade(**t) for t in run.read(folder / f"{split}_5751_{c}.json")]
            for c in run.SCENARIOS
        }
        native_ok &= native_replay(folder, split, anchors)
        for case, trades in anchors.items():
            store(split, "5751", case, 1, trades)
        groups = ("fx", "joint") if split == "is" or integrated else ("fx",)
        if "joint" not in groups and any(folder.glob(f"{split}_*oint*")):
            raise ValueError("reserved Joint evidence despite veto")
        for group in groups:
            for row in run.read(folder / f"{split}_{group}.json")["records"]:
                book, case, scale = row["book"], row["case"], row["scale"]
                if (
                    row["split"] != split
                    or book not in (("Joint",) if group == "joint" else ("FX", *FX))
                    or case not in run.SCENARIOS
                ):
                    raise ValueError("unknown ledger")
                code = round(100 * scale)
                x = np.load(folder / f"{split}_{book}_{case}_{code}.npy", allow_pickle=False)
                check_admissions(x, book, lock["choice"], lock["arm"], rates[case])
                trades = ev.trades(x)
                store(split, book, case, scale, trades, row, x)
                if book == "Joint":
                    gold = np.load(folder / f"{split}_gold_{case}.npy", allow_pickle=False)
                    accepted = x[x["sym"] == 2]
                    if not np.isin(accepted, gold).all():
                        raise ValueError("gold entry absent from full candidate stream")
                    added = [t for t in trades if t.symbol != "5751"]
                    store(split, "B_portfolio", case, scale, added)
                    store(split, "5751+B", case, scale, anchors[case] + added)
                if scale == 1:
                    for s, sym in product(np.unique(x["session"]), np.unique(x["sym"])):
                        leg = x[(x["sym"] == sym) & (x["session"] == s)]
                        if len(leg):
                            attribution.append(
                                dict(
                                    split=split,
                                    book=book,
                                    case=case,
                                    session=("Tokyo", "London", "New York", "Gold")[s],
                                    symbol=re.SYMS[sym],
                                    trades=len(leg),
                                    net=float(leg["net"].sum()),
                                    swap=float(leg["swap"].sum()),
                                )
                            )
    if set(books) != expected_keys(integrated):
        raise ValueError("missing audit cells")
    return books, records, pd.DataFrame(weeks), pd.DataFrame(attribution), native_ok


def annual_and_growth(books, integrated):
    years, scaled, positive = [], [], {}
    for book, case in product(STANDALONE + (PORTFOLIO if integrated else ()), run.SCENARIOS):
        main = books["is", book, case, 1] + books["oos", book, case, 1]
        sensitivity = compound(main)
        legacy = strict_compound(main, False)
        strict = strict_compound(main, True)
        if any(not close(legacy[k], v) for k, v in sensitivity.items()):
            raise ValueError("R19 discrepancy")
        scaled.append(
            dict(
                book=book,
                case=case,
                **sensitivity,
                strict_end=strict["end"],
                strict_dd=strict["dd_pct"],
                strict_trades=strict["trades"],
                ties=strict["ties"],
                r8_risk_missing=book in ("5751", "5751+B"),
            )
        )
        values = Counter()
        for t in books["holdout", book, case, 1] + main:
            values[pd.Timestamp(t.exit_ns, unit="ns", tz="UTC").year] += t.net
        positive[book, case] = 0
        for year in range(2011, 2027):
            net = round(values[year], 2)
            years.append(dict(book=book, case=case, year=year, net=net))
            positive[book, case] += int(net > 0)
    if positive["5751", "base"] != 11:
        raise ValueError("R8 annual parity")
    return positive, pd.DataFrame(years), pd.DataFrame(scaled)


def weekly_reports(weekly_df, integrated):
    merged = weekly_df.groupby(["book", "case", "monday_utc"], as_index=False)[
        ["net", "trades"]
    ].sum()
    merged["status"] = np.select(
        [merged.trades == 0, merged.net > 0.005, merged.net < -0.005],
        ["empty", "win", "loss"],
        default="flat",
    )
    for (book, _), frame in merged.groupby(["book", "case"]):
        if len(frame) != (828 if book in STANDALONE or integrated else 314):
            raise ValueError("merged calendar")
    deltas = []
    for split, case in product(WINDOWS if integrated else ("is",), run.SCENARIOS):
        w = weekly_df.loc[(weekly_df.split == split) & (weekly_df.case == case)]
        by_week = w.pivot(index="monday_utc", columns="book", values="net")
        deltas.append(
            dict(split=split, case=case, **displacement(by_week["5751"], by_week["Joint"]))
        )
    return merged, deltas


def gate_failures(records, positive, lock, integrated, native_ok, proof):
    m = {(r["split"], r["book"], r["case"], r["scale"]): r for r in records}
    failures = leg_failures([r for r in records if r["book"] == "B_portfolio"])
    if not lock["is_pass"]:
        failures.append("Failed IS lock is permanently diagnostic")
    if not integrated:
        failures.append("Joint, B_portfolio and additive reserved windows untested")
    if not native_ok:
        failures.append("Incomplete native reconstruction")
    for field in ("early", "recent"):
        if proof[field] <= 0:
            failures.append(f"FX is stress {field} block")
    for split in WINDOWS:
        anchor = m[split, "5751", "base", 1]
        joint = integrated or split == "is"
        for case in run.SCENARIOS:
            fx = m[split, "FX", case, 1]
            if fx["net"] <= 0:
                failures.append(f"FX {split} {case} nonpositive")
            if fx["late"] or fx["charged"]:
                failures.append(f"FX {split} {case} flat deadline or carry")
            for b in ("FX", "Joint") if joint else ("FX",):
                current = m[split, b, case, 1]
                if current["dd_pct"] > 15:
                    failures.append(f"{b} {split} {case} DD >15%")
                if (b == "Joint" or not integrated) and not current["perfect"]:
                    failures.append(
                        f"{b} {split} {case} weeks {current['wins']}/{current['total']}"
                    )
        for scale in run.grid.SCALES:
            if scale != 100 and m[split, "FX", "base", scale / 100]["net"] <= 0:
                failures.append(f"FX {split} Base scale {scale}")
        compare = ("Joint", "5751+B") if joint else ()
        if not integrated:
            compare += ("FX",)
        for b in compare:
            cur = m[split, b, "base", 1]
            for field in ("wins", "net"):
                if cur[field] <= anchor[field]:
                    failures.append(f"{b} {split} Base {field} not higher")
            if b != "5751+B" and cur["dd_pct"] >= anchor["dd_pct"]:
                failures.append(f"{b} {split} Base DD not lower")
            if cur["dd_pct"] > 22:
                failures.append(f"{b} {split} legacy DD")
    for book in ("Joint", "5751+B") if integrated else ("FX",):
        if positive[book, "base"] < 11:
            failures.append(f"{book} positive years below 11")
    return failures


def verify(out):
    lock, receipt = sealed(out)
    integrated = receipt["integrated"]
    books, records, weeks, attribution, native_ok = read_ledgers(out, lock, integrated)
    proof = run.read(out / "audit/integration.json")
    subset = books["is", "FX", "stress", 1]
    centers = [sum(t.net for t in books[s, "FX", c, 1]) for s, c in product(WINDOWS, run.SCENARIOS)]
    cut = pd.Timestamp("2019-01-01", tz="UTC").value
    allowed = check_integration(
        proof,
        centers,
        sum(t.net for t in subset if t.exit_ns < cut),
        sum(t.net for t in subset if t.exit_ns >= cut),
    )
    if receipt["native_parity"] is not native_ok or integrated is not (allowed and native_ok):
        raise ValueError("wrong integration branch")
    positive, annual, growth = annual_and_growth(books, integrated)
    merged, deltas = weekly_reports(weeks, integrated)
    failures = gate_failures(records, positive, lock, integrated, native_ok, proof)
    frames = dict(
        comparison=pd.DataFrame(records),
        weekly=weeks,
        unique_weeks=merged,
        yearly=annual,
        compounding=growth,
        attribution=attribution,
        displacement=pd.DataFrame(deltas),
    )
    for name, frame in frames.items():
        target = out / f"{name}.csv"
        if target.is_symlink():
            raise ValueError("aliased output")
        frame.to_csv(target, index=False)
    result = decision(lock["is_pass"], integrated, failures)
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
        integration=proof,
        integrated=integrated,
        annual={f"{b}/{c}": int(v) for (b, c), v in positive.items()},
        paired_weeks=deltas,
        sha256=digest(out / "comparison.csv"),
        tables={name: digest(out / f"{name}.csv") for name in frames},
        audit_sha256=digest(out / "audit_complete.json"),
    )
    run.dump(out / "verdict.json", verdict)
    print(result, len(books), "cells", len(weeks), "split-week records", len(failures), "failures")
    return verdict


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    verify(parser.parse_args().out)
