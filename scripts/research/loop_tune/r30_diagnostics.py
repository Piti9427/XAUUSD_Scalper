"""R30 post-selection attribution. Read only sealed events and IS tables, never raw quotes."""

from collections import Counter

import numpy as np
import pandas as pd

from . import r30_saved as saved
from . import r30_selection as sel
from .run_harvest_r30 import DEFAULT, en, grid, prior, read, dump, digest, fingerprint


def opposite(i, c):
    cfg = grid.configs(i)[c]
    return grid.configs(i).index(
        cfg._replace(weekly_policy="continuation" if cfg.weekly_policy == "lock" else "lock")
    )


def affordability(data, codes):
    """Would the unadjusted geometry fail at the same actual decision budget?"""
    return (
        (data["sym"] != 2)
        & (codes == 0)
        & (data["original_invalid"] == 0)
        & (data["risk"] <= data["room"])
        & (data["original"] > data["room"])
    )


def paired_weeks(native, win, trades, fx, net):
    quiet = native == 0
    only = quiet & (trades == fx) & (fx > 0)
    return dict(
        empty_native=int(quiet.sum()),
        joint_win_in_empty=int(win[quiet].sum()),
        fx_only_win_in_empty=int(win[only].sum()),
        fx_only_active_in_empty=int(only.sum()),
        fx_only_net_in_empty=float(net[only].sum()),
    )


def budgets(folder, split, book, case, lock):
    stem = folder / f"{split}_{book}_{case}"
    codes = np.load(str(stem) + "_reasons.npy", allow_pickle=False)
    with np.load(str(stem) + "_decisions.npz", allow_pickle=False) as evidence:
        d = dict(evidence)
    rows = np.load(str(stem) + "_100.npy", allow_pickle=False)
    admitted = codes == 0
    selected = rows["sym"] != 2
    fx = rows[selected]
    dd = 100 * np.maximum(1 - d["cash"] / d["peak"], 1 - d["fx"] / d["high"])
    reduced = (d["risk"] < d["original"])[admitted] & selected
    fit = affordability(d, codes)[admitted]
    first = np.flatnonzero(selected)
    last = fx["ex"][-1] if len(fx) else -1
    tail = (d["t"] > last) & (d["sym"] != 2)
    limit = lock["choice"]["dd_pct"]
    cash = np.cumsum(np.r_[400.0, rows["net"]])
    sleeve = np.cumsum(np.r_[400.0, fx["net"]])
    room = en.room(cash[-1], cash.max(), sleeve[-1], sleeve.max(), limit, lock["arm"] == "reserve")
    if not np.array_equal(rows["t"], d["t"][admitted]) or np.any(fit & ~reduced):
        raise ValueError("unmatched geometry")
    info = dict(split=split, book=book, case=case)
    levels = []
    for low, hi in ((0, 5), (5, 10), (10, 12), (12, np.inf)):
        mask = (dd >= low) & (dd < hi) & (d["sym"] != 2)
        chosen = mask[admitted]
        levels.append(
            dict(
                **info,
                from_dd=low,
                opportunities=mask.sum(),
                trades=chosen.sum(),
                rejected_risk=(mask & (codes == 5)).sum(),
                rejected_friction=(mask & (codes == 4)).sum(),
                downshift=(chosen & reduced).sum(),
                newly_affordable=(chosen & fit).sum(),
                net=rows["net"][chosen].sum(),
            )
        )
    if sum(r["trades"] for r in levels) != len(first):
        raise ValueError("drawdown band coverage")
    return dict(
        **info,
        fx_trades=len(fx),
        downshift=reduced.sum(),
        downshift_net=rows["net"][reduced].sum(),
        newly_affordable=fit.sum(),
        newly_affordable_net=rows["net"][fit].sum(),
        dd10_trades=(selected & (dd[admitted] >= 10)).sum(),
        dd12_trades=(selected & (dd[admitted] >= 12)).sum(),
        last_exit=pd.Timestamp(last, unit="ns", tz="UTC").isoformat() if len(fx) else None,
        remaining_usd=room,
        after_exit=tail.sum(),
        cap_after_exit=(tail & (codes == 5)).sum(),
        friction_after_exit=(tail & (codes == 4)).sum(),
        all_cap=((d["sym"] != 2) & (codes == 5)).sum(),
    ), levels


def gold_effects(out, split, case):
    folder = out / "audit"
    rows = np.load(folder / f"{split}_Joint_{case}_100.npy", allow_pickle=False)
    codes = np.load(folder / f"{split}_Joint_{case}_reasons.npy", allow_pickle=False)
    with np.load(folder / f"{split}_Joint_{case}_decisions.npz", allow_pickle=False) as proof:
        d = dict(proof)
    native = read(folder / f"{split}_5751_{case}.json")
    baseline = {(x["entry_ns"], x["side"]): x["net"] for x in native}
    chosen = {(r["t"], r["side"]): r["net"] for r in rows if r["sym"] == 2}
    lookup = {}
    for j in np.flatnonzero(d["sym"] == 2):
        key = d["t"][j], d["side"][j]
        if key in lookup:
            raise ValueError("ambiguous gold attribution")
        lookup[key] = prior.replay.SKIPS[codes[j]]
    keep = chosen.keys() & baseline.keys()
    missing = baseline.keys() - chosen.keys()
    rest = chosen.keys() - baseline.keys()
    summary = dict(
        split=split,
        case=case,
        signals=len(lookup),
        original=len(baseline),
        retained=len(keep),
        extra=len(rest),
        kept_delta=sum(chosen[k] - baseline[k] for k in keep),
        extra_usd=sum(chosen[k] for k in rest),
        foregone_net=sum(baseline[k] for k in missing),
        gold_usd=sum(chosen.values()),
        fx_usd=rows["net"][rows["sym"] != 2].sum(),
        **dict(Counter(lookup.values())),
    )
    reasons = []
    for reason in sorted(set(lookup.values()) | {"no_strict_signal"}):
        dropped = [k for k in missing if lookup.get(k, "no_strict_signal") == reason]
        if dropped:
            reasons.append(
                dict(
                    split=split,
                    case=case,
                    reason=reason,
                    original_trades=len(dropped),
                    native_net=sum(baseline[k] for k in dropped),
                )
            )
    if not np.isclose(
        summary["kept_delta"] + summary["extra_usd"] - summary["foregone_net"],
        summary["gold_usd"] - sum(baseline.values()),
        rtol=0,
        atol=1e-8,
    ):
        raise ValueError("gold attribution mismatch")
    return summary, reasons


def matched(out, lock):
    """Only the locked IS schedule and its existing same-grid controls. No reranking."""
    i, c = lock["setting_id"], lock["config_id"]
    prior.initialize(out)
    records = []
    for arm in en.ARMS:
        raw = prior.shards.read_shard(out / arm, i, fingerprint(out, arm))
        if (
            read(out / arm / "shards" / f"{i:04}" / "complete.json")["digest"]
            != read(out / arm / "sweep.json")["digests"][i]
        ):
            raise ValueError("control shard changed")
        for j, (fx, joint, base) in enumerate(en.batches(i)):
            scale, case = prior.SLICES[j]
            if scale != 100:
                continue
            for cfg, stack in ((sel.pair(i, c), fx), (c, joint), (opposite(i, c), joint)):
                params = prior.params(i, cfg)
                expected = {k: v[10 * cfg + j] for k, v in raw.items()}
                ids, codes, tiers, *_ = sel.check_path(stack, params, arm == "reserve", expected)
                rows = stack[tiers[ids], ids]
                sel.reconcile(rows, base, codes, expected)
                records.append(
                    dict(
                        arm=arm,
                        case=case,
                        **{
                            ("limit" if k == "dd_pct" else k): v
                            for k, v in sel.ev.labels(i, cfg).items()
                        },
                        retained=len(set(base["t"]) & set(rows["t"][rows["sym"] == 2])),
                        **{
                            k: expected[k]
                            for k in (
                                "net",
                                "wins",
                                "dd_pct",
                                "fx_trades",
                                "fx_net",
                                "gold_selected",
                                "gold_net",
                                "downshift",
                                "eligible_gold_contests",
                                "risk_reject_fx",
                            )
                        },
                    )
                )
    return records


def funnel(out):
    rank = pd.read_parquet(out / "selection/joint.parquet")
    records = []
    for arm, x in rank.loc[rank.eligible].groupby("arm"):
        for key in (
            "eligible",
            "blocks",
            "fx_centers",
            "fx_stability",
            "safety",
            "actual_fx",
            "higher_net",
            "native",
            "weekly",
        ):
            if key != "eligible":
                x = x[x["gate_" + key]]
            records.append(
                dict(
                    arm=arm,
                    gate=key,
                    count=len(x),
                    max_base=x.base_net.max(),
                    max_worst_wins=x.min_wins.max(),
                    max_base_wins=x.base_wins.max(),
                )
            )
    return records


def write(out=DEFAULT):
    lock, receipt = saved.sealed(out)
    verdict = read(out / "verdict.json")
    saved.check_files(out, {k + ".csv": v for k, v in verdict["tables"].items()})
    weekly = pd.read_csv(out / "weekly.csv", float_precision="round_trip")
    frames = dict(
        capacity=[],
        dd_bands=[],
        gold_decisions=[],
        lost_gold=[],
        quiet_weeks=[],
        controls=matched(out, lock),
        funnel=funnel(out),
    )
    for split in saved.WINDOWS:
        for case in prior.SCENARIOS:
            joint = split == "is" or receipt["integrated"]
            for book in ("FX", "Joint") if joint else ("FX",):
                summary, levels = budgets(out / "audit", split, book, case, lock)
                frames["capacity"].append(summary)
                frames["dd_bands"].extend(levels)
            if joint:
                effects, dropped = gold_effects(out, split, case)
                frames["gold_decisions"].append(effects)
                frames["lost_gold"].extend(dropped)
                w = weekly[(weekly.split == split) & (weekly.case == case)]
                trades = w.pivot(index="monday_utc", columns="book", values="trades")
                net = w.pivot(index="monday_utc", columns="book", values="net")
                changes = paired_weeks(
                    trades["5751"], net.Joint > 0.005, trades.Joint, trades.B_portfolio, net.Joint
                )
                frames["quiet_weeks"].append(dict(split=split, case=case, **changes))
    for name, records in frames.items():
        pd.DataFrame(records).to_csv(out / f"{name}.csv", index=False)
    dump(out / "diagnostics.json", {name: digest(out / f"{name}.csv") for name in frames})
    print("Verified", sum(map(len, frames.values())), "diagnostic rows")


if __name__ == "__main__":
    write()
