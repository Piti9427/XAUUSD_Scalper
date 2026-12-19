#!/usr/bin/env python3
"""Live-Shadow Dry-Run CLI for Shadow Parity Engine v3 (Loop 15-17 controls).

READ-ONLY OFFLINE REPLAY MODE ONLY — NEVER connects to Oracle Cloud VM or any live broker.
Outputs structured JSON heartbeat + telemetry ready for future Exness demo shadow burn-in.

Examples:
  python3 cli_shadow_runner.py --champion runner --broker FROZEN_PARITY --state-dir /tmp/shadow_run
  python3 cli_shadow_runner.py --champion tier1 --synthetic --state-dir /tmp/shadow_t1 --fresh
  python3 cli_shadow_runner.py --champion runner --broker EXNESS_PRO --swap-mode SWAP_FREE --guards r2,g3 --state-dir /tmp/shadow_pro
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import (  # noqa: E402
    AtomicStateStore,
    G3WeekendDeriskPlugin,
    GuardrailPluginConfig,
    ShadowParityEngine,
    SleeveTradeSignal,
    VALID_BROKERS,
    VALID_SWAP_MODES,
    build_champion_profile,
    generate_all_sleeve_signals,
    merge_plugin_overrides,
)

TAPE_ROOT = Path("/workspace/c22-daytrade-research")
CHAMPION_CHOICES = ["runner", "blend50", "tier1", "tier2", "tier3", "tier4"]


def parse_guards(guards_str: str):
    raw = [
        g.strip().lower()
        for g in (guards_str or "").split(",")
        if g.strip() and g.strip().lower() != "none"
    ]
    if not raw:
        return None
    valid = {
        "r2",
        "r2_dd6_rec3",
        "n4c",
        "g3",
        "g3_derisk_50",
        "rr1",
        "rr1_win365",
        "mtd",
        "mtd_soft20",
    }
    unknown = [g for g in raw if g not in valid]
    if unknown:
        raise ValueError(f"Unknown guard(s): {unknown}. Supported: none, r2, n4c, g3, rr1, mtd")
    return GuardrailPluginConfig(
        enable_r2_dd_throttle=("r2" in raw or "r2_dd6_rec3" in raw),
        enable_n4c_news_spike_guard=("n4c" in raw),
        enable_g3_weekend_derisk=("g3" in raw or "g3_derisk_50" in raw),
        enable_rr1_win365=("rr1" in raw or "rr1_win365" in raw),
        enable_mtd_soft_trim=("mtd" in raw or "mtd_soft20" in raw),
    )


def date_to_ms(date_str: str) -> int:
    return int(pd.Timestamp(date_str, tz="UTC").value // 1_000_000)


def tape_available() -> bool:
    return TAPE_ROOT.exists() and (TAPE_ROOT / "engine.py").exists()


def build_synthetic_signals(start_ms: int) -> list:
    """Tiny deterministic 3-sleeve tape for CLI heartbeat when full research tape is absent."""
    hour = 3_600_000
    day = 86_400_000
    specs = {
        "XAU": ("XAUUSD", 2000.0, 10.0, 10.0, 0.24),
        "EU": ("EURUSD", 1.10, 0.0020, 2.0, 0.00006),
        "UJ": ("USDJPY", 150.0, 0.20, 1.333333, 0.01),
    }
    out = []
    # Monday 2020-01-06 10:00 UTC — avoids rollover / W1 / FRI15 windows
    base = start_ms + 5 * day + 10 * hour
    seq = [
        ("XAU", 0, 1, 0.40),
        ("EU", 1, 1, -0.20),
        ("UJ", 2, -1, 0.30),
        ("XAU", 3, -1, 0.10),
        ("EU", 4, -1, 0.25),
        ("UJ", 5, 1, -0.15),
    ]
    for slv, day_off, direction, net_r in seq:
        sym, px, sl, r_usd, spread = specs[slv]
        entry = base + day_off * day
        out.append(
            SleeveTradeSignal(
                sleeve=slv,
                symbol=sym,
                entry_ms=int(entry),
                exit_ms=int(entry + 6 * hour),
                direction=int(direction),
                entry_px=float(px),
                sl_dist=float(sl),
                r_usd_001=float(r_usd),
                live_spread=float(spread),
                net_r=float(net_r),
                reason="synthetic",
                runner_r=float(net_r),
                highwr_r=float(net_r),
                runner_exit_ms=int(entry + 6 * hour),
                highwr_exit_ms=int(entry + 6 * hour),
                spec_spread=float(spread),
                spec_slip=0.0,
            )
        )
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Shadow Parity Engine v3 — Offline Replay Dry-Run CLI (never connects to live VM or broker)"
    )
    parser.add_argument(
        "--champion", default="runner", choices=CHAMPION_CHOICES, help="Champion profile"
    )
    parser.add_argument(
        "--broker",
        default="FROZEN_PARITY",
        choices=list(VALID_BROKERS),
        help="Broker account profile",
    )
    parser.add_argument(
        "--swap-mode",
        default="NORMAL_SWAP",
        choices=list(VALID_SWAP_MODES),
        help="Swap mode (ignored for FROZEN_PARITY)",
    )
    parser.add_argument(
        "--guards",
        default="none",
        help="Comma-separated optional plugins: none | r2 | n4c | g3 | rr1 | mtd",
    )
    parser.add_argument(
        "--state-dir", required=True, help="Directory for atomic JSON snapshot + SQLite WAL ledger"
    )
    parser.add_argument(
        "--initial-equity",
        type=float,
        default=5000.0,
        help="Starting account equity in USD (default: 5000)",
    )
    parser.add_argument(
        "--start-date", default="2020-01-01", help="Replay start UTC date (default: 2020-01-01)"
    )
    parser.add_argument(
        "--end-date", default="2026-11-14", help="Replay end UTC date (default: 2026-11-14)"
    )
    parser.add_argument(
        "--fresh", action="store_true", help="Ignore existing state snapshot in --state-dir"
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Use a tiny in-memory tape (no research parquet required)",
    )
    args = parser.parse_args(argv)

    extra_plugins = parse_guards(args.guards)
    profile = build_champion_profile(
        args.champion,
        broker_id=args.broker,
        swap_mode=args.swap_mode,
        plugins=None,
    )
    merged = merge_plugin_overrides(profile.plugins, extra_plugins)
    if merged != profile.plugins:
        profile = build_champion_profile(
            args.champion,
            broker_id=args.broker,
            swap_mode=args.swap_mode,
            plugins=merged,
        )

    start_ms = date_to_ms(args.start_date)
    end_ms = date_to_ms(args.end_date)

    if args.synthetic:
        signals = build_synthetic_signals(start_ms)
        replay_mode = "SYNTHETIC_DRY_RUN"
    elif not tape_available():
        payload = {
            "schema_version": "3.0.0",
            "mode": "OFFLINE_REPLAY_DRY_RUN",
            "status": "BLOCKED_MISSING_TAPE",
            "profile_id": profile.profile_id,
            "reason": "Full OOS tape requires /workspace/c22-daytrade-research; pass --synthetic for heartbeat-only dry-run",
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 2
    else:
        g3_plugin = (
            G3WeekendDeriskPlugin(profile.plugins)
            if profile.plugins.enable_g3_weekend_derisk
            else None
        )
        signals = generate_all_sleeve_signals(
            start_ms=start_ms,
            end_ms=end_ms,
            w_runner=profile.w_runner,
            w_highwr=profile.w_highwr,
            runner_exits=profile.runner_exits,
            highwr_exits=profile.highwr_exits,
            broker=profile.broker,
            g3_plugin=g3_plugin,
            xau_filter=profile.xau_filter,
        )
        replay_mode = "OFFLINE_REPLAY_DRY_RUN"

    state_dir = Path(args.state_dir)
    if args.fresh and state_dir.exists():
        for fname in ("engine_state.json", "ledger.db", "ledger.db-wal", "ledger.db-shm"):
            p = state_dir / fname
            if p.exists():
                p.unlink()

    store = AtomicStateStore(state_dir)
    eng = ShadowParityEngine(
        profile=profile,
        store=store,
        initial_equity=args.initial_equity,
        start_ms=start_ms,
        resume=not args.fresh,
    )
    eng.run_replay(signals, end_ms=end_ms, checkpoint_every=10)
    heartbeat = eng.build_heartbeat(end_ms=end_ms)
    heartbeat["mode"] = replay_mode
    print(json.dumps(heartbeat, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
