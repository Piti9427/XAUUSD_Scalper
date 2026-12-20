"""Explain R31 results using only sealed IS decisions and saved audit ledgers."""

import numpy as np
import pandas as pd

from . import r31_saved as saved, r31_joint as joint, r31_selection as sel
from . import r31_screen as sc, r31_account as scalar, r31_attribution as attr
from .r31_screen import OUT, read, dump, digest, prior, en
from .r30_diagnostics import budgets
from .harvest_r21 import week


def names(arm, regime):
    return en.ARMS[arm], sc.REGIMES[regime]


def exit_coverage(frame, candidates):
    """Ex-post upper bound only. Positive weeks require at least one profitable exit."""
    frame = frame.copy()
    weeks = frame.monday_utc.map(lambda t: week(pd.Timestamp(t, tz="UTC").value))
    valid = candidates[candidates["invalid"] == 0]
    exits = week(valid["ex"])
    if not weeks.is_unique or not set(exits).issubset(weeks):
        raise ValueError("candidate outside week calendar")
    for key, values in (("candidates", exits), ("profitable", exits[valid["net"] > 0])):
        counts = pd.Series(values).value_counts()
        frame[key] = weeks.map(counts).fillna(0).astype(int)
    if (frame.status.eq("win") & frame.profitable.eq(0)).any():
        raise ValueError("profitable week without a positive exit")
    return frame


def coverage(out, rank, lock):
    # The stronger pair gate leaves one schedule and regime. All its stop tiers coincide.
    group = rank[rank.eligible & rank.can_select & rank.pair_ok]
    settings = set(zip(group.setting_id, group.regime_id, strict=True))
    if settings != {(lock["setting_id"], sc.REGIMES.index(lock["regime"]))}:
        raise ValueError("cannot extend the locked coverage to other settings")
    weeks = pd.read_csv(out / "weekly.csv")
    result = []
    for (scale, case), (source, gold, _) in zip(
        prior.SLICES, sc.streams(lock["setting_id"]), strict=True
    ):
        if scale != 100:
            continue
        fx = sc.subset(source, lock["regime"])
        if not all(np.array_equal(fx[0], tier) for tier in fx[1:]):
            raise ValueError("coverage requires fixed exits for every tier")
        for book, rows in (("FX", fx[0]), ("Joint", np.concatenate((fx[0], gold)))):
            part = weeks[(weeks.split == "is") & (weeks.book == book) & (weeks.case == case)]
            table = exit_coverage(part, rows)
            if len(table) != 314 or (
                book == "Joint" and group[case + "_wins"].max() > table.profitable.gt(0).sum()
            ):
                raise ValueError("unreconciled weekly ceiling")
            result.append(table)
    return pd.concat(result, ignore_index=True)


def fx_changes(old, new, reasons=None):
    """Reconcile historical FX fills. Independent accounts can overlap in time."""
    if any(not s.index.is_unique or not np.isfinite(s).all() for s in (old, new)):
        raise ValueError("invalid FX identities or amounts")
    missing = old[~old.index.isin(new.index)]
    extra = new[~new.index.isin(old.index)]
    reprice = (new - old).sum()
    delta = new.sum() - old.sum()
    if abs(delta - (extra.sum() + reprice - missing.sum())) > 1e-8:
        raise ValueError("unreconciled FX amounts")
    counts = {}
    if reasons is not None:
        if set(new.index) != {k for k, v in reasons.items() if v == "chosen"}:
            raise ValueError("FX decision drift")
        if not set(missing.index).issubset(reasons):
            raise ValueError("missing FX rejection reason")
        for reason in scalar.REASONS[1:]:
            counts["blocked_" + reason] = sum(reasons[k] == reason for k in missing.index)
    return dict(
        original=len(old),
        original_net=old.sum(),
        retained=len(old) - len(missing),
        missing=len(missing),
        missed_gain=missing.clip(lower=0).sum(),
        avoided_loss=-missing.clip(upper=0).sum(),
        reprice=reprice,
        extra=len(extra),
        new_net=extra.sum(),
        result=new.sum(),
        delta=delta,
        **counts,
    )


def fx_ledger_changes(folder):
    """Only center slices store first-block decisions. Leave other counts blank."""
    records = []
    keys = ["t", "sym", "side"]
    for scale, case in prior.SLICES:
        fills = {}
        for book in (*sc.PAIRS, "FX", "Joint"):
            path = folder / f"is_{book}_{case}_{scale}.npy"
            df = pd.DataFrame(np.load(path, allow_pickle=False))
            fills[book] = df[df.sym < 2].set_index(keys)["net"]
        isolated = pd.concat([fills[k] for k in sc.PAIRS])
        for old, target in ((isolated, "FX"), (fills["FX"], "Joint")):
            reasons = None
            if scale == 100:
                base = folder / f"is_{target}_{case}"
                with np.load(str(base) + "_decisions.npz", allow_pickle=False) as trace:
                    ids = list(zip(*(trace[k] for k in keys), strict=True))
                detail = np.load(str(base) + "_detail.npy", allow_pickle=False)
                if len(set(ids)) != len(ids):
                    raise ValueError("duplicate decision")
                reasons = {
                    k: scalar.REASONS[v] for k, v in zip(ids, detail, strict=True) if k[1] < 2
                }
            records.append(
                dict(
                    case=case,
                    scale=scale / 100,
                    target=target,
                    **fx_changes(old, fills[target], reasons),
                )
            )
    return records


def binding(cash, peak, limit, risk):
    """Label the limiting USD budget, never simulate an order without that protection."""
    taper = max(0.01, 0.04 - 0.03 * (1 - cash / peak) / 0.12) * cash / 1.25
    room = max(0, cash - (100 - limit) / 100 * peak) / 1.25
    if risk > 0.1 * cash:
        return "hard_cap"
    if risk <= min(taper, room):
        raise ValueError("affordable gold reported as rejected")
    return "taper" if taper <= room else "dd_room"


def explain_caps(out, lock, case, entries):
    path = out / "audit" / f"is_Joint_{case}"
    with np.load(str(path) + "_decisions.npz", allow_pickle=False) as a:
        trace = dict(a)
    detail = np.load(str(path) + "_detail.npy", allow_pickle=False)
    ids = {
        (int(t), int(d)): j
        for j, (t, d, s) in enumerate(zip(trace["t"], trace["side"], trace["sym"], strict=True))
        if s == 2
    }
    output = []
    for row in entries:
        if row["reason"] != "cap":
            continue
        j = ids[row["entry_ns"], row["side"]]
        if scalar.REASONS[detail[j]] != "cap":
            raise ValueError("first blocker changed")
        cash, peak, risk, room = [trace[k][j] for k in ("cash", "peak", "risk", "room")]
        cause = binding(cash, peak, lock["choice"]["dd_pct"], risk)
        output.append(
            dict(
                case=case,
                entry=row["entry_utc"],
                side=row["side"],
                native_net=row["native_net"],
                cash=cash,
                peak=peak,
                dd_pct=100 * (1 - cash / peak),
                planned_risk=risk,
                permitted_risk=room,
                shortfall=risk - room,
                hard_cap_breached=bool(risk > 0.10 * cash),
                binding=cause,
            )
        )
    return output


def comparisons(rank):
    """Paired effects across the full eligible grid, with no second selection."""
    records = []
    for new in (2, 3):
        for before in (new - 2, 2) if new == 3 else (0,):
            a, b = [
                rank[rank.eligible & (rank.policy == p)].set_index("joint_id").sort_index()
                for p in (before, new)
            ]
            if not a.index.equals(b.index) or not a.index.is_unique:
                raise ValueError("mismatched policies")
            for cost in ("base", "stress"):
                net = b[cost + "_net"] - a[cost + "_net"]
                wins = b[cost + "_wins"] - a[cost + "_wins"]
                dd = b[cost + "_dd"] - a[cost + "_dd"]
                records.append(
                    dict(
                        before=before,
                        after=new,
                        case=cost,
                        accounts=len(a),
                        higher_net=(net > 1e-8).sum(),
                        lower_net=(net < -1e-8).sum(),
                        more_wins=(wins > 0).sum(),
                        fewer_wins=(wins < 0).sum(),
                        lower_dd=(dd < -1e-8).sum(),
                        all_three=((net > 1e-8) & (wins > 0) & (dd < -1e-8)).sum(),
                        median_delta=net.median(),
                        mean_delta=net.mean(),
                    )
                )
    return records


def report(out=OUT):
    lock, receipt = saved.sealed(out)
    saved.old.check_files(
        out, {k + ".csv": v for k, v in read(out / "verdict.json")["tables"].items()}
    )
    prior.initialize(out)
    rank = pd.read_parquet(out / "selection/ranking.parquet")
    data = dict(
        gold_cost=[],
        gold_entries=[],
        gold_summary=[],
        risk_detail=[],
        gold_transitions=[],
        is_policies=[],
        capacity=[],
        dd_bands=[],
        matched_grid=comparisons(rank),
    )
    checks = read(out / "selection/parity.json")
    i, c = lock["setting_id"], lock["fx_id"]
    choice = read(out / "selection/is_verified.json")["leader"]
    for n, (source, gold, anchor) in enumerate(sc.streams(i)):
        scale, case = prior.SLICES[n]
        if scale != 100:
            continue
        fx = sc.subset(source, lock["regime"])
        stack = joint.with_gold(fx, gold)
        cases = []
        for policy in range(4):
            p = joint.common_params(i, c, policy)
            ids, codes, tiers, _, _, reasons = scalar.account(
                stack, p, "is", lock["arm"] == "reserve"
            )
            result = attr.attribute(anchor, stack, ids, codes, tiers, reasons)
            summary, costs, entries = result
            key = dict(split="is", case=case, policy=policy)
            rows = stack[tiers[ids], ids]
            metric = sel.ev.describe(rows, "is")[0]
            (x,) = [
                x
                for x in checks
                if x["place"] == 0
                and x["scale"] == 1
                and x["case"] == case
                and x["book"] == "Joint"
                and x["policy"] == policy
            ]
            if any(
                abs(x[k] - metric[k]) > 1e-8 for k in ("net", "dd_pct", "wins", "losses", "trades")
            ):
                raise ValueError("policy drift")
            if policy == lock["policy"]:
                sealed = np.load(out / f"audit/is_Joint_{case}_100.npy", allow_pickle=False)
                if not np.array_equal(rows, sealed):
                    raise ValueError("IS ledgers differ")
                data["risk_detail"].extend(explain_caps(out, lock, case, entries))
            data["gold_summary"].append(dict(**key, **summary))
            data["gold_cost"].extend(dict(**key, **row) for row in costs)
            data["gold_entries"].extend(dict(**key, **row) for row in entries)
            data["is_policies"].append(
                dict(
                    **key,
                    **metric,
                    retained=summary["retained"],
                    gold=summary["gold_usd"],
                    fx=summary["fx_usd"],
                )
            )
            cases.append(result)
        for before, after in ((0, 2), (1, 3), (2, 3)):
            data["gold_transitions"].extend(
                dict(case=case, before=before, after=after, **row)
                for row in attr.matched(cases[before], cases[after])
            )
    for split in saved.WINDOWS:
        for case in saved.CASES:
            books = [*sc.PAIRS]
            if split in receipt["common_windows"]:
                books.append("FX")
            if split == "is" or receipt["integrated"]:
                books.append("Joint")
            for book in books:
                row, levels = budgets(out / "audit", split, book, case, lock)
                data["capacity"].append(row)
                data["dd_bands"].extend(levels)
    if receipt["integrated"]:
        raise ValueError("additional native entry attributions required before integrated export")
    if len(data["gold_entries"]) != 8 * 128 or len(data["is_policies"]) != 8:
        raise ValueError("missing matched ledger")
    for k, values in data.items():
        pd.DataFrame(values).to_csv(out / f"{k}.csv", index=False)
    funnel = []
    for policy in (2, 3):
        part = rank[rank.can_select & (rank.policy == policy)]
        for gate in (
            "eligible",
            "pair_ok",
            "blocks_fx",
            "stable_fx",
            "safety",
            "actual",
            "native",
            "weekly",
        ):
            part = part[part[gate]]
            funnel.append(
                dict(
                    policy=policy,
                    gate=gate,
                    accounts=len(part),
                    max_net=part.base_net.max(),
                    max_min_wins=part.min_wins.max(),
                    max_base_wins=part.base_wins.max(),
                )
            )
    pd.DataFrame(funnel).to_csv(out / "funnel.csv", index=False)
    dump(
        out / "diagnostics.json",
        dict(
            leader=choice, files={k + ".csv": digest(out / f"{k}.csv") for k in (*data, "funnel")}
        ),
    )
    # This ledger comparison was added after the original diagnostics were sealed.
    changes = out / "fx_changes.csv"
    pd.DataFrame(fx_ledger_changes(out / "audit")).to_csv(changes, index=False)
    dump(
        out / "fx_changes.json",
        dict(audit=digest(out / "audit_complete.json"), files={changes.name: digest(changes)}),
    )
    bounds = out / "exit_coverage.csv"
    coverage(out, rank, lock).to_csv(bounds, index=False)
    dump(out / "exit_coverage.json", dict(files={bounds.name: digest(bounds)}))
    print(
        "Verified", len(data["gold_entries"]), "original gold identities across policies and costs"
    )


if __name__ == "__main__":
    report()
