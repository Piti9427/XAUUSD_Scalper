"""Run the weekly-income challenger suite on real M1 data.

Exit 0 writes COMPLETE last. Exit 2 writes DATA_ABSENT.json when the R6b control cannot be
built. Exit 3 is an input error. Metrics are never fabricated for a missing symbol.

Example (box):

    python3 -m scripts.research.loop_tune.run_weekly_challengers \\
      --data-dir /workspace/c22-trade-journal/research/multi-symbol-20261202/data \\
      --xau-5751-trades /path/to/5751_trades.csv \\
      --output /workspace/c22-trade-journal/research/weekly-challengers-r8
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .weekly_challengers import (
    BASE,
    SPLITS,
    STRESS,
    VERIFIED_BENCHMARKS,
    RootCauseRecord,
    append_root_cause,
    build_variants,
    challenger_verdict,
    load_costs,
    metrics_for,
    next_action_for,
    prepare_market,
    run_portfolio,
    split_bounds,
    trade_diagnostics,
    window_weeks,
)

SYMBOL_ALIASES = {
    "XAUUSD": ("XAUUSD", "GOLD"),
    "SPXUSD": ("SPXUSD", "US500", "SPX500", "USA500"),
    "NSXUSD": ("NSXUSD", "USTEC", "NAS100", "US100", "NDX100"),
    "WTIUSD": ("WTIUSD", "XTIUSD", "USOIL"),
    "XAGUSD": ("XAGUSD", "SILVER"),
}
PICKLE_SUFFIXES = (".pkl", ".pkl.gz", ".pickle")
DATA_SUFFIXES = (".csv", ".csv.gz", ".txt", ".parquet") + PICKLE_SUFFIXES
_TOKEN = r"(?<![A-Z0-9]){}(?![A-Z0-9])"
OTHER_TF = re.compile(_TOKEN.format(r"(M2|M3|M5|M10|M15|M30|H1|H2|H4|H6|H8|H12|D1|W1|MN1|TICKS?)"))
M1_TOKEN = re.compile(_TOKEN.format(r"(M1|1M|1MIN|MINUTE)"))
TIME_COLUMNS = ("time", "timestamp", "datetime", "date_time", "gmt_time", "local_time",
                "time_utc", "utc", "dt")  # fmt: skip
ENTRY_COLUMNS = ("entry_time", "open_time", "time_open", "opentime", "entry_ts", "entered_at",
                 "entry_dt", "entry_datetime", "entry_timestamp", "opened_at", "time_entry")  # fmt: skip
EXIT_COLUMNS = ("exit_time", "close_time", "time_close", "closetime", "exit_ts", "exited_at",
                "exit_dt", "exit_datetime", "exit_timestamp", "closed_at", "time_exit")  # fmt: skip
NET_COLUMNS = ("net_usd", "net", "pnl_usd", "pnl", "net_profit", "profit_net", "net_pnl", "pnl_net")
DIRECTION_COLUMNS = ("direction", "side", "type", "dir")
LOT_COLUMNS = ("lots", "lot", "volume", "size")
ROLES_WITH_STRESS = ("reference", "primary", "extension")


# --------------------------------------------------------------------------------------
# Data discovery and loading
# --------------------------------------------------------------------------------------


def _is_data_file(path: Path) -> bool:
    name = path.name.lower()
    return path.is_file() and any(name.endswith(s) for s in DATA_SUFFIXES)


def discover_files(data_dir: Path | None, symbol: str) -> list[Path]:
    """M1 files for `symbol`. Other-timeframe and trade-list files are ignored."""
    if data_dir is None or not Path(data_dir).is_dir():
        return []
    aliases = SYMBOL_ALIASES.get(symbol, (symbol,))
    found = []
    for path in sorted(Path(data_dir).rglob("*")):
        if not _is_data_file(path):
            continue
        rel = str(path.relative_to(data_dir)).upper()
        if not any(alias in rel for alias in aliases) or "TRADE" in rel:
            continue
        if OTHER_TF.search(rel):
            continue
        found.append(path)
    tagged = [p for p in found if M1_TOKEN.search(str(p.relative_to(data_dir)).upper())]
    return tagged or found


def _clean_columns(frame: pd.DataFrame) -> pd.DataFrame:
    names = [re.sub(r"[<>]", "", str(c)).strip().lower().replace(" ", "_") for c in frame.columns]
    return frame.set_axis(names, axis=1)


def _sniff_sep(path: Path) -> str:
    opener = gzip.open if path.name.lower().endswith(".gz") else open
    with opener(path, "rt") as handle:
        line = handle.readline()
    for sep in ("\t", ";", ","):
        if sep in line:
            return sep
    return r"\s+"


def _is_pickle(path: Path) -> bool:
    return any(Path(path).name.lower().endswith(s) for s in PICKLE_SUFFIXES)


def _frame_from_object(obj, path: Path, symbol: str | None = None) -> pd.DataFrame:
    """DataFrame from a pickled payload: frame, MT5 rates array, records, or a keyed dict."""
    if isinstance(obj, pd.DataFrame):
        return obj
    if isinstance(obj, np.ndarray) and obj.dtype.names:
        return pd.DataFrame.from_records(obj)
    if isinstance(obj, (list, tuple)) and obj and all(isinstance(r, dict) for r in obj):
        return pd.DataFrame(list(obj))
    if isinstance(obj, dict) and obj:
        items = [(re.sub(r"[^A-Z0-9]", "", str(k).upper()), v) for k, v in obj.items()]
        tables = [(k, v) for k, v in items if isinstance(v, (pd.DataFrame, np.ndarray, dict))]
        if symbol:
            aliases = SYMBOL_ALIASES.get(symbol, (symbol,))
            hits = [v for k, v in tables if any(a in k for a in aliases)]
            if len(hits) == 1:
                return _frame_from_object(hits[0], path)
        tagged = [v for k, v in tables if M1_TOKEN.search(k) or k in ("M1", "1MIN")]
        if len(tagged) == 1:
            return _frame_from_object(tagged[0], path, symbol)
        for key in ("RATES", "BARS", "DATA", "TRADES", "FRAME", "DF"):
            match = [v for k, v in tables if k == key]
            if match:
                return _frame_from_object(match[0], path, symbol)
        if len(tables) == 1:
            return _frame_from_object(tables[0][1], path, symbol)
        if all(isinstance(v, (list, np.ndarray, pd.Series)) for _, v in items):
            return pd.DataFrame(obj)
    raise ValueError(f"{path}: unsupported pickle payload {type(obj).__name__}")


def _parse_times(values: pd.Series) -> pd.DatetimeIndex:
    if pd.api.types.is_datetime64_any_dtype(values):
        return pd.DatetimeIndex(values)
    if pd.api.types.is_numeric_dtype(values):
        top = float(np.nanmax(np.abs(values.to_numpy(float))))
        unit = "ns" if top > 1e17 else "us" if top > 1e14 else "ms" if top > 1e11 else "s"
        return pd.DatetimeIndex(pd.to_datetime(values.to_numpy(np.int64), unit=unit))
    text = values.astype(str).str.strip()
    try:
        return pd.DatetimeIndex(pd.to_datetime(text))
    except (ValueError, TypeError):
        return pd.DatetimeIndex(pd.to_datetime(text, format="%Y%m%d %H%M%S"))


def _ohlc_from(frame: pd.DataFrame, path: Path) -> pd.DataFrame:
    cols = set(frame.columns)
    if {"open", "high", "low", "close"} <= cols:
        return frame[["open", "high", "low", "close"]].astype(float)
    for bid_fmt, ask_fmt in (("bid_{}", "ask_{}"), ("bid{}", "ask{}"), ("{}_bid", "{}_ask")):
        bid = [bid_fmt.format(c) for c in ("open", "high", "low", "close")]
        ask = [ask_fmt.format(c) for c in ("open", "high", "low", "close")]
        if set(bid + ask) <= cols:
            mid = (frame[bid].to_numpy(float) + frame[ask].to_numpy(float)) / 2.0
            return pd.DataFrame(mid, columns=["open", "high", "low", "close"], index=frame.index)
    raise ValueError(f"{path}: no open/high/low/close columns in {sorted(cols)}")


def read_ohlc_file(path: Path, tz: str = "UTC", symbol: str | None = None) -> pd.DataFrame:
    path = Path(path)
    if path.name.lower().endswith(".parquet") or _is_pickle(path):
        if _is_pickle(path):
            # Pickles execute code on load; only point this at research files you produced.
            frame = _frame_from_object(pd.read_pickle(path), path, symbol)
        else:
            frame = pd.read_parquet(path)
        if isinstance(frame.index, pd.DatetimeIndex):
            frame = frame.reset_index()
    else:
        sep = _sniff_sep(path)
        frame = pd.read_csv(path, sep=sep, engine="python" if sep == r"\s+" else "c")
        if not any(ch.isalpha() for ch in "".join(map(str, frame.columns))):
            frame = pd.read_csv(path, sep=sep, header=None)
            width = frame.shape[1]
            if width >= 6 and not str(frame.iat[0, 1]).replace(".", "", 1).isdigit():
                names = ["date", "time", "open", "high", "low", "close"]
            else:
                names = ["time", "open", "high", "low", "close"]
            frame.columns = names + [f"extra_{i}" for i in range(width - len(names))]
    frame = _clean_columns(frame)
    if "date" in frame.columns and "time" in frame.columns:
        stamps = _parse_times(frame["date"].astype(str) + " " + frame["time"].astype(str))
    else:
        column = next((c for c in TIME_COLUMNS if c in frame.columns), None)
        if column is None and "date" in frame.columns:
            column = "date"
        if column is None:
            column = frame.columns[0]
        stamps = _parse_times(frame[column])
    if stamps.tz is None:
        stamps = stamps.tz_localize(tz)
    out = _ohlc_from(frame, path).set_axis(stamps.tz_convert("UTC").as_unit("ns"))
    out = out.dropna()
    body = out[["open", "close"]]
    sane = (out.high >= body.max(axis=1) - 1e-12) & (out.low <= body.min(axis=1) + 1e-12)
    return out[sane]


def read_m1(paths: list[Path], tz: str = "UTC", symbol: str | None = None) -> pd.DataFrame:
    """Concatenate M1 files. Separate bid/ask files are averaged to a midpoint."""
    if not paths:
        raise ValueError("no M1 files")
    upper = [str(p.name).upper() for p in paths]
    bid = [p for p, n in zip(paths, upper) if re.search(_TOKEN.format("BID"), n)]
    ask = [p for p, n in zip(paths, upper) if re.search(_TOKEN.format("ASK"), n)]
    if bid and ask:
        b = _concat([read_ohlc_file(p, tz, symbol) for p in bid])
        a = _concat([read_ohlc_file(p, tz, symbol) for p in ask])
        common = b.index.intersection(a.index)
        return (b.loc[common] + a.loc[common]) / 2.0
    return _concat([read_ohlc_file(p, tz, symbol) for p in (bid or paths)])


def _concat(frames: list[pd.DataFrame]) -> pd.DataFrame:
    out = pd.concat(frames).sort_index()
    return out[~out.index.duplicated(keep="last")]


def read_external_trades(path: Path, tz: str = "UTC") -> pd.DataFrame:
    """5751 trade list (CSV or pickle) -> entry_ns, exit_ns, net_usd, direction, lots."""
    path = Path(path)
    if _is_pickle(path):
        frame = _frame_from_object(pd.read_pickle(path), path)
        if isinstance(frame.index, pd.DatetimeIndex):
            frame = frame.reset_index()
    else:
        frame = pd.read_csv(path, sep=_sniff_sep(path))
    frame = _clean_columns(frame)
    entry_col = next((c for c in ENTRY_COLUMNS if c in frame.columns), None)
    if entry_col is None and "index" in frame.columns:
        entry_col = "index"
    exit_col = next((c for c in EXIT_COLUMNS if c in frame.columns), None)
    if entry_col is None or exit_col is None:
        raise ValueError(f"{path}: need entry and exit time columns, got {list(frame.columns)}")
    net_col = next((c for c in NET_COLUMNS if c in frame.columns), None)
    if net_col is not None:
        net = frame[net_col].astype(float)
    elif "profit" in frame.columns:
        net = frame["profit"].astype(float)
        for extra in ("swap", "commission", "fee"):
            if extra in frame.columns:
                net = net + frame[extra].fillna(0.0).astype(float)
    else:
        raise ValueError(f"{path}: need a net/pnl or profit column")
    direction = np.zeros(len(frame), dtype=int)
    dir_col = next((c for c in DIRECTION_COLUMNS if c in frame.columns), None)
    if dir_col is not None:
        text = frame[dir_col].astype(str).str.strip().str.lower()
        direction = np.where(
            text.isin(["1", "buy", "long", "b"]),
            1,
            np.where(text.isin(["-1", "sell", "short", "s"]), -1, 0),
        )

    def stamps(col):
        idx = _parse_times(frame[col])
        idx = idx.tz_localize(tz) if idx.tz is None else idx
        return idx.tz_convert("UTC").as_unit("ns").asi8

    lot_col = next((c for c in LOT_COLUMNS if c in frame.columns), None)
    out = pd.DataFrame(
        {
            "entry_ns": stamps(entry_col),
            "exit_ns": stamps(exit_col),
            "net_usd": net.to_numpy(float),
            "direction": direction,
            "lots": frame[lot_col].to_numpy(float) if lot_col else np.full(len(frame), np.nan),
        }
    )
    if (out.exit_ns < out.entry_ns).any():
        raise ValueError(f"{path}: exit before entry")
    return out.sort_values(["entry_ns", "exit_ns"], kind="stable").reset_index(drop=True)


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------


def _parse_symbol_files(items: list[str]) -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--symbol-file needs SYMBOL=PATH, got {item}")
        symbol, path = item.split("=", 1)
        path = Path(path)
        files = sorted(p for p in path.rglob("*") if _is_data_file(p)) if path.is_dir() else [path]
        out.setdefault(symbol.upper(), []).extend(files)
    return out


def _parse_splits(items: list[str], oos_end: str | None) -> dict[str, tuple[str, str]]:
    table = dict(SPLITS)
    if oos_end:
        table["oos"] = (table["oos"][0], oos_end)
    for item in items or []:
        name, _, span = item.partition("=")
        start, _, end = span.partition(":")
        if name not in SPLITS or not start or not end:
            raise ValueError(f"--split needs holdout|is|oos=START:END, got {item}")
        table[name] = (start, end)
    return table


def _metric_row(variant, split, scenario, metrics, result) -> dict:
    row = {
        "variant": variant.name,
        "family": variant.family,
        "role": variant.role,
        "split": split,
        "scenario": scenario,
    }
    row.update(metrics.as_dict())
    row["ending_equity"] = result.ending_equity
    row["skips"] = json.dumps(result.skips, sort_keys=True)
    return row


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("")
        return
    fields = list(rows[0].keys())
    for row in rows[1:]:
        fields += [k for k in row if k not in fields]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _parity(engine: dict, verified: dict) -> dict:
    out = {}
    for split, ref in verified.items():
        got = engine.get(split)
        if got is None:
            continue
        out[split] = {
            key: {
                "engine": got.get(key),
                "verified": value,
                "delta": None if got.get(key) is None else got[key] - value,
            }
            for key, value in ref.items()
        }
    return out


def _parity_warnings(parity: dict) -> list[str]:
    warnings = []
    for split, rows in parity.items():
        pos = rows.get("pos_weeks_pct")
        pf = rows.get("profit_factor")
        if pos and pos["delta"] is not None and abs(pos["delta"]) > 3.0:
            warnings.append(f"R6b_ref {split} +Wks% off verified by {pos['delta']:+.1f}pp")
        if pf and pf["delta"] is not None and abs(pf["delta"]) > 0.2:
            warnings.append(f"R6b_ref {split} PF off verified by {pf['delta']:+.3f}")
    return warnings


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def execute(args: argparse.Namespace) -> dict:
    output = Path(args.output)
    if output.exists() and not args.list_data:
        raise FileExistsError(f"refusing to overwrite research output: {output}")
    costs = load_costs(args.costs)
    external = None
    if args.xau_5751_trades:
        external = read_external_trades(Path(args.xau_5751_trades), args.tz)
    variants = build_variants(
        use_5751=external is not None, risk_pct=args.risk_pct, external_scale=args.xau_5751_scale
    )
    if args.only:
        keep = set(args.only) | {"R6b_ref"}
        keep |= {v.name for v in variants if v.neighbors_of in keep}
        variants = tuple(v for v in variants if v.name in keep)
    needed = sorted({s for v in variants for s in v.symbols})
    unknown = [s for s in needed if s not in costs]
    if unknown:
        raise ValueError(f"no cost row for {unknown}; pass --costs")
    overrides = _parse_symbol_files(args.symbol_file)
    if args.xau_m1:
        overrides["XAUUSD"] = _parse_symbol_files([f"XAUUSD={args.xau_m1}"])["XAUUSD"]
    data_dir = Path(args.data_dir) if args.data_dir else None
    files = {s: overrides.get(s) or discover_files(data_dir, s) for s in needed}
    missing = [s for s in needed if not files[s]]
    discovery = {s: [str(p) for p in paths] for s, paths in files.items()}
    if args.list_data:
        payload = {"status": "LIST_DATA", "files": discovery, "missing": missing, "exit_code": 0}
        print(json.dumps(payload, indent=2))
        return payload
    split_table = _parse_splits(args.split, args.oos_end)
    control = next(v for v in variants if v.name == "R6b_ref")
    if any(s in missing for s in control.symbols):
        output.mkdir(parents=True)
        payload = {
            "event": "data_absent",
            "status": "DATA_ABSENT",
            "measured": False,
            "missing": missing,
            "data_dir": str(data_dir) if data_dir else None,
            "files": discovery,
            "exit_code": 2,
        }
        (output / "DATA_ABSENT.json").write_text(json.dumps(payload, indent=2) + "\n")
        return payload
    runnable = [v for v in variants if not any(s in missing for s in v.symbols)]
    skipped = [v.name for v in variants if v not in runnable]

    output.mkdir(parents=True)
    (output / "trades").mkdir()
    markets = {}
    data_audit = {}
    for symbol in sorted({s for v in runnable for s in v.symbols}):
        tic = time.time()
        m1 = read_m1(files[symbol], args.tz)
        markets[symbol] = prepare_market(symbol, m1)
        data_audit[symbol] = {
            "files": len(files[symbol]),
            "rows": int(len(m1)),
            "first_bar": str(m1.index[0]),
            "last_bar": str(m1.index[-1]),
        }
        _log(f"loaded {symbol}: {len(m1):,} M1 bars in {time.time() - tic:.1f}s")
        del m1

    rows: list[dict] = []
    weekly_rows: list[dict] = []
    metrics: dict[tuple[str, str, str], object] = {}
    diagnostics: dict[str, dict] = {}
    for variant in runnable:
        scenarios = (BASE, STRESS) if variant.role in ROLES_WITH_STRESS else (BASE,)
        for split in ("holdout", "is", "oos"):
            start, end = split_bounds(split, split_table)
            for scen in scenarios:
                tic = time.time()
                result = run_portfolio(
                    variant,
                    markets,
                    costs,
                    scen,
                    start,
                    end,
                    external=external,
                    price_basis=args.price_basis,
                    split=split,
                )
                m = metrics_for(result)
                metrics[(variant.name, split, scen.name)] = m
                rows.append(_metric_row(variant, split, scen.name, m, result))
                if scen is BASE:
                    if split == "oos":
                        diagnostics[variant.name] = trade_diagnostics(result)
                    for week, pnl in result.week_pnl().items():
                        weekly_rows.append(
                            {
                                "variant": variant.name,
                                "split": split,
                                "week_monday": week.date().isoformat(),
                                "pnl_usd": pnl,
                            }
                        )
                trades = pd.DataFrame(result.trades)
                trades.to_csv(
                    output / "trades" / f"{variant.name}__{split}__{scen.name}.csv", index=False
                )
                _log(
                    f"{variant.name:<36} {split:<7} {scen.name:<20} net={m.net_usd:>9.2f} "
                    f"pf={m.profit_factor if m.profit_factor is None else round(m.profit_factor, 3)} "
                    f"+wks={m.pos_weeks_pct:5.1f}% mdd={m.max_dd_pct:5.1f}% dry={m.max_non_pos_streak} "
                    f"({time.time() - tic:.1f}s)"
                )

    def split_metrics(name, scen=BASE.name):
        return {s: metrics[(name, s, scen)] for s in ("holdout", "is", "oos")}

    reference = split_metrics("R6b_ref")
    verified_r6b = VERIFIED_BENCHMARKS["R6b_ref"] if external is not None else None
    engine_r6b = {s: asdict(m) for s, m in reference.items()}
    engine_r6b["oos_stress"] = asdict(metrics[("R6b_ref", "oos", STRESS.name)])
    parity = _parity(engine_r6b, VERIFIED_BENCHMARKS["R6b_ref"])
    warnings = (
        _parity_warnings(parity)
        if external is not None
        else [
            "No --xau-5751-trades: R6 controls use a rule-based XAUUSD sleeve, so verified R6b "
            "numbers are not comparable and only the engine control gates the challengers."
        ]
    )
    unverified = sorted({s for v in runnable for s in v.symbols if not costs[s].verified})
    if unverified:
        warnings.append(f"Unverified cost rows used: {unverified}. Pass --costs to pin them.")

    verdicts = []
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log_path = Path(args.root_cause_log) if args.root_cause_log else output / "ROOT_CAUSE_LOG.md"
    for variant in runnable:
        if variant.role not in ("primary", "extension"):
            continue
        primary = (
            variant.name
            if variant.role == "primary"
            else next(
                (v.name for v in variants if v.family == variant.family and v.role == "primary"),
                None,
            )
        )
        neighbors = [
            metrics[(v.name, "is", BASE.name)]
            for v in runnable
            if v.neighbors_of is not None and v.neighbors_of == primary
        ]
        verdict = challenger_verdict(
            variant.name,
            split_metrics(variant.name),
            metrics[(variant.name, "oos", STRESS.name)],
            reference,
            neighbors,
            verified=verified_r6b,
            diagnostics=diagnostics.get(variant.name, {}),
        )
        cm = split_metrics(variant.name)
        evidence = {
            "oos_pos_wks_pct": cm["oos"].pos_weeks_pct,
            "oos_ref_pos_wks_pct": reference["oos"].pos_weeks_pct,
            "oos_max_dd_pct": cm["oos"].max_dd_pct,
            "oos_ref_max_dd_pct": reference["oos"].max_dd_pct,
            "oos_max_dry_wks": cm["oos"].max_non_pos_streak,
            "oos_net_usd": cm["oos"].net_usd,
            "oos_pf": cm["oos"].profit_factor,
            "oos_stress_pf": metrics[(variant.name, "oos", STRESS.name)].profit_factor,
            "is_net_usd": cm["is"].net_usd,
            "is_pf": cm["is"].profit_factor,
            "holdout_net_usd": cm["holdout"].net_usd,
            "holdout_pf": cm["holdout"].profit_factor,
            "holdout_max_dd_pct": cm["holdout"].max_dd_pct,
            "neighbors_is_positive": f"{sum(n.net_usd > 0 for n in neighbors)}/{len(neighbors)}",
            "failed_checks": [k for k, ok in verdict["checks"].items() if not ok],
        }
        verdict["evidence"] = evidence
        verdict["rationale"] = variant.rationale
        verdicts.append(verdict)
        append_root_cause(
            log_path,
            RootCauseRecord(
                timestamp=stamp,
                round_id=args.round_id,
                candidate=variant.name,
                verdict=verdict["verdict"],
                root_causes=tuple(verdict["root_causes"]),
                evidence=evidence,
                next_action=next_action_for(verdict["verdict"], verdict["root_causes"]),
            ),
        )
    for name in skipped:
        append_root_cause(
            log_path,
            RootCauseRecord(
                timestamp=stamp,
                round_id=args.round_id,
                candidate=name,
                verdict="NOT_MEASURED",
                root_causes=("DATA_ABSENT",),
                evidence={"missing_symbols": missing},
                next_action="Provide M1 data for the missing symbols and rerun.",
            ),
        )

    _write_csv(output / "summary.csv", rows)
    _write_csv(output / "weekly_pnl.csv", weekly_rows)
    (output / "verdicts.json").write_text(json.dumps(verdicts, indent=2, default=str) + "\n")
    manifest = {
        "event": "measured",
        "status": "MEASURED",
        "measured": True,
        "round_id": args.round_id,
        "splits": split_table,
        "weeks_per_split": {
            s: int(len(window_weeks(*split_bounds(s, split_table))))
            for s in ("holdout", "is", "oos")
        },
        "price_basis": args.price_basis,
        "risk_pct": args.risk_pct,
        "xau_5751_trades": args.xau_5751_trades,
        "xau_5751_scale": args.xau_5751_scale,
        "costs": {s: asdict(c) for s, c in costs.items() if s in markets},
        "scenarios": [asdict(BASE), asdict(STRESS)],
        "data_audit": data_audit,
        "skipped_variants": skipped,
        "missing_symbols": missing,
        "r6b_parity": parity,
        "warnings": warnings,
        "root_cause_log": str(log_path),
        "live_promotion": "BLOCKED",
        "execution_review": "INCONCLUSIVE",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    (output / "COMPLETE").write_text("Every runnable variant measured on holdout, IS, and OOS.\n")
    _print_board(verdicts, metrics, warnings)
    manifest["exit_code"] = 0
    return manifest


def _print_board(verdicts: list[dict], metrics: dict, warnings: list[str]) -> None:
    names = ["R6b_ref", "R6a_ref", "5751_ref"] + [v["candidate"] for v in verdicts]
    header = f"{'variant':<36} {'split':<7} {'net':>9} {'pf':>6} {'+wks%':>6} {'0wks%':>6} {'mdd%':>6} {'dry':>4} {'worst':>8}"
    print(header)
    for name in names:
        for split in ("holdout", "is", "oos"):
            m = metrics.get((name, split, BASE.name))
            if m is None:
                continue
            pf = "-" if m.profit_factor is None else f"{m.profit_factor:.3f}"
            print(
                f"{name:<36} {split:<7} {m.net_usd:>9.2f} {pf:>6} {m.pos_weeks_pct:>6.1f} "
                f"{m.zero_weeks_pct:>6.1f} {m.max_dd_pct:>6.1f} {m.max_non_pos_streak:>4} {m.worst_week:>8.2f}"
            )
    for v in verdicts:
        causes = ",".join(v["root_causes"]) or "-"
        print(f"VERDICT {v['candidate']}: {v['verdict']} root_causes={causes}")
    for w in warnings:
        print(f"WARNING {w}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--data-dir", type=Path, help="directory searched recursively for <SYMBOL> M1 files"
    )
    parser.add_argument(
        "--xau-m1", type=Path, help="XAUUSD M1 file or directory (overrides discovery)"
    )
    parser.add_argument(
        "--xau-5751-trades", help="live 5751 trade list CSV used as the XAUUSD sleeve"
    )
    parser.add_argument("--xau-5751-scale", type=float, default=1.0)
    parser.add_argument("--symbol-file", action="append", default=[], help="SYMBOL=PATH override")
    parser.add_argument("--costs", type=Path, help="JSON cost overrides {SYMBOL: {field: value}}")
    parser.add_argument("--price-basis", choices=("mid", "bid"), default="mid")
    parser.add_argument("--tz", default="UTC", help="timezone for naive timestamps")
    parser.add_argument("--risk-pct", type=float, default=0.02)
    parser.add_argument("--oos-end", help="exclusive OOS end date, default 2026-11-14")
    parser.add_argument("--split", action="append", default=[], help="holdout|is|oos=START:END")
    parser.add_argument("--only", nargs="*", help="variant names (R6b_ref and neighbors are kept)")
    parser.add_argument("--round-id", default="R8_weekly_challengers")
    parser.add_argument("--root-cause-log", help="append-only ROOT_CAUSE_LOG.md path")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--list-data", action="store_true", help="print discovered files and exit")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = execute(args)
    except (FileExistsError, ValueError, FileNotFoundError) as exc:
        print(json.dumps({"status": "INPUT_ERROR", "error": str(exc), "exit_code": 3}))
        return 3
    print(json.dumps({"status": result["status"], "exit_code": result["exit_code"]}))
    return int(result["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
