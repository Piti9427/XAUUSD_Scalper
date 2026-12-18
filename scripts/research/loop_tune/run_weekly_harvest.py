"""Run the Round-15 weekly-harvest suite on real M1 data (CSV, Parquet, or pickle).

Controls: A0_5751_Anchor, P2_Live4_G0, P1_Live4_G2, P8_ISPos7_G0, P8_ISPos7_G2,
P3_Live4_Standalone, plus the preregistered +/-20% ring around P2. Challengers V1-V5 run on the
ISPos7 universe with Live4 twins and their own +/-20% rings. Every control, challenger, and
twin runs fixed min-lot on holdout/IS/OOS at base and 1.5x/1.3x stress, a continuous 2011-2026
fixed window for the yearly table, and continuous 2015-2026 Comp_Step500_Cap8_DD12 at base and
stress. Neighbors run fixed IS and OOS at base.

Exit 0 writes COMPLETE last. Exit 2 writes DATA_ABSENT.json when a Live4 symbol (the P2
control) has no M1 data. Exit 3 is an input error. Metrics are never fabricated for a missing
symbol, and live promotion stays BLOCKED in every manifest.

Box example:

    python3 -m scripts.research.loop_tune.run_weekly_harvest \\
      --data-dir /workspace/c22-trade-journal/research/multi-symbol-20261202/data \\
      --xau-5751-trades /workspace/c22-5751-capital/results/trades.pkl \\
      --costs /workspace/c22-weekly-loop-tune/results/exness_live_specs.json \\
      --jobs 8 \\
      --output /workspace/c22-weekly-loop-tune/results/r15-weekly-harvest
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import run_weekly_challengers as wc_runner
from .weekly_challengers import BASE, SPLITS, STRESS, split_bounds, window_weeks
from .weekly_harvest import (
    COMP_STEP500_CAP8_DD12,
    CONTROL_TAGS,
    FIXED_MIN_LOT,
    LIVE4,
    SPLIT_NAMES,
    VERIFIED_HARVEST,
    ControlEvidence,
    HarvestRootCause,
    append_harvest_root_cause,
    build_harvest_variants,
    catalog_fingerprint,
    harvest_diagnostics,
    harvest_metrics,
    harvest_next_action,
    harvest_verdict,
    load_harvest_costs,
    parity_table,
    parity_warnings,
    prepare_harvest_market,
    run_harvest,
    sleeve_signals,
    variant_tables,
    weekly_frame,
    yearly_table,
    years_positive,
)

FULL_PLAN_ROLES = ("control", "primary", "extension")
ALWAYS_KEEP = ("A0_5751_Anchor",) + tuple(CONTROL_TAGS.values())
SCENARIOS = {BASE.name: BASE, STRESS.name: STRESS}
# Faster formats win when the same stem exists twice.
FORMAT_PREFERENCE = (".pkl", ".pickle", ".pkl.gz", ".parquet", ".csv.gz", ".csv", ".txt")


@dataclass(frozen=True)
class RunSpec:
    variant: str
    mode: str
    window: str
    scenario: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.variant, self.mode, self.window, self.scenario)


# --------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------


def _suffix(path: Path) -> str:
    name = path.name.lower()
    return next(
        (s for s in sorted(FORMAT_PREFERENCE, key=len, reverse=True) if name.endswith(s)), ""
    )


def discover_symbol_files(data_dir: Path | None, symbol: str) -> list[Path]:
    """M1 files for `symbol`; when one stem exists in several formats, keep the fastest."""
    best: dict[str, Path] = {}
    for path in wc_runner.discover_files(data_dir, symbol):
        suffix = _suffix(path)
        stem = str(path)[: len(str(path)) - len(suffix)] if suffix else str(path)
        current = best.get(stem)
        rank = (
            FORMAT_PREFERENCE.index(suffix)
            if suffix in FORMAT_PREFERENCE
            else len(FORMAT_PREFERENCE)
        )
        if current is None or rank < FORMAT_PREFERENCE.index(_suffix(current)):
            best[stem] = path
    return sorted(best.values())


def _windows(split_table: dict) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    out = {s: split_bounds(s, split_table) for s in SPLIT_NAMES}
    out["full"] = (out["holdout"][0], out["oos"][1])
    out["comp"] = (out["is"][0], out["oos"][1])
    return out


def run_plan(role: str, *, compounding: bool, yearly: bool) -> list[tuple[str, str, str]]:
    if role not in FULL_PLAN_ROLES:
        return [("fixed", "is", BASE.name), ("fixed", "oos", BASE.name)]
    plan = [("fixed", s, scen) for s in SPLIT_NAMES for scen in (BASE.name, STRESS.name)]
    if yearly:
        plan.append(("fixed", "full", BASE.name))
    if compounding:
        plan += [("compound", "comp", BASE.name), ("compound", "comp", STRESS.name)]
    return plan


# --------------------------------------------------------------------------------------
# Runs (fork-shared state so --jobs reuses the parent's loaded markets)
# --------------------------------------------------------------------------------------

_STATE: dict = {}


def _execute(spec: RunSpec) -> dict:
    st = _STATE
    variant = st["variants"][spec.variant]
    policy = st["policies"][spec.mode]
    start, end = st["windows"][spec.window]
    result = run_harvest(
        variant,
        st["markets"],
        st["costs"],
        SCENARIOS[spec.scenario],
        start,
        end,
        external=st["external"],
        lot_policy=policy,
        price_basis=st["price_basis"],
        split=spec.window,
        start_equity=st["start_equity"],
        external_scale=st["external_scale"],
        panel_cache=st["panels"],
    )
    metrics = harvest_metrics(result)
    out = {"spec": spec, "metrics": metrics, "skips": result.skips, "flags": result.flags}
    base = spec.scenario == BASE.name
    if base and spec.window != "full":
        frame = weekly_frame(result)
        out["weekly"] = [
            {
                "variant": spec.variant,
                "mode": spec.mode,
                "window": spec.window,
                "week_monday": stamp.date().isoformat(),
                "pnl_usd": float(pnl),
                "start_equity": float(eq),
            }
            for stamp, pnl, eq in zip(frame.week_monday, frame.pnl_usd, frame.start_equity)
        ]
        out["diagnostics"] = harvest_diagnostics(result)
        if variant.role != "neighbor" and st["trades_dir"] is not None:
            path = (
                st["trades_dir"]
                / f"{spec.variant}__{spec.mode}__{spec.window}__{spec.scenario}.csv"
            )
            pd.DataFrame(result.trades).to_csv(path, index=False)
    if base and spec.window in ("full", "comp"):
        out["yearly"] = [
            {"variant": spec.variant, "mode": spec.mode, "window": spec.window, **row}
            for row in yearly_table(result)
        ]
    return out


def _run_all(specs: list[RunSpec], jobs: int) -> list[dict]:
    if jobs > 1 and len(specs) > 1:
        try:
            ctx = mp.get_context("fork")
        except ValueError:
            ctx = None
        if ctx is not None:
            with ctx.Pool(jobs) as pool:
                return pool.map(_execute, specs, chunksize=1)
    return [_execute(s) for s in specs]


def _prewarm(variants, markets, external, panels) -> None:
    """Build every signal table and cross-section panel once, before any fork."""
    for v in variants:
        variant_tables(v, markets, external, panels)
        for sleeve in v.sleeves:
            if not sleeve.anchor:
                sleeve_signals(markets[sleeve.symbol], sleeve.rule, sleeve.gate)


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _select(variants, only):
    if not only:
        return variants
    by_name = {v.name: v for v in variants}
    unknown = sorted(set(only) - set(by_name))
    if unknown:
        raise ValueError(f"unknown --only variants: {unknown}")
    keep = set(only) | {n for n in ALWAYS_KEEP if n in by_name}
    families = {by_name[n].family for n in only if by_name[n].role in ("primary", "extension")}
    primaries = {v.name for v in variants if v.role == "primary" and v.family in families}
    keep |= {v.name for v in variants if v.neighbors_of in primaries | keep}
    return tuple(v for v in variants if v.name in keep)


def _primary_of(variant, variants) -> str | None:
    if variant.role == "primary":
        return variant.name
    return next(
        (v.name for v in variants if v.family == variant.family and v.role == "primary"), None
    )


def _fmt_pf(value) -> str:
    return "-" if value is None else f"{value:.3f}"


def execute(args: argparse.Namespace) -> dict:
    output = Path(args.output)
    if output.exists() and not args.list_data:
        raise FileExistsError(f"refusing to overwrite research output: {output}")
    costs, cost_report = load_harvest_costs(args.costs)
    external = None
    if args.xau_5751_trades:
        external = wc_runner.read_external_trades(Path(args.xau_5751_trades), args.tz)
    catalog = build_harvest_variants(
        use_5751=external is not None, f15_signal_hour=args.f15_signal_hour
    )
    variants = _select(catalog, args.only)
    needed = sorted({s for v in variants for s in v.symbols})
    unknown = [s for s in needed if s not in costs]
    if unknown:
        raise ValueError(f"no cost row for {unknown}; pass --costs")
    overrides = wc_runner._parse_symbol_files(args.symbol_file)
    data_dir = Path(args.data_dir) if args.data_dir else None
    files = {s: overrides.get(s) or discover_symbol_files(data_dir, s) for s in needed}
    missing = [s for s in needed if not files[s]]
    discovery = {s: [str(p) for p in paths] for s, paths in files.items()}
    if args.list_data:
        payload = {
            "status": "LIST_DATA",
            "files": discovery,
            "missing": missing,
            "xau_5751_trades": args.xau_5751_trades,
            "anchor_rows": None if external is None else int(len(external)),
            "exit_code": 0,
        }
        print(json.dumps(payload, indent=2))
        return payload
    split_table = wc_runner._parse_splits(args.split, args.oos_end)
    absent_live = [s for s in LIVE4 if s in missing]
    if absent_live:
        output.mkdir(parents=True)
        payload = {
            "event": "data_absent",
            "status": "DATA_ABSENT",
            "measured": False,
            "missing": missing,
            "missing_live4": absent_live,
            "data_dir": str(data_dir) if data_dir else None,
            "files": discovery,
            "live_promotion": "BLOCKED",
            "exit_code": 2,
        }
        (output / "DATA_ABSENT.json").write_text(json.dumps(payload, indent=2) + "\n")
        return payload
    runnable = [v for v in variants if not any(s in missing for s in v.symbols)]
    skipped = [v.name for v in variants if v not in runnable]

    output.mkdir(parents=True)
    trades_dir = output / "trades"
    trades_dir.mkdir()
    markets, data_audit = {}, {}
    for symbol in sorted({s for v in runnable for s in v.symbols}):
        tic = time.time()
        m1 = wc_runner.read_m1(files[symbol], args.tz, symbol)
        markets[symbol] = prepare_harvest_market(symbol, m1)
        data_audit[symbol] = {
            "files": [str(p) for p in files[symbol]],
            "rows": int(len(m1)),
            "first_bar": str(m1.index[0]),
            "last_bar": str(m1.index[-1]),
        }
        _log(f"loaded {symbol}: {len(m1):,} M1 bars in {time.time() - tic:.1f}s")
        del m1

    windows = _windows(split_table)
    panels: dict = {}
    _prewarm(runnable, markets, external, panels)
    by_name = {v.name: v for v in runnable}
    _STATE.clear()
    _STATE.update(
        variants=by_name,
        markets=markets,
        costs=costs,
        external=external,
        windows=windows,
        panels=panels,
        price_basis=args.price_basis,
        start_equity=args.start_equity,
        external_scale=args.xau_5751_scale,
        trades_dir=trades_dir,
        policies={
            "fixed": FIXED_MIN_LOT,
            "compound": replace(
                COMP_STEP500_CAP8_DD12, scale_anchor=args.anchor_compounding == "scale"
            ),
        },
    )
    specs = [
        RunSpec(v.name, mode, window, scen)
        for v in runnable
        for mode, window, scen in run_plan(
            v.role, compounding=not args.skip_compounding, yearly=not args.skip_yearly
        )
    ]
    tic = time.time()
    outputs = _run_all(specs, args.jobs)
    _log(f"ran {len(specs)} portfolio replays in {time.time() - tic:.1f}s with {args.jobs} job(s)")

    metrics, summary, weekly_rows, yearly_rows, diagnostics = {}, [], [], [], {}
    for out in outputs:
        spec, m = out["spec"], out["metrics"]
        v = by_name[spec.variant]
        metrics[spec.key] = m
        start, end = windows[spec.window]
        summary.append(
            {
                "variant": v.name,
                "family": v.family,
                "role": v.role,
                "universe": v.universe,
                "guard": v.guard.name,
                "mode": spec.mode,
                "lot_policy": _STATE["policies"][spec.mode].name,
                "window": spec.window,
                "scenario": spec.scenario,
                "start": start.date().isoformat(),
                "end": end.date().isoformat(),
                **m.as_dict(),
                "skips": json.dumps(out["skips"], sort_keys=True),
                "flags": json.dumps(out["flags"], sort_keys=True),
            }
        )
        weekly_rows += out.get("weekly", [])
        yearly_rows += out.get("yearly", [])
        if spec.mode == "fixed" and spec.window == "oos" and "diagnostics" in out:
            diagnostics[v.name] = out["diagnostics"]

    def fixed(name, scen=BASE.name):
        return {s: metrics[(name, "fixed", s, scen)] for s in SPLIT_NAMES}

    def years(name):
        rows = [r for r in yearly_rows if r["variant"] == name and r["mode"] == "fixed"]
        return years_positive(rows) if rows else None

    default_splits = split_table == dict(SPLITS)
    use_verified = external is not None and default_splits
    warnings: list[str] = []
    if external is None:
        warnings.append(
            "No --xau-5751-trades: controls and challengers run without the 5751 anchor, so the "
            "verified P2/P8 numbers are not comparable and only engine controls gate."
        )
    elif not default_splits:
        warnings.append("Custom splits: verified R10-R14 numbers are reported but do not gate.")
    unverified = sorted({s for v in runnable for s in v.symbols if not costs[s].verified})
    if unverified:
        warnings.append(f"Unverified cost rows used: {unverified}. Pass --costs to pin them.")
    ignored = {s: r["ignored"] for s, r in cost_report.items() if r.get("ignored")}
    if ignored:
        warnings.append(f"Cost fields ignored: {ignored}")

    parity = {}
    for name, ref in VERIFIED_HARVEST.items():
        if name not in by_name:
            continue
        engine = {s: m.as_dict() for s, m in fixed(name).items()}
        engine["oos_stress"] = metrics[(name, "fixed", "oos", STRESS.name)].as_dict()
        comp = metrics.get((name, "compound", "comp", BASE.name))
        if comp is not None:
            engine["compound"] = comp.as_dict()
        if years(name) is not None:
            engine["years_positive"] = years(name)
        parity[name] = parity_table(engine, ref)
        if use_verified:
            warnings += parity_warnings(name, parity[name])

    controls = {}
    for tag, name in CONTROL_TAGS.items():
        if name in by_name:
            controls[tag] = ControlEvidence(
                fixed(name),
                metrics.get((name, "compound", "comp", BASE.name)),
                VERIFIED_HARVEST.get(name) if use_verified else None,
            )
        else:
            controls[tag] = None

    stability = {}
    for v in runnable:
        ring = [n for n in runnable if n.neighbors_of == v.name]
        if v.role == "control" and ring:
            stability[v.name] = {
                "neighbors": len(ring),
                "is_positive": sum(
                    metrics[(n.name, "fixed", "is", BASE.name)].net_usd > 0 for n in ring
                ),
                "oos_positive": sum(
                    metrics[(n.name, "fixed", "oos", BASE.name)].net_usd > 0 for n in ring
                ),
            }

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_path = Path(args.root_cause_log) if args.root_cause_log else output / "ROOT_CAUSE_LOG.md"
    jsonl_path = log_path.with_suffix(".jsonl")
    verdicts = []
    for v in runnable:
        if v.role not in ("primary", "extension"):
            continue
        primary = _primary_of(v, catalog)
        ring = [n.name for n in runnable if primary and n.neighbors_of == primary]
        neighbors = [
            (metrics[(n, "fixed", "is", BASE.name)], metrics[(n, "fixed", "oos", BASE.name)])
            for n in ring
        ]
        breaches = sum(m.zero_swap_breaches for k, m in metrics.items() if k[0] == v.name)
        compound = metrics.get((v.name, "compound", "comp", BASE.name))
        verdict = harvest_verdict(
            v.name,
            fixed(v.name),
            fixed(v.name, STRESS.name),
            compound,
            controls,
            neighbors,
            zero_swap_breaches=breaches,
            diagnostics=diagnostics.get(v.name, {}),
        )
        cm, sm = fixed(v.name), fixed(v.name, STRESS.name)
        evidence = {
            "universe": v.universe,
            "oos_pos_wks_pct": cm["oos"].pos_weeks_pct,
            "is_pos_wks_pct": cm["is"].pos_weeks_pct,
            "holdout_pos_wks_pct": cm["holdout"].pos_weeks_pct,
            "oos_max_dd_pct": cm["oos"].max_dd_pct,
            "oos_max_dry_wks": cm["oos"].max_non_pos_streak,
            "oos_net_usd": cm["oos"].net_usd,
            "is_net_usd": cm["is"].net_usd,
            "holdout_net_usd": cm["holdout"].net_usd,
            "oos_pf": cm["oos"].profit_factor,
            "stress_net_usd": {s: round(sm[s].net_usd, 2) for s in SPLIT_NAMES},
            "compound_ending_equity": None if compound is None else compound.ending_equity,
            "compound_max_dd_peak_pct": None if compound is None else compound.max_dd_peak_pct,
            "compound_return_sharpe": None if compound is None else compound.return_sharpe,
            "zero_swap_breaches": breaches,
            "neighbors_is_oos_positive": (
                f"{verdict['neighbors']['is_positive']}/{verdict['neighbors']['oos_positive']}"
                f"/{len(neighbors)}"
            ),
            "years_positive": years(v.name),
            "failed_checks": [k for k, ok in verdict["checks"].items() if not ok],
        }
        for tag, ctrl in controls.items():
            if ctrl is not None:
                evidence[f"{tag}_oos_pos_wks_pct"] = ctrl.fixed["oos"].pos_weeks_pct
                evidence[f"{tag}_oos_max_dd_pct"] = ctrl.fixed["oos"].max_dd_pct
        verdict["evidence"] = evidence
        verdict["rationale"] = v.rationale
        verdict["neighbor_names"] = ring
        verdicts.append(verdict)
        append_harvest_root_cause(
            log_path,
            HarvestRootCause(
                timestamp=stamp,
                round_id=args.round_id,
                candidate=v.name,
                verdict=verdict["verdict"],
                root_causes=tuple(verdict["root_causes"]),
                evidence=evidence,
                next_action=harvest_next_action(verdict["verdict"], verdict["root_causes"]),
            ),
            jsonl_path,
        )
    all_variants = {v.name: v for v in variants}
    for name in skipped:
        if all_variants[name].role not in ("primary", "extension"):
            continue
        append_harvest_root_cause(
            log_path,
            HarvestRootCause(
                timestamp=stamp,
                round_id=args.round_id,
                candidate=name,
                verdict="NOT_MEASURED",
                root_causes=("DATA_ABSENT",),
                evidence={"missing_symbols": missing},
                next_action=harvest_next_action("NOT_MEASURED", ("DATA_ABSENT",)),
            ),
            jsonl_path,
        )

    wc_runner._write_csv(output / "summary.csv", summary)
    wc_runner._write_csv(output / "weekly_pnl.csv", weekly_rows)
    wc_runner._write_csv(output / "yearly.csv", yearly_rows)
    (output / "verdicts.json").write_text(json.dumps(verdicts, indent=2, default=str) + "\n")
    manifest = {
        "event": "measured",
        "status": "MEASURED",
        "measured": True,
        "round_id": args.round_id,
        "catalog_sha256": catalog_fingerprint(catalog),
        "selected_variants": [v.name for v in variants],
        "variants": {
            v.name: {
                "family": v.family,
                "role": v.role,
                "universe": v.universe,
                "guard": asdict(v.guard),
                "neighbors_of": v.neighbors_of,
                "rationale": v.rationale,
                "sleeves": [s.name for s in v.sleeves],
            }
            for v in variants
        },
        "splits": split_table,
        "windows": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in windows.items()},
        "weeks_per_split": {s: int(len(window_weeks(*windows[s]))) for s in SPLIT_NAMES},
        "price_basis": args.price_basis,
        "start_equity": args.start_equity,
        "f15_signal_close_hour_utc": args.f15_signal_hour,
        "lot_policies": {k: asdict(p) for k, p in _STATE["policies"].items()},
        "xau_5751_trades": args.xau_5751_trades,
        "xau_5751_scale": args.xau_5751_scale,
        "anchor_rows": None if external is None else int(len(external)),
        "anchor_compounding": args.anchor_compounding,
        "anchor_cost_stress": "not applied (anchor trades replay as recorded)",
        "costs": {s: asdict(c) for s, c in costs.items() if s in markets},
        "cost_report": cost_report,
        "scenarios": [asdict(BASE), asdict(STRESS)],
        "data_audit": data_audit,
        "skipped_variants": skipped,
        "missing_symbols": missing,
        "verified_gating": use_verified,
        "parity": parity,
        "control_stability": stability,
        "zero_swap_breaches": {
            v.name: sum(m.zero_swap_breaches for k, m in metrics.items() if k[0] == v.name)
            for v in runnable
        },
        "warnings": warnings,
        "root_cause_log": str(log_path),
        "root_cause_jsonl": str(jsonl_path),
        "live_promotion": "BLOCKED",
        "promotion_ceiling": "PROMOTE_TO_SHADOW",
        "live_config_touched": False,
        "execution_review": "INCONCLUSIVE",
        "runs": len(specs),
        "jobs": args.jobs,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    (output / "COMPLETE").write_text("Every runnable variant measured on its preregistered plan.\n")
    _print_board(runnable, metrics, verdicts, warnings, yearly_rows)
    manifest["exit_code"] = 0
    return manifest


def _print_board(runnable, metrics, verdicts, warnings, yearly_rows) -> None:
    names = [v.name for v in runnable if v.role in FULL_PLAN_ROLES]
    print(
        f"{'variant':<34} {'split':<7} {'net':>9} {'pf':>6} {'+wks%':>6} {'0wks%':>6} "
        f"{'mdd%':>6} {'dry':>4} {'stress':>9}"
    )
    for name in names:
        for split in SPLIT_NAMES:
            m = metrics.get((name, "fixed", split, BASE.name))
            s = metrics.get((name, "fixed", split, STRESS.name))
            if m is None:
                continue
            print(
                f"{name:<34} {split:<7} {m.net_usd:>9.2f} {_fmt_pf(m.profit_factor):>6} "
                f"{m.pos_weeks_pct:>6.1f} {m.zero_weeks_pct:>6.1f} {m.max_dd_pct:>6.1f} "
                f"{m.max_non_pos_streak:>4} {'-' if s is None else f'{s.net_usd:.2f}':>9}"
            )
        comp = metrics.get((name, "compound", "comp", BASE.name))
        rows = [r for r in yearly_rows if r["variant"] == name and r["mode"] == "fixed"]
        extra = []
        if comp is not None:
            extra.append(
                f"comp_end={comp.ending_equity:.1f} comp_mdd_peak={comp.max_dd_peak_pct:.1f}% "
                f"comp_sharpe={_fmt_pf(comp.return_sharpe)}"
            )
        if rows:
            yp = years_positive(rows)
            extra.append(f"years_positive={yp['positive']}/{yp['total']}")
        if extra:
            print(f"{'':<34} {' '.join(extra)}")
    for v in verdicts:
        causes = ",".join(v["root_causes"]) or "-"
        print(f"VERDICT {v['candidate']}: {v['verdict']} root_causes={causes}")
    for w in warnings:
        print(f"WARNING {w}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data-dir", type=Path, help="directory searched for <SYMBOL> M1 files")
    parser.add_argument("--symbol-file", action="append", default=[], help="SYMBOL=PATH override")
    parser.add_argument("--xau-5751-trades", help="live 5751 trade list (.csv or .pkl)")
    parser.add_argument("--xau-5751-scale", type=float, default=1.0)
    parser.add_argument(
        "--anchor-compounding",
        choices=("as_is", "scale"),
        default="as_is",
        help="compounding run: replay 5751 as recorded, or scale it by the lot multiplier",
    )
    parser.add_argument("--costs", type=Path, help="Exness spec JSON (box or MT5 field names)")
    parser.add_argument("--price-basis", choices=("mid", "bid"), default="mid")
    parser.add_argument("--tz", default="UTC", help="timezone for naive timestamps")
    parser.add_argument("--start-equity", type=float, default=400.0)
    parser.add_argument(
        "--f15-signal-hour",
        type=int,
        default=12,
        help="UTC hour at which the F15 signal H1 bar closes (parity knob, not a tuned lever)",
    )
    parser.add_argument("--oos-end", help="exclusive OOS end date, default 2026-11-14")
    parser.add_argument("--split", action="append", default=[], help="holdout|is|oos=START:END")
    parser.add_argument("--only", nargs="*", help="variant names (P2/P8 controls always kept)")
    parser.add_argument("--skip-compounding", action="store_true")
    parser.add_argument("--skip-yearly", action="store_true")
    parser.add_argument("--jobs", type=int, default=1, help="parallel replays (fork)")
    parser.add_argument("--round-id", default="R15_weekly_harvest")
    parser.add_argument("--root-cause-log", help="append-only ROOT_CAUSE_LOG.md (JSONL beside it)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--list-data", action="store_true", help="print discovered files and exit")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = execute(args)
    except (FileExistsError, ValueError, FileNotFoundError, KeyError) as exc:
        print(json.dumps({"status": "INPUT_ERROR", "error": str(exc), "exit_code": 3}))
        return 3
    print(json.dumps({"status": result["status"], "exit_code": result["exit_code"]}))
    return int(result["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
