"""Run the Round-16 weekly-harvest suite on real M1 data (CSV, Parquet, or pickle).

Challengers W1-W5 run on the ISPos7 universe with `_Live4` twins, plus the W4x extension;
each has its own preregistered +/-20% ring on its own universe. They are judged against the
Round 10-14 controls (A0_5751_Anchor, P2_Live4_G0, P1_Live4_G2, P8_ISPos7_G0, P8_ISPos7_G2,
P3_Live4_Standalone, and the P2 ring), and Round-15 V1-V5 replay beside them as references.

Controls and references replay on the unchanged Round-15 engine. W variants replay on the
Round-16 loop, and the run first proves on this data that the Round-16 loop reproduces the
Round-15 engine on P2 and P8, metric for metric.

Every control, reference, challenger, and twin runs fixed min-lot on holdout/IS/OOS at base
and 1.5x/1.3x stress, a continuous 2011-2026 fixed window for the yearly table, and
continuous 2015-2026 Comp_Step500_Cap8_DD12 at base and stress. Neighbors run fixed IS and
OOS at base.

Exit 0 writes COMPLETE last. Exit 2 writes DATA_ABSENT.json when a Live4 symbol (the P2
control) has no M1 data. Exit 3 is an input error. Exit 4 writes ENGINE_PARITY_FAIL.json
and no verdicts. Metrics are never fabricated for a missing symbol, and live promotion stays
BLOCKED in every manifest and verdict.

Box example:

    python3 -m scripts.research.loop_tune.run_weekly_harvest_r16 \\
      --data-dir /workspace/c22-trade-journal/research/multi-symbol-20261202/data \\
      --xau-5751-trades /workspace/c22-5751-capital/results/trades.pkl \\
      --costs /workspace/c22-weekly-loop-tune/results/exness_live_specs.json \\
      --jobs 8 \\
      --output /workspace/c22-weekly-loop-tune/results/r16-weekly-harvest
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import run_weekly_challengers as wc_runner
from . import run_weekly_harvest as r15
from .weekly_challengers import BASE, SPLITS, STRESS, window_weeks
from .weekly_harvest import (
    COMP_STEP500_CAP8_DD12,
    CONTROL_TAGS,
    FIXED_MIN_LOT,
    LIVE4,
    SPLIT_NAMES,
    VERIFIED_HARVEST,
    ControlEvidence,
    HarvestMetrics,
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
    weekly_frame,
    yearly_table,
    years_positive,
)
from .weekly_harvest_r16 import (
    REFERENCE_ROLE,
    R16Variant,
    as_r16,
    build_r16_variants,
    run_harvest_r16,
    trail_view,
    variant_tables_r16,
)

ROUND_ID = "R16_weekly_harvest"
JUDGED_ROLES = ("primary", "extension")
FULL_PLAN_ROLES = ("control", REFERENCE_ROLE) + JUDGED_ROLES
# P2 and P8 replays repeated on the Round-16 loop: (mode, window, scenario).
PARITY_RUNS = (
    ("fixed", "oos", BASE.name),
    ("fixed", "oos", STRESS.name),
    ("compound", "comp", BASE.name),
)


@dataclass(frozen=True)
class Replay(r15.RunSpec):
    """One portfolio replay. `parity` reruns a Round-15 control on the Round-16 loop."""

    parity: bool = False


def engine_of(variant) -> str:
    return "R16" if isinstance(variant, R16Variant) else "R15"


def ring_of(variant, variants) -> list[str]:
    return [n.name for n in variants if n.neighbors_of == variant.name]


def select_variants(catalog, only):
    """Named variants with their own rings; the A0, P2, and P8 controls are always kept."""
    if not only:
        return catalog
    by_name = {v.name: v for v in catalog}
    unknown = sorted(set(only) - set(by_name))
    if unknown:
        raise ValueError(f"unknown --only variants: {unknown}")
    keep = set(only) | {n for n in r15.ALWAYS_KEEP if n in by_name}
    keep |= {v.name for v in catalog if v.neighbors_of in keep}
    return tuple(v for v in catalog if v.name in keep)


def run_plan(role: str, *, compounding: bool, yearly: bool) -> list[tuple[str, str, str]]:
    return r15.run_plan(
        "control" if role in FULL_PLAN_ROLES else role, compounding=compounding, yearly=yearly
    )


# --------------------------------------------------------------------------------------
# Runs (fork-shared state so --jobs reuses the parent's loaded markets)
# --------------------------------------------------------------------------------------

_STATE: dict = {}


def _execute(spec: Replay) -> dict:
    st = _STATE
    variant = st["variants"][spec.variant]
    start, end = st["windows"][spec.window]
    result = run_harvest_r16(
        as_r16(variant) if spec.parity else variant,
        st["markets"],
        st["costs"],
        r15.SCENARIOS[spec.scenario],
        start,
        end,
        external=st["external"],
        lot_policy=st["policies"][spec.mode],
        price_basis=st["price_basis"],
        split=spec.window,
        start_equity=st["start_equity"],
        external_scale=st["external_scale"],
        panel_cache=st["panels"],
    )
    out = {
        "spec": spec,
        "metrics": harvest_metrics(result),
        "skips": result.skips,
        "flags": result.flags,
    }
    if spec.parity:
        return out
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
            name = f"{spec.variant}__{spec.mode}__{spec.window}__{spec.scenario}.csv"
            pd.DataFrame(result.trades).to_csv(st["trades_dir"] / name, index=False)
    if base and spec.window in ("full", "comp"):
        out["yearly"] = [
            {"variant": spec.variant, "mode": spec.mode, "window": spec.window, **row}
            for row in yearly_table(result)
        ]
    return out


def _run_all(specs: list[Replay], jobs: int) -> list[dict]:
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
    """Build every signal table, panel, and trail view once, before any fork."""
    for v in variants:
        variant_tables_r16(v, markets, external, panels)
        for sleeve in v.sleeves:
            if not sleeve.anchor:
                trail_view(markets[sleeve.symbol], getattr(sleeve, "trail_tf", "H4"))


# --------------------------------------------------------------------------------------
# Engine parity, verdicts, head-to-head
# --------------------------------------------------------------------------------------


def _same(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def engine_parity(metrics: dict, parity_metrics: dict) -> list[dict]:
    """Each control rerun on the Round-16 loop against its Round-15 engine metrics."""
    rows = []
    for key, got in sorted(parity_metrics.items()):
        want = metrics[key].as_dict()
        diff = sorted(k for k, v in got.as_dict().items() if not _same(v, want[k]))
        rows.append(
            {
                "variant": key[0],
                "mode": key[1],
                "window": key[2],
                "scenario": key[3],
                "identical": not diff,
                "fields_off": diff,
                "r15_net_usd": want["net_usd"],
                "r16_net_usd": got.net_usd,
                "trades": want["trades"],
            }
        )
    return rows


def _design_of(variant) -> dict:
    """Per-family parameters of a variant, for the manifest."""
    out: dict = {}
    for sleeve in variant.sleeves:
        if sleeve.anchor or sleeve.family in out:
            continue
        out[sleeve.family] = {
            "rule": asdict(sleeve.rule),
            "plan": asdict(sleeve.plan),
            "carry_plan": None if sleeve.carry_plan is None else asdict(sleeve.carry_plan),
            "gate": None if sleeve.gate is None else asdict(sleeve.gate),
            "xs": None if sleeve.xs is None else asdict(sleeve.xs),
            "filters": [
                {"filter": type(f).__name__, **asdict(f)} for f in getattr(sleeve, "filters", ())
            ],
            "trail_tf": getattr(sleeve, "trail_tf", "H4"),
        }
    sizing, budget = getattr(variant, "sizing", None), getattr(variant, "budget", None)
    out["sizing"] = None if sizing is None else asdict(sizing)
    out["usd_budget"] = None if budget is None else asdict(budget)
    return out


def _head_to_head(variants, metrics, years, verdicts, breaches) -> list[dict]:
    """One row per fully measured variant: controls, V references, and W challengers."""
    verdict_of = {v["candidate"]: v["verdict"] for v in verdicts}
    controls = {
        tag: metrics.get((name, "fixed", "oos", BASE.name)) for tag, name in CONTROL_TAGS.items()
    }
    rows = []
    for v in variants:
        if v.role not in FULL_PLAN_ROLES:
            continue
        row = {
            "variant": v.name,
            "family": v.family,
            "role": v.role,
            "universe": v.universe,
            "guard": v.guard.name,
            "engine": engine_of(v),
        }
        for split in ("oos", "is", "holdout"):
            m = metrics[(v.name, "fixed", split, BASE.name)]
            row.update(
                {
                    f"{split}_pos_wks_pct": m.pos_weeks_pct,
                    f"{split}_net_usd": m.net_usd,
                    f"{split}_max_dd_pct": m.max_dd_pct,
                    f"{split}_max_dry_wks": m.max_non_pos_streak,
                    f"{split}_pf": m.profit_factor,
                    f"{split}_trades": m.trades,
                }
            )
        oos = metrics[(v.name, "fixed", "oos", BASE.name)]
        row["oos_stress_net_usd"] = metrics[(v.name, "fixed", "oos", STRESS.name)].net_usd
        for tag, ctrl in controls.items():
            row[f"oos_pos_wks_vs_{tag}_pp"] = (
                None if ctrl is None else oos.pos_weeks_pct - ctrl.pos_weeks_pct
            )
        yp = years(v.name)
        row["years_positive"] = None if yp is None else yp["positive"]
        row["years_total"] = None if yp is None else yp["total"]
        comp = metrics.get((v.name, "compound", "comp", BASE.name))
        comp_stress = metrics.get((v.name, "compound", "comp", STRESS.name))
        row["comp_ending_equity"] = None if comp is None else comp.ending_equity
        row["comp_max_dd_peak_pct"] = None if comp is None else comp.max_dd_peak_pct
        row["comp_return_sharpe"] = None if comp is None else comp.return_sharpe
        row["comp_stress_ending_equity"] = (
            None if comp_stress is None else comp_stress.ending_equity
        )
        row["zero_swap_breaches"] = breaches[v.name]
        row["verdict"] = verdict_of.get(v.name, "")
        rows.append(row)
    return rows


def _fmt(value, spec: str) -> str:
    return "-" if value is None else format(value, spec)


def _print_board(rows: list[dict], verdicts: list[dict], warnings: list[str]) -> None:
    print(
        f"{'variant':<38} {'eng':<3} {'oos+w%':>6} {'is+w%':>6} {'hld+w%':>6} {'oosnet':>9} "
        f"{'oosmdd%':>7} {'dry':>3} {'stress':>9} {'yrs+':>5} {'comp_end':>10} {'cmdd%':>6}"
    )
    for r in rows:
        yrs = "-" if r["years_positive"] is None else f"{r['years_positive']}/{r['years_total']}"
        print(
            f"{r['variant']:<38} {r['engine']:<3} {r['oos_pos_wks_pct']:>6.1f} "
            f"{r['is_pos_wks_pct']:>6.1f} {r['holdout_pos_wks_pct']:>6.1f} "
            f"{r['oos_net_usd']:>9.2f} {r['oos_max_dd_pct']:>7.1f} {r['oos_max_dry_wks']:>3} "
            f"{r['oos_stress_net_usd']:>9.2f} {yrs:>5} "
            f"{_fmt(r['comp_ending_equity'], '.1f'):>10} "
            f"{_fmt(r['comp_max_dd_peak_pct'], '.1f'):>6}"
        )
    for v in verdicts:
        causes = ",".join(v["root_causes"]) or "-"
        print(f"VERDICT {v['candidate']}: {v['verdict']} root_causes={causes}")
    for w in warnings:
        print(f"WARNING {w}")


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------


def execute(args: argparse.Namespace) -> dict:
    output = Path(args.output)
    if output.exists() and not args.list_data:
        raise FileExistsError(f"refusing to overwrite research output: {output}")
    costs, cost_report = load_harvest_costs(args.costs)
    external = None
    if args.xau_5751_trades:
        external = wc_runner.read_external_trades(Path(args.xau_5751_trades), args.tz)
    catalog = build_r16_variants(
        use_5751=external is not None,
        f15_signal_hour=args.f15_signal_hour,
        r15_reference=not args.skip_r15_reference,
    )
    variants = select_variants(catalog, args.only)
    needed = sorted({s for v in variants for s in v.symbols})
    unknown = [s for s in needed if s not in costs]
    if unknown:
        raise ValueError(f"no cost row for {unknown}; pass --costs")
    overrides = wc_runner._parse_symbol_files(args.symbol_file)
    data_dir = Path(args.data_dir) if args.data_dir else None
    files = {s: overrides.get(s) or r15.discover_symbol_files(data_dir, s) for s in needed}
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
            "round_id": args.round_id,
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
        r15._log(f"loaded {symbol}: {len(m1):,} M1 bars in {time.time() - tic:.1f}s")
        del m1

    windows = r15._windows(split_table)
    panels: dict = {}
    _prewarm(runnable, markets, external, panels)
    by_name = {v.name: v for v in runnable}
    policies = {
        "fixed": FIXED_MIN_LOT,
        "compound": replace(
            COMP_STEP500_CAP8_DD12, scale_anchor=args.anchor_compounding == "scale"
        ),
    }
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
        policies=policies,
    )
    specs = [
        Replay(v.name, mode, window, scen)
        for v in runnable
        for mode, window, scen in run_plan(
            v.role, compounding=not args.skip_compounding, yearly=not args.skip_yearly
        )
    ]
    planned = {s.key for s in specs}
    specs += [
        Replay(name, *run, parity=True)
        for name in CONTROL_TAGS.values()
        for run in PARITY_RUNS
        if (name, *run) in planned
    ]
    tic = time.time()
    outputs = _run_all(specs, args.jobs)
    r15._log(
        f"ran {len(specs)} portfolio replays in {time.time() - tic:.1f}s with {args.jobs} job(s)"
    )

    metrics: dict[tuple, HarvestMetrics] = {}
    parity_metrics: dict[tuple, HarvestMetrics] = {}
    summary, weekly_rows, yearly_rows, diagnostics, oos_skips = [], [], [], {}, {}
    for out in outputs:
        spec, m = out["spec"], out["metrics"]
        if spec.parity:
            parity_metrics[spec.key] = m
            continue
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
                "engine": engine_of(v),
                "mode": spec.mode,
                "lot_policy": policies[spec.mode].name,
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
            oos_skips[v.name] = out["skips"]

    parity_rows = engine_parity(metrics, parity_metrics)
    if not all(row["identical"] for row in parity_rows):
        payload = {
            "event": "engine_parity_fail",
            "status": "ENGINE_PARITY_FAIL",
            "measured": False,
            "round_id": args.round_id,
            "engine_parity": parity_rows,
            "live_promotion": "BLOCKED",
            "exit_code": 4,
        }
        (output / "ENGINE_PARITY_FAIL.json").write_text(json.dumps(payload, indent=2) + "\n")
        return payload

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
    if not parity_rows:
        warnings.append("Engine parity not measured: no P2/P8 control replay in this run.")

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
        controls[tag] = None
        if name in by_name:
            controls[tag] = ControlEvidence(
                fixed(name),
                metrics.get((name, "compound", "comp", BASE.name)),
                VERIFIED_HARVEST.get(name) if use_verified else None,
            )

    def ring_counts(name):
        ring = ring_of(by_name[name], runnable)
        return {
            "neighbors": len(ring),
            "is_positive": sum(metrics[(n, "fixed", "is", BASE.name)].net_usd > 0 for n in ring),
            "oos_positive": sum(metrics[(n, "fixed", "oos", BASE.name)].net_usd > 0 for n in ring),
        }

    stability = {
        v.name: ring_counts(v.name)
        for v in runnable
        if v.role == "control" and ring_of(v, runnable)
    }
    breaches = {
        v.name: sum(m.zero_swap_breaches for k, m in metrics.items() if k[0] == v.name)
        for v in runnable
    }

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_path = Path(args.root_cause_log) if args.root_cause_log else output / "ROOT_CAUSE_LOG.md"
    jsonl_path = log_path.with_suffix(".jsonl")

    def log(verdict: dict) -> None:
        append_harvest_root_cause(
            log_path,
            HarvestRootCause(
                timestamp=stamp,
                round_id=args.round_id,
                candidate=verdict["candidate"],
                verdict=verdict["verdict"],
                root_causes=tuple(verdict["root_causes"]),
                evidence=verdict["evidence"],
                next_action=harvest_next_action(verdict["verdict"], verdict["root_causes"]),
            ),
            jsonl_path,
        )

    verdicts = []
    for v in variants:
        if v.role not in JUDGED_ROLES:
            continue
        if v.name not in by_name:
            verdict = {
                "candidate": v.name,
                "verdict": "NOT_MEASURED",
                "beats": dict.fromkeys(CONTROL_TAGS, False),
                "checks": {},
                "root_causes": ["DATA_ABSENT"],
                "neighbors": {"count": 0, "is_positive": 0, "oos_positive": 0},
                "live_promotion": "BLOCKED",
                "evidence": {"universe": v.universe, "missing_symbols": missing},
                "rationale": v.rationale,
                "neighbor_names": [],
            }
            verdicts.append(verdict)
            log(verdict)
            continue
        ring = ring_of(v, runnable)
        neighbors = [
            (metrics[(n, "fixed", "is", BASE.name)], metrics[(n, "fixed", "oos", BASE.name)])
            for n in ring
        ]
        compound = metrics.get((v.name, "compound", "comp", BASE.name))
        cm, sm = fixed(v.name), fixed(v.name, STRESS.name)
        verdict = harvest_verdict(
            v.name,
            cm,
            sm,
            compound,
            controls,
            neighbors,
            zero_swap_breaches=breaches[v.name],
            diagnostics=diagnostics.get(v.name, {}),
        )
        evidence = {
            "universe": v.universe,
            "engine": engine_of(v),
            "oos_pos_wks_pct": cm["oos"].pos_weeks_pct,
            "is_pos_wks_pct": cm["is"].pos_weeks_pct,
            "holdout_pos_wks_pct": cm["holdout"].pos_weeks_pct,
            "oos_max_dd_pct": cm["oos"].max_dd_pct,
            "oos_max_dry_wks": cm["oos"].max_non_pos_streak,
            "oos_net_usd": cm["oos"].net_usd,
            "is_net_usd": cm["is"].net_usd,
            "holdout_net_usd": cm["holdout"].net_usd,
            "oos_pf": cm["oos"].profit_factor,
            "oos_trades": cm["oos"].trades,
            "oos_skips": oos_skips.get(v.name, {}),
            "stress_net_usd": {s: round(sm[s].net_usd, 2) for s in SPLIT_NAMES},
            "compound_ending_equity": None if compound is None else compound.ending_equity,
            "compound_max_dd_peak_pct": None if compound is None else compound.max_dd_peak_pct,
            "compound_return_sharpe": None if compound is None else compound.return_sharpe,
            "zero_swap_breaches": breaches[v.name],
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
        log(verdict)

    board = _head_to_head(runnable, metrics, years, verdicts, breaches)
    wc_runner._write_csv(output / "summary.csv", summary)
    wc_runner._write_csv(output / "weekly_pnl.csv", weekly_rows)
    wc_runner._write_csv(output / "yearly.csv", yearly_rows)
    wc_runner._write_csv(output / "head_to_head.csv", board)
    (output / "verdicts.json").write_text(json.dumps(verdicts, indent=2, default=str) + "\n")
    r15_catalog = build_harvest_variants(
        use_5751=external is not None, f15_signal_hour=args.f15_signal_hour
    )
    manifest = {
        "event": "measured",
        "status": "MEASURED",
        "measured": True,
        "round_id": args.round_id,
        "catalog_sha256": catalog_fingerprint(catalog),
        "r15_catalog_sha256": catalog_fingerprint(r15_catalog),
        "engines": {
            "R15": "weekly_harvest.run_harvest (unchanged): controls, P2 ring, V1-V5 references",
            "R16": "weekly_harvest_r16.run_harvest_r16: W1-W5, twins, W4x, and their rings",
        },
        "engine_parity": parity_rows,
        "selected_variants": [v.name for v in variants],
        "variants": {
            v.name: {
                "family": v.family,
                "role": v.role,
                "universe": v.universe,
                "engine": engine_of(v),
                "guard": asdict(v.guard),
                "neighbors_of": v.neighbors_of,
                "rationale": v.rationale,
                "sleeves": [s.name for s in v.sleeves],
                "design": _design_of(v),
            }
            for v in variants
        },
        "splits": split_table,
        "windows": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in windows.items()},
        "weeks_per_split": {s: int(len(window_weeks(*windows[s]))) for s in SPLIT_NAMES},
        "price_basis": args.price_basis,
        "start_equity": args.start_equity,
        "f15_signal_close_hour_utc": args.f15_signal_hour,
        "lot_policies": {k: asdict(p) for k, p in policies.items()},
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
        "zero_swap_breaches": breaches,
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
    _print_board(board, verdicts, warnings)
    manifest["exit_code"] = 0
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = r15.build_parser()
    parser.description = __doc__
    parser.set_defaults(round_id=ROUND_ID)
    parser.add_argument(
        "--skip-r15-reference",
        action="store_true",
        help="do not replay Round-15 V1-V5 beside the W challengers",
    )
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
