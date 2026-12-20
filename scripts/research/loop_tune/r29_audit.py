"""Scalar R29 audit. Market inputs are opened only after a single durable claim."""

from collections import Counter, defaultdict
from dataclasses import asdict
from itertools import groupby
from pathlib import Path
import argparse
from zipfile import ZipFile

import numpy as np
import pandas as pd

from . import harvest_r29_replay as re, harvest_r29_grid as grid, harvest_r29_native as native
from . import run_harvest_r29 as run, r29_evidence as ev
from . import harvest_r29_data as data
from .harvest_r29_scoring import allowance, minimum, quality, training
from .harvest_r21 import DAY, HOUR, week, anchor_trades, rollovers
from .harvest_r21_data import load_anchor
from .weekly_challengers import split_bounds
from .verify_harvest_r29 import begin_audit


def observations(rows):
    return [
        (int(r["ex"]), int(r["known"]), int(r["bucket"]), float(r["net"]), float(r["risk"]))
        for r in rows
        if not r["invalid"] and 0 < r["risk"] <= 40.0
    ]


def account(rows, p, split, history=()):
    mode, filt, policy, limit, weekly = p
    lo, hi = split_bounds(split)
    if (
        not len(rows)
        or rows["t"].min() < lo.value
        or rows["ex"].max() >= hi.value
        or np.any(np.diff(rows["t"]) < 0)
        or (history and split != "oos")
        or any(x[0] >= lo.value for x in history)
    ):
        raise ValueError("invalid split history")
    settled = list(history)
    if mode == 1:
        settled.extend(observations(rows))
    peaks = [400.0, 400.0]
    balances = peaks.copy()
    days = set()
    slots = set()
    pnl = defaultdict(float)
    losses = Counter()
    pending = None
    after = last_loss = -1
    entered = []
    skip = np.zeros(len(rows), np.int8)
    snapshots = {}
    for t, items in groupby(range(len(rows)), key=lambda i: int(rows[i]["t"])):
        if pending is not None and pending["known"] < t:
            trade = pending
            ex = int(trade["ex"])
            for leg in range(1 if trade["sym"] == 2 else 2):
                balances[leg] += trade["net"]
                peaks[leg] = max(peaks[leg], balances[leg])
            pnl[week(ex)] += trade["net"]
            if trade["net"] < 0:
                days.add(ex // DAY)
                losses[week(ex)] += 1
                last_loss = ex
            if mode == 2:
                settled.extend(observations([trade]))
            pending = None
            after = ex + HOUR // 2
        year = pd.Timestamp(t, unit="ns", tz="UTC").year
        if year not in snapshots:
            cut = pd.Timestamp(year, 1, 1, tz="UTC").value
            prior = [x for x in settled if max(x[:2]) < cut]
            fit = mode != 0 and (split == "oos" or year >= lo.year + 2)
            adjustments = training(prior, cut) if fit else (0.0,) * 4
            buckets = [sum(x[2] == b for x in prior) for b in range(4)]
            snapshots[year] = dict(fit=fit, counts=buckets, adjustments=adjustments)
        wk = week(t)
        slot = wk if weekly else t // DAY
        options = []
        for i in items:
            r = rows[i]
            metal = r["sym"] == 2
            decision = int(r["decision"])
            if pending is not None or min(t, decision) < after:
                code = 6
            elif t // DAY in days or losses[wk] >= 2 or pnl[wk] >= 15:
                code = 7
            elif (not metal and slot in slots) or (pnl[wk] > 0.005 and (not metal or not policy)):
                code = 8
            elif metal and (
                decision // DAY in days or (r["guard"] and decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r["invalid"]:
                code = int(r["invalid"])
            else:
                leg = 0 if metal else 1
                room = allowance(balances[0], peaks[0], balances[leg], peaks[leg], limit)
                if room <= 0 or r["risk"] > room:
                    code = 5
                else:
                    score = quality(
                        r["stretch"],
                        r["load"],
                        r["est"],
                        room,
                        snapshots[year]["adjustments"][r["bucket"]],
                    )
                    if score < minimum(filt, r["stretch"], 1 - balances[0] / peaks[0], pnl[wk]):
                        code = 10
                    else:
                        options.append((-score, r["risk"] / room, r["tie"], i))
                        code = 11
            skip[i] = code
        if options:
            idx = min(options)[-1]
            skip[idx] = 0
            entered.append(idx)
            pending = rows[idx]
            if pending["sym"] != 2:
                slots.add(slot)
    return entered, skip, snapshots


def equity_flag(dd):
    return "BREACH" if dd > 15 else "UNVERIFIED"


def prelock(out, kit):
    if (out / "lock.json").exists() or (out / "audit_started.json").exists():
        raise ValueError("already sealed")
    prior = run.read(out / "registration.json")
    frames, costs, anchor, view = data.load_window(kit)
    if prior["manifest"] != run.pins(kit, anchor, view):
        raise ValueError("changed registration")
    run.require_qualified(run.read(out / "preflight/native.json"))
    proof = run.read(out / "sweep.json")
    ev.check_sweep(proof)
    selection = out / "selection"
    checked = run.read(selection / "is_verified.json")
    rank = pd.read_parquet(selection / "joint.parquet")
    fxrank = pd.read_parquet(selection / "fx.parquet")
    if (
        len(rank) != 664848
        or len(fxrank) != 332424
        or len(run.read(selection / "parity.json")) != 100
    ):
        raise ValueError("coverage missing")
    i, c = checked["setting_id"], checked["config_id"]
    if (
        not checked["verified"]
        or checked["checks"] != 100
        or checked["ranking"] != data.digest(selection / "joint.parquet")
        or checked["registration"] != data.digest(out / "registration.json")
        or tuple(rank.iloc[0][["setting_id", "config_id"]]) != (i, c)
    ):
        raise ValueError("unverified IS choice")
    # Re-derive the winning order independently of DataFrame sort direction.
    keys = [
        "tier",
        "gate_fx_centers",
        "gate_fx_stability",
        "gate_safety",
        "gate_actual_fx",
        "gate_native",
        "min_wins",
        "max_dd",
        "max_losses",
        "dd_pct",
        "setting_id",
        "config_id",
    ]
    entries = rank.loc[rank.eligible, keys]
    a = [entries[k].to_numpy().astype(float) * (-1 if k in keys[1:7] else 1) for k in keys]
    if not np.array_equal(np.lexsort(a[::-1]), np.arange(629856)):
        raise ValueError("ranking drift")
    for k, h in run.read(out / "views.json").items():
        if data.digest(out / k) != h:
            raise ValueError("changed IS evidence")
    run.initialize(out)
    choice = ev.labels(i, c)
    f = grid.cell_id(grid.standalone_key(tuple(grid.cells(i))[c * 10])) // 10
    history = {}
    for n, (fx, gold, base) in enumerate(run.batches(i)):
        for book, rows, cfg in (("FX", fx, f), ("Joint", re.merge(fx, gold), c)):
            p = run.params(i, cfg)
            ids, reasons, trace = account(rows, p, "is")
            partial = np.load(
                selection / f"trace_0_{book}_{run.SLICES[n][0]}_{run.SLICES[n][1]}.npz",
                allow_pickle=False,
            )
            if not np.array_equal(ids, partial["chosen"]) or not np.array_equal(
                reasons, partial["reasons"]
            ):
                raise ValueError("scalar admission drift")
            known = observations(rows if p[0] == 1 else rows[ids]) if p[0] else []
            history[f"{book}/{n}"] = dict(
                labels=known,
                snapshots=trace,
                cut_2021=training(known, split_bounds("oos")[0].value),
            )
    run.dump(selection / "history.json", history)
    files = [
        *selection.iterdir(),
        out / "registration.json",
        out / "views.json",
        out / "sweep.json",
        out / "pilot.json",
    ]
    lock = dict(
        is_verified=True,
        native_parity=True,
        full_coverage=True,
        representative=i * 486 + c,
        setting_id=i,
        config_id=c,
        fx_id=f,
        choice=choice,
        is_pass=checked["pass_is"],
        tier=checked["tier"],
        live_promotion="BLOCKED",
        audit_code={
            str(p.relative_to(data.ROOT)): data.digest(p)
            for p in (
                Path(__file__).resolve(),
                Path(ev.__file__).resolve(),
                data.ROOT / "tests/test_r29_audit.py",
                data.ROOT / "tests/test_r29_evidence.py",
            )
        },
        evidence={str(p.relative_to(out)): data.digest(p) for p in files},
    )
    run.dump(out / "lock.json", lock)
    print("Frozen", choice, data.digest(out / "lock.json"))


def confirm(out, kit):
    lock = run.read(out / "lock.json")
    for root, names in ((out, lock["evidence"]), (data.ROOT, lock["audit_code"])):
        for k, v in names.items():
            if data.digest(root / k) != v:
                raise ValueError(f"changed source {k}")
    frames, costs, a, view = data.load_window(kit)
    if run.pins(kit, a, view) != run.read(out / "registration.json")["manifest"]:
        raise ValueError("source drift")
    if lock["choice"] != ev.labels(lock["setting_id"], lock["config_id"]):
        raise ValueError("choice drift")
    for k, h in run.read(out / "views.json").items():
        if data.digest(out / k) != h:
            raise ValueError("IS view changed")
    checked = run.read(out / "selection/is_verified.json")
    if any(checked[k] != lock[k] for k in ("setting_id", "config_id", "tier")):
        raise ValueError("selection drift")
    return lock, costs


def check_originals(kit):
    prior = run.read(data.PRIOR)
    pins = {}
    while prior:
        pins.update(prior.get("source", prior))
        prior = prior.get("prior")
    files = [
        kit / data.ANCHOR,
        *[
            kit / "data/h1" / f"{s}_2011_2026_H1.parquet"
            for s in (*data.FX, *data.SIGNAL_ONLY, "XAUUSD")
        ],
    ]
    for p in files:
        if data.digest(p) != pins[p.name]:
            raise ValueError(f"mixed input drift {p.name}")
    return {p.name: pins[p.name] for p in files}


def minutes(split):
    """Reserved raw text only. Original UTC-5 conversion with London summer correction."""
    lo, hi = split_bounds(split)
    frames = []
    sources = {}
    if split == "oos":
        frames = [native._minutes()]
        years = [*range(2021, 2026), *range(202601, 202612)]
    else:
        # 2010 is available solely for the archived original indicator warm-up.
        years = range(2010, 2015)
    for y in years:
        filename = f"DAT_ASCII_XAUUSD_M1_{y}.csv"
        if split == "holdout":
            path = native.ARCHIVE / f"regime-search-20261128/hd/x{y}.zip"
            with ZipFile(path) as z:
                raw = z.read(filename)
        else:
            path = native.ARCHIVE / "histdata" / filename
            raw = path.read_bytes()
        import io
        import hashlib

        sources[path.name] = hashlib.sha256(raw).hexdigest()
        block = pd.read_csv(
            io.BytesIO(raw),
            sep=";",
            header=None,
            names=["stamp", *native.OHLC, "vol"],
            usecols=["stamp", *native.OHLC],
        )
        idx = pd.DatetimeIndex(
            pd.to_datetime(block.pop("stamp"), format="%Y%m%d %H%M%S", utc=True)
        ) + pd.Timedelta(hours=5)
        summer = idx.tz_convert("Europe/London").tz_localize(None) != idx.tz_localize(None)
        block.index = (idx - pd.to_timedelta(summer.astype(int), unit="h")).as_unit("ns")
        frames.append(block.loc[block.index < hi])
    frame = pd.concat(frames).sort_index(kind="stable")
    dup = frame.loc[frame.index.duplicated(keep=False)]
    if len(dup) and (dup.groupby(level=0).nunique() != 1).any().any():
        raise ValueError("conflicting minute data")
    frame = frame.loc[~frame.index.duplicated()]
    o, h, low, c = frame.to_numpy().T
    if (
        not np.isfinite(frame.to_numpy()).all()
        or (low <= 0).any()
        or (h < np.maximum(o, c)).any()
        or (low > np.minimum(o, c)).any()
    ):
        raise ValueError("invalid minute data")
    return frame, sources


def reconstruct(split, frame, costs, raw):
    lo, hi = split_bounds(split)
    legacy = native.features(native._bars(frame), strict=False)
    # Reproduce the original annual ICT folds only for the archived comparator.
    legacy = legacy.loc[
        (legacy.index + pd.Timedelta(minutes=15) >= lo)
        & (legacy.index + pd.Timedelta(minutes=15) < hi)
    ]
    terms = native.native_candidates(legacy, frame, costs["XAUUSD"].swap_long, archived=True)
    observed = []
    for year in range(lo.year, (hi - pd.Timedelta(days=1)).year + 1):
        start = pd.Timestamp(year, 1, 1, tz="Asia/Bangkok").value
        end = pd.Timestamp(year + 1, 1, 1, tz="Asia/Bangkok").value
        observed.extend(native.native_control([r for r in terms if start <= r.decision_ns < end]))
    result = native.compare(raw, observed)
    result["source"] = "original yearly ICT folds"
    result["candidate_count"] = len(terms)
    result["continuous_check"] = native.compare(raw, native.native_control(terms))
    return result


def gold_for_joint(split, frame, costs):
    lo, hi = split_bounds(split)
    if split == "holdout":
        frame = frame.loc[lo:]
    f = native.features(native._bars(frame), strict=True)
    f = f.loc[
        (f.index + pd.Timedelta(minutes=15) >= lo) & (f.index + pd.Timedelta(minutes=15) < hi)
    ]
    return native.native_candidates(f, frame, costs["XAUUSD"].swap_long)


def marked(rows, frames, costs, scenario, gold, minute_frame):
    """Observable liquidation samples only. H1 stops and gaps lack intrabar proof."""
    balance = peak = 400.0
    worst = 0.0
    samples = missing = 0
    by_key = {(g.entry_ns, g.side): g for g in gold}
    for r in rows:
        s = re.SYMS[r["sym"]]
        metal = s == "5751"
        chart = minute_frame if metal else frames[s]
        t, ex, d = int(r["t"]), int(r["ex"]), int(r["side"])
        a, b = chart.index.as_unit("ns").asi8.searchsorted([t, ex])
        if a >= len(chart) or chart.index[a].value != t:
            raise ValueError("no actual open")
        if metal:
            g = by_key[t, d]
            mult = g.mult
            c = costs["XAUUSD"]
            spread, slip = 0.24, 0.10
        else:
            mult = 1
            c = costs[s]
            spread, slip = c.spread * scenario.spread_mult, c.slippage * scenario.slip_mult
        entry = chart.open.iloc[a] + (spread if d > 0 else 0.0) + d * slip
        step = native.MINUTE if metal else HOUR
        missing += max(0, (ex - t) // step - (b - a))
        for dt, price in chart.open.iloc[a:b].items():
            px = price + (spread if d < 0 else 0.0) - d * slip
            swap = scenario.swap(c.swap_per_night(d)) * mult * rollovers(t, dt.value, 2)
            charge = 0.22 if metal and scenario == run.STRESS else 0.0
            equity = (
                balance + d * (px - entry) * c.usd_per_price(px) * c.lot_min * mult + swap - charge
            )
            peak = max(peak, equity)
            worst = max(worst, 100 * (1 - equity / peak))
            samples += 1
        balance += r["net"]
        peak = max(peak, balance)
        worst = max(worst, 100 * (1 - balance / peak))
    return dict(
        mark_dd=worst, mark_samples=samples, missing_steps=missing, equity=equity_flag(worst)
    )


def build_batches(frames, split, choice, costs):
    lo, hi = split_bounds(split)
    tapes = {s: run.make_tape(frames[s], lo, hi) for s in data.FX}
    books = {s: run.signals.prepare(frames, lo, hi, s) for s in grid.SCALES}
    result = []
    for scale, case in run.SLICES:
        orders = books[scale].orders(choice)
        rows = re.merge(re.fx_events(orders, tapes, costs, run.SCENARIOS[case]))
        result.append((rows, orders, tapes))
    return result


def simulate(
    book, split, fx, orders, tapes, costs, frames, history, lock, n, assets=(), minutes_view=None
):
    scale, case = run.SLICES[n]
    scenario = run.SCENARIOS[case]
    i = lock["setting_id"]
    cfg = lock["config_id"] if book == "Joint" else lock["fx_id"]
    p = run.params(i, cfg)
    rows = fx
    past = history[f"{book}/{n}"]["labels"] if split == "oos" and book in ("FX", "Joint") else ()
    if book in data.FX:
        rows = fx[fx["sym"] == data.FX.index(book)]
    if book == "Joint":
        rows = re.merge(fx, re.gold_events(assets, frames["XAUUSD"], scenario))
    ids, why, fits = account(rows, p, split, past)
    ev.check_fills(rows, ids, orders, tapes, costs, scenario)
    marks = {}
    if scale == 100 and book in ("Joint", "FX"):
        marks = marked(rows[ids], frames, costs, scenario, assets, minutes_view)
    stats = dict(
        split=split,
        case=case,
        book=book,
        scale=scale / 100,
        **ev.describe(rows[ids], split)[0],
        **marks,
    )
    stats["opportunities"] = len(rows)
    stats["skips"] = dict(Counter(re.SKIPS[k] for k in why))
    stats["affordable_reject_weeks"] = len({week(int(t)) for t in rows["t"][why == 5]})
    return stats, rows[ids], why, fits


def checked_file_ledger(folder, split, book, case, scale, rows):
    path = folder / f"{split}_{book}_{case}_{scale}.npy"
    with path.open("xb") as f:
        np.save(f, rows, allow_pickle=False)


def fx_block(out, lock, costs, history, frames, split):
    folder = out / "audit"
    i = lock["setting_id"]
    batches = build_batches(frames, split, grid.GRID[i], costs)
    records = []
    traces = {}
    for n, (fx, orders, tapes) in enumerate(batches):
        scale, case = run.SLICES[n]
        for book in ("FX", *data.FX) if scale == 100 else ("FX",):
            stats, rows, why, fits = simulate(
                book, split, fx, orders, tapes, costs, frames, history, lock, n
            )
            if split == "is" and book == "FX":
                evidence = np.load(
                    out / "selection" / f"trace_0_FX_{scale}_{case}.npz", allow_pickle=False
                )
                if not np.array_equal(why, evidence["reasons"]):
                    raise ValueError("IS reference drift")
            checked_file_ledger(folder, split, book, case, scale, rows)
            records.append(stats)
            traces[f"{book}/{n}"] = fits
            if scale == 100:
                np.save(folder / f"{split}_{book}_{case}_reasons.npy", why, allow_pickle=False)
    run.dump(folder / f"{split}_fx.json", dict(records=records, training=traces))
    return records, batches


def joint_block(out, lock, costs, history, frames, split, batches, assets, minutes_view):
    folder = out / "audit"
    records = []
    traces = {}
    for n, (fx, orders, tapes) in enumerate(batches):
        scale, case = run.SLICES[n]
        stats, rows, why, fits = simulate(
            "Joint", split, fx, orders, tapes, costs, frames, history, lock, n, assets, minutes_view
        )
        if split == "is":
            evidence = np.load(
                out / "selection" / f"trace_0_Joint_{scale}_{case}.npz", allow_pickle=False
            )
            if not np.array_equal(why, evidence["reasons"]):
                raise ValueError("IS reference drift")
        checked_file_ledger(folder, split, "Joint", case, scale, rows)
        np.save(folder / f"{split}_Joint_{case}_{scale}_reasons.npy", why, allow_pickle=False)
        records.append(stats)
        traces[str(n)] = fits
    run.dump(folder / f"{split}_joint.json", dict(records=records, training=traces))
    return records


def audit(out, kit):
    lock, costs = confirm(out, kit)
    history = run.read(out / "selection/history.json")
    folder = out / "audit"
    if folder.exists():
        raise ValueError("prior audit")
    begin_audit(out, data.digest(out / "lock.json"))
    folder.mkdir()
    run.dump(folder / "mixed_pins.json", check_originals(kit))
    results = {}
    batches = {}
    markets = {}
    anchors = {}
    native_ok = True
    for split in ("is", "oos", "holdout"):
        lo, hi = split_bounds(split)
        start = split_bounds("is")[0] if split == "oos" else lo
        raw = load_anchor(kit, lo, hi)
        anchors[split] = raw
        if len(raw) != {"is": 128, "oos": 185, "holdout": 89}[split]:
            raise ValueError("control size")
        for name, scenario in run.SCENARIOS.items():
            run.dump(
                folder / f"{split}_5751_{name}.json",
                [asdict(x) for x in anchor_trades(raw, scenario)],
            )
        frames = {s: data.load_h1(kit, s, start, hi) for s in (*data.FX, "XAUUSD")}
        frames.update({s: data.load_extra(kit, s, start, hi) for s in data.SIGNAL_ONLY})
        result, prepared = fx_block(out, lock, costs, history, frames, split)
        results[split] = result
        markets[split] = frames
        batches[split] = prepared
        print("Standalone sealed", split, flush=True)
    blocks = [
        r
        for r in run.read(out / "selection/parity.json")
        if r["place"] == 0 and r["book"] == "FX" and r["scale_key"] == 100 and r["case"] == "stress"
    ][0]
    centers = [
        r["net"]
        for group in results.values()
        for r in group
        if r["book"] == "FX" and r["scale"] == 1
    ]
    eligible = len(centers) == 6 and min(*centers, blocks["early"], blocks["recent"]) > 0
    run.dump(
        folder / "integration.json",
        dict(
            positive_centers=sum(x > 0 for x in centers),
            centers=centers,
            early=blocks["early"],
            recent=blocks["recent"],
            economic_permission=eligible,
        ),
    )
    # Full-history FX perturbations stay inside this sole audit. Keep split histories isolated for decisions.
    shock = {s: pd.concat([markets["holdout"][s], markets["oos"][s]]) for s in run.signals.PAIRS}
    run.dump(folder / "full_prefix.json", run.causal.check_prefixes(shock, run.causal._CUTS))
    context = {}
    for split in ("is", "oos", "holdout"):
        raw = anchors[split]
        try:
            if split == "is":
                frame = native._minutes()
                proof = run.read(out / "preflight/native.json")
            else:
                frame, sources = minutes(split)
                run.dump(folder / f"{split}_sources.json", sources)
                proof = reconstruct(split, frame, costs, raw)
            run.dump(folder / f"{split}_native.json", proof)
            native_ok &= bool(proof["matched"])
            if split == "is" or eligible:
                context[split] = (gold_for_joint(split, frame, costs), frame)
        except (ValueError, KeyError, OSError, IndexError) as error:
            native_ok = False
            run.dump(
                folder / f"{split}_blocked.json",
                dict(error=type(error).__name__, reason=str(error)),
            )
    integrated = bool(eligible and native_ok)
    for split in ("is", "oos", "holdout"):
        if (split == "is" or integrated) and split in context:
            joint_block(
                out, lock, costs, history, markets[split], split, batches[split], *context[split]
            )
    sealed = {p.name: data.digest(p) for p in folder.iterdir()}
    run.dump(
        out / "audit_complete.json",
        dict(
            files=sealed,
            integrated=integrated,
            native_parity=bool(native_ok),
            research_pass_possible=bool(lock["is_pass"] and integrated),
            live_promotion="BLOCKED",
        ),
    )
    print("Sealed", len(sealed), "files. Integrated", integrated)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["lock", "audit"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kit", type=Path, default=Path("../c22-weekly-loop-tune"))
    args = parser.parse_args()
    if args.phase == "lock":
        prelock(args.out, args.kit)
    else:
        audit(args.out, args.kit)
