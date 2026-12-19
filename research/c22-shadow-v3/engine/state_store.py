"""Crash-safe atomic JSON snapshot (tmp + fsync + os.replace) + SQLite WAL trade/event/partial-close ledger (v2)."""

import json
import os
import sqlite3
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class OpenPosition:
    pos_id: str
    sleeve: str
    symbol: str
    direction: int
    entry_ms: int
    exit_ms: int
    units: float
    r_usd_001: float
    raw_r: float
    weighted_r: float
    reason: str
    entry_px: float
    sl_dist: float
    required_margin_usd: float
    risk_pct: float
    settled_eq_at_entry: float
    runner_r: float = 0.0
    highwr_r: float = 0.0
    partial_closes: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class EngineState:
    schema_version: str = "3.0.0"
    profile_id: str = "L78_Runner_Hygiene_S4_House225"
    broker_id: str = "FROZEN_PARITY"
    swap_mode: str = "FROZEN_L6"
    start_ms: int = 0
    initial_equity: float = 5000.0
    settled_equity: float = 5000.0
    hwm_equity: float = 5000.0
    max_dd_pct: float = 0.0
    max_realized_risk_pct: float = 0.0
    r2_throttled: bool = False
    rr1_throttled: bool = False
    rr1_window: List[List[float]] = field(default_factory=list)
    mtd_ym: int = 0
    mtd_start_eq: float = 5000.0
    min_lot_hits: int = 0
    total_accepted_trades: int = 0
    total_settled_trades: int = 0
    last_processed_ms: int = 0
    processed_signal_keys: List[str] = field(default_factory=list)
    eq_history: List[List[float]] = field(default_factory=list)
    daily_r: Dict[str, float] = field(default_factory=dict)
    weekly_r: Dict[str, float] = field(default_factory=dict)
    open_positions: List[Dict[str, Any]] = field(default_factory=list)
    partial_close_ledger: List[Dict[str, Any]] = field(default_factory=list)
    sleeve_busy_ms: Dict[str, int] = field(default_factory=lambda: {"XAU": -1, "EU": -1, "UJ": -1})
    sleeve_cool_ms: Dict[str, int] = field(default_factory=lambda: {"XAU": -1, "EU": -1, "UJ": -1})
    last_symbol_tick_ms: Dict[str, int] = field(default_factory=dict)
    telemetry: Dict[str, int] = field(
        default_factory=lambda: {
            "rollover_blocks": 0,
            "daily_halt_blocks": 0,
            "weekly_halt_blocks": 0,
            "spread_guard_blocks": 0,
            "margin_guard_blocks": 0,
            "staleness_blocks": 0,
            "order_retries": 0,
            "order_retry_recoveries": 0,
            "order_retry_failures": 0,
            "catchup_fills": 0,
            "catchup_skips": 0,
            "crash_recoveries": 0,
            "checkpoints_saved": 0,
            # v2 guardrail plugin telemetry
            "r2_throttle_entries": 0,
            "r2_throttle_recoveries": 0,
            "r2_throttled_trades": 0,
            "n4c_macro_blocks": 0,
            "n4c_spike_blocks": 0,
            "n4c_spread_blocks": 0,
            "n4c_trim_trades": 0,
            "g3_partial_closes": 0,
            "g3_holiday_precloses": 0,
            # v3 champion-control telemetry
            "xau_filter_blocks": 0,
            "rr1_throttle_entries": 0,
            "rr1_throttle_recoveries": 0,
            "rr1_throttled_trades": 0,
            "mtd_soft_trim_trades": 0,
        }
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EngineState":
        known = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in d.items() if k in known}
        state = cls(**filtered)
        # Preserve default telemetry keys when loading older snapshots.
        defaults = cls().telemetry
        merged = dict(defaults)
        merged.update(state.telemetry or {})
        state.telemetry = merged
        return state


class AtomicStateStore:
    """Persists engine state via atomic JSON snapshot (temp + fsync + replace) and SQLite WAL ledger."""

    def __init__(
        self,
        state_dir: Path,
        state_filename: str = "engine_state.json",
        db_filename: str = "ledger.db",
    ):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / state_filename
        self.db_path = self.state_dir / db_filename
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trades (
                    pos_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    sleeve TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    direction INTEGER NOT NULL,
                    entry_ms INTEGER NOT NULL,
                    exit_ms INTEGER NOT NULL,
                    units REAL NOT NULL,
                    r_usd_001 REAL NOT NULL,
                    raw_r REAL NOT NULL,
                    weighted_r REAL NOT NULL,
                    pnl_usd REAL NOT NULL,
                    risk_pct REAL NOT NULL,
                    settled_eq_after REAL NOT NULL,
                    hwm_eq_after REAL NOT NULL,
                    reason TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partial_closes (
                    pc_id TEXT PRIMARY KEY,
                    pos_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    sleeve TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    ts_ms INTEGER NOT NULL,
                    frac REAL NOT NULL,
                    exit_r REAL NOT NULL,
                    units_closed REAL NOT NULL,
                    pnl_usd_est REAL NOT NULL,
                    reason TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    holiday_name TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_ms INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    symbol TEXT,
                    detail_json TEXT NOT NULL
                )
                """
            )

    def save_atomic(self, state: EngineState) -> None:
        """Write state to temp file, fsync file, atomic os.replace, and fsync directory."""
        state.telemetry["checkpoints_saved"] = state.telemetry.get("checkpoints_saved", 0) + 1
        payload = json.dumps(state.to_dict(), separators=(",", ":"), sort_keys=True).encode("utf-8")
        tmp_name = f".{self.state_path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex}"
        tmp_path = self.state_dir / tmp_name

        fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)

        os.replace(str(tmp_path), str(self.state_path))

        dir_fd = os.open(str(self.state_dir), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    def load(self) -> Optional[EngineState]:
        if not self.state_path.exists():
            return None
        raw = self.state_path.read_text(encoding="utf-8")
        return EngineState.from_dict(json.loads(raw))

    def record_settled_trade(
        self,
        pos: Dict[str, Any],
        profile_id: str,
        pnl_usd: float,
        settled_eq_after: float,
        hwm_eq_after: float,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO trades (
                    pos_id, profile_id, sleeve, symbol, direction, entry_ms, exit_ms,
                    units, r_usd_001, raw_r, weighted_r, pnl_usd, risk_pct,
                    settled_eq_after, hwm_eq_after, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pos["pos_id"],
                    profile_id,
                    pos["sleeve"],
                    pos["symbol"],
                    int(pos["direction"]),
                    int(pos["entry_ms"]),
                    int(pos["exit_ms"]),
                    float(pos["units"]),
                    float(pos["r_usd_001"]),
                    float(pos["raw_r"]),
                    float(pos["weighted_r"]),
                    float(pnl_usd),
                    float(pos["risk_pct"]),
                    float(settled_eq_after),
                    float(hwm_eq_after),
                    str(pos["reason"]),
                ),
            )

    def record_partial_close(self, entry: Dict[str, Any], profile_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO partial_closes (
                    pc_id, pos_id, profile_id, sleeve, symbol, ts_ms,
                    frac, exit_r, units_closed, pnl_usd_est, reason, event_type, holiday_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["pc_id"],
                    entry["pos_id"],
                    profile_id,
                    entry["sleeve"],
                    entry["symbol"],
                    int(entry["ts_ms"]),
                    float(entry["frac"]),
                    float(entry["exit_r"]),
                    float(entry["units_closed"]),
                    float(entry["pnl_usd_est"]),
                    str(entry["reason"]),
                    str(entry["event_type"]),
                    str(entry["holiday_name"]),
                ),
            )

    def record_event(
        self, ts_ms: int, category: str, symbol: Optional[str], detail: Dict[str, Any]
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (ts_ms, category, symbol, detail_json) VALUES (?, ?, ?, ?)",
                (int(ts_ms), str(category), symbol, json.dumps(detail, sort_keys=True)),
            )

    def count_trades(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM trades").fetchone()
            return int(row[0]) if row else 0

    def count_partial_closes(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM partial_closes").fetchone()
            return int(row[0]) if row else 0
