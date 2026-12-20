"""Verify and summarize the sealed R29 rejection branch without loading market data."""

import argparse
from collections import Counter
from pathlib import Path
import math
import json
import numpy as np
import pandas as pd

from . import run_harvest_r29 as run, r29_evidence as ev
from .harvest_r29_data import digest, ROOT
from .harvest_r21 import score, Trade, compound, HOUR
from .harvest_r24_weekly import weekly
from .verify_harvest_r24 import compound as strict_compound
from .weekly_challengers import split_bounds
from .run_harvest_r24 import leg_failures


def check_files(root, pins):
    for k, h in pins.items():
        p = root / k
        if p.is_symlink() or digest(p) != h:
            raise ValueError(f"seal mismatch {k}")


def validate(path, split, overlap=False):
    lo, hi = split_bounds(split)
    previous = -1
    for trade in path:
        if not lo.value <= trade.entry_ns <= trade.exit_ns < hi.value or not all(
            math.isfinite(v) for v in (trade.risk, trade.net, trade.swap)
        ):
            raise ValueError("invalid trade")
        if not overlap and trade.entry_ns < previous:
            raise ValueError("overlap")
        previous = trade.exit_ns + HOUR // 2


def displacement(a, b):
    x, y = np.array(a), np.array(b)
    result = {}
    for name, mask in [
        ("retained", (x > 0.005) & (y > 0.005)),
        ("lost", (x > 0.005) & (y <= 0.005)),
        ("added", (x <= 0.005) & (y > 0.005)),
        ("other", (x <= 0.005) & (y <= 0.005)),
    ]:
        result[name] = int(mask.sum())
        result[name + "_usd"] = float((y - x)[mask].sum())
    return result


def diagnostic_tables(out, lock):
    from .harvest_r29_scoring import allowance

    run.initialize(out)
    counts, controls, stops = [], [], []
    i = lock["setting_id"]
    raw = run.shards.read_shard(out, i, digest(out / "registration.json"))
    for j, (fx, gold, base) in enumerate(run.batches(i)):
        scale, case = run.SLICES[j]
        if scale != 100:
            continue
        rows = run.replay.merge(fx, gold)
        codes = np.load(out / f"audit/is_Joint_{case}_{scale}_reasons.npy", allow_pickle=False)
        chosen = rows[(codes == 0) & (rows["sym"] == 2)]
        counts.append(
            dict(
                case=case,
                signals=len(gold),
                retained=len(set(base["t"]) & set(chosen["t"])),
                extra=len(set(chosen["t"]) - set(base["t"])),
                **dict(Counter(run.replay.SKIPS[x] for x in codes[rows["sym"] == 2])),
            )
        )
        for k, config in enumerate(run.grid.configs(i)):
            if config.dd_pct != lock["choice"]["dd_pct"] or config.book != "Joint":
                continue
            ids, why = run.replay.reference(rows, *run.params(i, k))
            net = rows["net"][ids].sum()
            if abs(raw["net"][k * 10 + j] - net) > 1e-8:
                raise ValueError("scalar branch disagreement")
            controls.append(
                dict(
                    **config._asdict(),
                    case=case,
                    net=net,
                    wins=int(raw["wins"][k * 10 + j]),
                    dd=raw["dd_pct"][k * 10 + j],
                    changed_admissions=int(((why == 0) != (codes == 0)).sum()),
                )
            )
        for split in ("is", "oos", "holdout"):
            admitted = np.load(out / f"audit/{split}_FX_{case}_100.npy", allow_pickle=False)
            why = np.load(out / f"audit/{split}_FX_{case}_reasons.npy", allow_pickle=False)
            cash = peak = 400.0
            for x in admitted["net"]:
                cash += x
                peak = max(peak, cash)
            rest = why[np.flatnonzero(why == 0)[-1] + 1 :]
            stops.append(
                dict(
                    split=split,
                    case=case,
                    last_exit=pd.Timestamp(admitted["ex"][-1], tz="UTC").isoformat(),
                    cash=cash,
                    peak=peak,
                    remaining_usd=allowance(cash, peak, cash, peak, lock["choice"]["dd_pct"]),
                    remaining_signals=len(rest),
                    cap_after_last=int((rest == 5).sum()),
                    all_cap=int((why == 5).sum()),
                )
            )
    for name, records in (
        ("gold_decisions", counts),
        ("is_controls", controls),
        ("capacity", stops),
    ):
        pd.DataFrame(records).to_csv(out / f"{name}.csv", index=False)


def verify(out):
    receipt = run.read(out / "audit_complete.json")
    folder = out / "audit"
    lock = run.read(out / "lock.json")
    global_marker = out.parent / "weekly-harvest-r29-control/audit_started.json"
    local = out / "audit_started.json"
    if local.read_bytes() != global_marker.read_bytes() or run.read(local)["lock_sha256"] != digest(
        out / "lock.json"
    ):
        raise ValueError("broken audit claim")
    check_files(out, lock["evidence"])
    check_files(ROOT, lock["audit_code"])
    check_files(folder, receipt["files"])
    check_files(out, run.read(out / "views.json"))
    if set(receipt["files"]) != {p.name for p in folder.iterdir()}:
        raise ValueError("extra evidence")
    if receipt["integrated"] or receipt["research_pass_possible"] or lock["is_pass"]:
        raise ValueError("requires promotion verifier")
    pin = run.read(out / "registration.json")["manifest"]
    for p in (
        *Path(__file__).parent.glob("*harvest_r29*.py"),
        *(ROOT / "tests").glob("*harvest_r29*.py"),
    ):
        if pin["sources"][p.name] != digest(p):
            raise ValueError("source drift")
    checks = run.read(out / "selection/parity.json")
    if len(checks) != 100 or any(
        r["diffs"]
        for name in (folder / "full_prefix.json", out / "preflight/fx_causality.json")
        for r in run.read(name)
    ):
        raise ValueError("prefix or parity failure")
    books = {}
    rows = []
    weekly_rows = []
    scaled = []
    attribution = []
    gates = []
    windows = ("is", "oos", "holdout")

    def store(split, book, case, scale, path, original=None):
        key = (split, book, case, scale)
        if key in books:
            raise ValueError("duplicate key")
        validate(path, split, book in ("5751+B", "5751"))
        books[key] = path
        bounds = split_bounds(split)
        counts, detail = weekly(path, *bounds)
        stats = {**score(path, *bounds), **counts}
        if counts["total"] != {"is": 314, "oos": 307, "holdout": 209}[split]:
            raise ValueError("calendar")
        if original:
            for k, v in stats.items():
                if v is None and original[k] is None:
                    continue
                if not math.isclose(original[k], v, abs_tol=1e-8, rel_tol=0):
                    raise ValueError(f"{key} {k}")
            if sum(original["skips"].values()) != original["opportunities"] or original[
                "skips"
            ].get("chosen", 0) != len(path):
                raise ValueError("rejection totals")
            for k in (
                "mark_dd",
                "mark_samples",
                "missing_steps",
                "equity",
                "opportunities",
                "affordable_reject_weeks",
            ):
                if k in original:
                    stats[k] = original[k]
        rows.append(dict(split=split, book=book, case=case, scale=scale, **stats))
        if scale == 1:
            weekly_rows.extend(dict(split=split, book=book, case=case, **d) for d in detail)

    for split in windows:
        for case in run.SCENARIOS:
            path = [Trade(**t) for t in run.read(folder / f"{split}_5751_{case}.json")]
            store(split, "5751", case, 1, path)
        for group in ("fx", "joint") if split == "is" else ("fx",):
            for r in run.read(folder / f"{split}_{group}.json")["records"]:
                book, case, scale = r["book"], r["case"], r["scale"]
                code = round(scale * 100)
                x = np.load(folder / f"{split}_{book}_{case}_{code}.npy", allow_pickle=False)
                trades = ev.trades(x)
                store(split, book, case, scale, trades, r)
                if book == "Joint":
                    added = [t for t in trades if t.symbol != "5751"]
                    store(split, "B_portfolio", case, scale, added)
                    store(split, "5751+B", case, scale, books[split, "5751", case, 1] + added)
                if scale == 1:
                    for s in np.unique(x["session"]):
                        for sym in np.unique(x["sym"]):
                            leg = x[(x["sym"] == sym) & (x["session"] == s)]
                            if not len(leg):
                                continue
                            attribution.append(
                                dict(
                                    split=split,
                                    book=book,
                                    case=case,
                                    session=("Tokyo", "London", "New York", "Gold")[s],
                                    symbol=run.replay.SYMS[sym],
                                    trades=len(leg),
                                    net=float(leg["net"].sum()),
                                )
                            )
    table = pd.DataFrame(rows)
    weekly_df = pd.DataFrame(weekly_rows)
    if len(books) != 78 or len(weekly_rows) != 4 * 830 * 2 + 3 * 314 * 2:
        raise ValueError("missing evidence")
    merged = weekly_df.groupby(["book", "case", "monday_utc"], as_index=False)[
        ["net", "trades"]
    ].sum()
    merged["status"] = np.select(
        [merged.trades == 0, merged.net > 0.005, merged.net < -0.005],
        ["empty", "win", "loss"],
        default="flat",
    )
    years = []
    for book in ("FX", "5751", "EURUSD", "USDJPY"):
        for case in run.SCENARIOS:
            combined = books["is", book, case, 1] + books["oos", book, case, 1]
            sensitivity = compound(combined)
            legacy = strict_compound(combined, False)
            strict = strict_compound(combined, True)
            if any(abs(legacy[k] - v) > 1e-8 for k, v in sensitivity.items()):
                raise ValueError("R19 discrepancy")
            scaled.append(
                dict(
                    book=book,
                    case=case,
                    **sensitivity,
                    strict_end=strict["end"],
                    strict_dd=strict["dd_pct"],
                    ties=strict["ties"],
                )
            )
            path = books["holdout", book, case, 1] + combined
            for year in range(2011, 2027):
                net = sum(
                    t.net for t in path if pd.Timestamp(t.exit_ns, unit="ns", tz="UTC").year == year
                )
                years.append(dict(book=book, case=case, year=year, net=round(net, 2)))
    annual = pd.DataFrame(years)
    positive = annual.loc[annual.net > 0].groupby(["book", "case"]).size()
    if positive["5751", "base"] != 11:
        raise ValueError("R8 annual parity")
    m = {(r["split"], r["book"], r["case"], r["scale"]): r for r in rows}
    controls = {"is": (347.24, 295.27), "oos": (3094.32, 3016.06), "holdout": (149.73, 116.54)}
    for split in windows:
        base = m[split, "5751", "base", 1]
        for case, amount in zip(run.SCENARIOS, controls[split], strict=True):
            if round(m[split, "5751", case, 1]["net"], 2) != amount:
                raise ValueError("anchor parity")
            fx = m[split, "FX", case, 1]
            for check, ok in (
                ("positive_center", fx["net"] > 0),
                ("dd15", fx["dd_pct"] <= 15),
                ("flat", not (fx["late"] or fx["charged"])),
                ("perfect_weeks", fx["perfect"]),
            ):
                if not ok:
                    gates.append(f"FX {split} {case} {check}")
        for s in run.grid.SCALES:
            if m[split, "FX", "base", s / 100]["net"] <= 0:
                gates.append(f"FX {split} Base scale {s}")
        for b in ("FX", "Joint", "5751+B") if split == "is" else ("FX",):
            cur = m[split, b, "base", 1]
            for field in ("wins", "net"):
                if cur[field] <= base[field]:
                    gates.append(f"{b} {split} Base {field} not higher")
            if b != "5751+B" and cur["dd_pct"] >= base["dd_pct"]:
                gates.append(f"{b} {split} Base DD not lower")
            if cur["dd_pct"] > 22:
                gates.append(f"{b} {split} legacy DD")
    for case in run.SCENARIOS:
        if not m["is", "Joint", case, 1]["perfect"]:
            gates.append(f"Joint is {case} weekly")
        if m["is", "Joint", case, 1]["dd_pct"] > 15:
            gates.append(f"Joint is {case} DD")
    if positive["FX", "base"] < 11:
        gates.append("FX positive years below 11")
    gates.extend(leg_failures([r for r in rows if r["book"] == "B_portfolio"]))
    sections = run.read(folder / "integration.json")
    if sections["economic_permission"] or sections["positive_centers"] != sum(
        m[s, "FX", c, 1]["net"] > 0 for s in windows for c in run.SCENARIOS
    ):
        raise ValueError("standalone prerequisite")
    gates.append("Joint, B_portfolio and additive reserved windows untested")
    if (folder / "oos_blocked.json").exists():
        gates.append("OOS native reconstruction blocked")
    diagnostic_tables(out, lock)
    for book in ("FX", "5751"):
        for case in run.SCENARIOS:
            if len(merged[(merged.book == book) & (merged.case == case)]) != 828:
                raise ValueError("merged calendar")
    displacement_rows = []
    for case in run.SCENARIOS:
        w = weekly_df.loc[(weekly_df.split == "is") & (weekly_df.case == case)]

        def select(name):
            return w.loc[w.book == name].sort_values("monday_utc").net.values

        displacement_rows.append(dict(case=case, **displacement(select("5751"), select("Joint"))))
    for name, frame in (
        ("comparison", table),
        ("weekly", weekly_df),
        ("unique_weeks", merged),
        ("yearly", annual),
        ("compounding", pd.DataFrame(scaled)),
        ("attribution", pd.DataFrame(attribution)),
        ("displacement", pd.DataFrame(displacement_rows)),
    ):
        frame.to_csv(out / f"{name}.csv", index=False)
    verdict = dict(
        decision="NO_PROMOTION",
        eligible_for_replacement=False,
        cost="COST_INCONCLUSIVE",
        live_promotion="BLOCKED",
        failures=gates,
        cells=len(books),
        split_weeks=len(weekly_rows),
        native_replay=receipt["native_parity"],
        is_choice=lock["choice"],
        integration=sections,
        annual={f"{b}/{c}": int(v) for (b, c), v in positive.items()},
        paired_weeks=displacement_rows,
        sha256=digest(out / "comparison.csv"),
    )
    run.dump(out / "verdict.json", verdict)
    print(json.dumps(verdict, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    verify(parser.parse_args().out)
