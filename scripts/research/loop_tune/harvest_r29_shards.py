"""Crash-safe local R29 IS shards. Only the coordinator publishes files."""

from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
from shutil import disk_usage
from tempfile import NamedTemporaryFile, mkdtemp

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from . import harvest_r29_grid as grid


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _sync(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path, data):
    with path.open("xb") as stream:
        stream.write(_json(data))
        stream.flush()
        os.fsync(stream.fileno())


def _bind(path, data):
    """Freeze machine inputs and the first published numeric schema across restarts."""
    if path.is_symlink():
        raise ValueError("aliased R29 protocol")
    if path.exists():
        if path.read_bytes() != _json(data):
            raise ValueError(f"incompatible {path.name}")
        return
    # A process exit must never leave a partial protocol at the canonical path.
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(_json(data))
        stream.flush()
        os.fsync(stream.fileno())
    Path(stream.name).rename(path)
    _sync(path.parent)


def _identity(fingerprint, fx_only):
    if type(fx_only) is not bool or not isinstance(fingerprint, str) or not fingerprint.strip():
        raise ValueError("missing R29 protocol fingerprint or mode")
    return dict(
        fingerprint=fingerprint,
        fx_only=fx_only,
        window="is",
        rows=grid.FX_ROWS if fx_only else grid.FULL_ROWS,
    )


def _open_is(root):
    if any(os.path.lexists(root / k) for k in ("lock.json", "audit_started.json")):
        raise ValueError("IS shards are sealed")


@contextmanager
def _coordinator(root, protocol):
    if root.is_symlink() or any(
        (root / name).is_symlink()
        for name in (".shards.lock", "progress.json", "shard_schema.json")
    ):
        raise ValueError("aliased R29 directory")
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".shards.lock").open("ab") as lock:
        # OS releases flock on process exit, so a stale file does not behave like a live lock.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _open_is(root)
        for name in ("shards", "staging", "quarantine"):
            path = root / name
            if path.is_symlink():
                raise ValueError("aliased R29 shard root")
            path.mkdir(exist_ok=True)
        if any(root.joinpath("shards").iterdir()) and not all(
            (root / name).is_file() for name in ("shard_protocol.json", "shard_schema.json")
        ):
            raise ValueError("missing prior R29 protocol")
        _bind(root / "shard_protocol.json", protocol)
        # A broken global schema is not evidence that all individual shards are damaged.
        schema = root / "shard_schema.json"
        if schema.exists():
            saved = json.loads(schema.read_bytes())
            if (
                not isinstance(saved, dict)
                or saved.get("columns") is None
                or (_schema_pin(saved["columns"]) != saved)
            ):
                raise ValueError("damaged R29 schema registration")
        yield


def _arrays(columns, setting_id, n, *, reading=False):
    """Validate the exact local key sequence. A count alone cannot prove coverage."""
    expected = {
        "setting_id": np.full(n, setting_id, np.uint16),
        "cell_id": np.arange(n, dtype=np.uint16),
    }
    if not isinstance(columns, dict) or not columns.keys() - expected.keys():
        raise ValueError("expected R29 summary metrics")
    result = {}
    for name, values in columns.items():
        if not isinstance(name, str) or not name:
            raise ValueError("invalid R29 column name")
        a = np.asarray(values)
        if a.shape != (n,) or a.dtype.kind not in "biuf" or not np.isfinite(a).all():
            raise ValueError(f"invalid R29 column {name}")
        if name in expected and (a.dtype.kind not in "iu" or not np.array_equal(a, expected[name])):
            raise ValueError(f"unregistered {name} sequence")
        result[name] = np.ascontiguousarray(a)
    if reading:
        if any(k not in result or result[k].dtype != val.dtype for k, val in expected.items()):
            raise ValueError("missing or invalid R29 shard key")
    else:
        result.update(expected)
    return dict(sorted(result.items()))


def _schema(arrays):
    return {k: v.dtype.str for k, v in arrays.items()}


def _schema_pin(columns):
    return dict(columns=columns, sha256=sha256(_json(columns)).hexdigest())


def _checks(arrays, identity):
    schema = _schema(arrays)
    digest = sha256(_json([identity, schema]))
    for a in arrays.values():
        digest.update(memoryview(a).cast("B"))
    return dict(schema=schema, digest=digest.hexdigest())


def _receipt(path, identity, checks):
    data = path / "metrics.parquet"
    return dict(
        **identity,
        digest=checks["digest"],
        bytes=data.stat().st_size,
        parquet_sha256=sha256(data.read_bytes()).hexdigest(),
        checks_sha256=sha256(_json(checks)).hexdigest(),
    )


def _validate(root, path, identity):
    names = {"metrics.parquet", "checks.json", "complete.json"}
    if (
        path.is_symlink()
        or {x.name for x in path.iterdir()} != names
        or any((path / k).is_symlink() or not (path / k).is_file() for k in names)
    ):
        raise ValueError("incomplete or aliased R29 shard")
    rec = json.loads((path / "complete.json").read_bytes())
    checks = json.loads((path / "checks.json").read_bytes())
    if _json(rec) != _json(_receipt(path, identity, checks)):
        raise ValueError("invalid R29 shard checksum or identity")
    table = pq.ParquetFile(path / "metrics.parquet").read(use_threads=False)
    table.validate(full=True)
    if len(set(table.column_names)) != len(table.column_names) or any(c.null_count for c in table):
        raise ValueError("duplicate columns or null R29 measures")
    columns = {name: col.to_numpy() for name, col in zip(table.column_names, table.columns)}
    arrays = _arrays(columns, identity["setting_id"], identity["rows"], reading=True)
    schema = root / "shard_schema.json"
    if schema.is_symlink() or schema.read_bytes() != _json(_schema_pin(_schema(arrays))):
        raise ValueError("inconsistent R29 column schema")
    if (path / "checks.json").read_bytes() != _json(_checks(arrays, identity)):
        raise ValueError("changed R29 metrics")
    return rec, arrays


def _read(root, setting_id, protocol):
    grid.active(setting_id)
    pin = root / "shard_protocol.json"
    if (
        root.is_symlink()
        or (root / "shards").is_symlink()
        or pin.is_symlink()
        or (pin.read_bytes() != _json(protocol))
    ):
        raise ValueError("incompatible R29 protocol")
    return _validate(
        root, root / "shards" / f"{setting_id:04}", dict(protocol, setting_id=setting_id)
    )


def verify_shard(run_dir, setting_id, fingerprint, fx_only=False):
    return _read(Path(run_dir), setting_id, _identity(fingerprint, fx_only))[0]


def read_shard(run_dir, setting_id, fingerprint, fx_only=False):
    return _read(Path(run_dir), setting_id, _identity(fingerprint, fx_only))[1]


def _commit(staging, final):
    if os.path.lexists(final):
        raise FileExistsError(final)
    staging.rename(final)
    _sync(final.parent)
    _sync(staging.parent)


def _publish(root, setting_id, protocol, columns):
    grid.active(setting_id)
    _open_is(root)
    final = root / "shards" / f"{setting_id:04}"
    if os.path.lexists(final):
        raise FileExistsError(final)
    arrays = _arrays(columns, setting_id, protocol["rows"])
    _bind(root / "shard_schema.json", _schema_pin(_schema(arrays)))
    if disk_usage(root).free < (64 << 20) + 2 * sum(a.nbytes for a in arrays.values()):
        raise OSError("insufficient space for next R29 shard")
    stage = Path(mkdtemp(prefix=f"{setting_id:04}-", dir=root / "staging"))
    identity = dict(protocol, setting_id=setting_id)
    checks = _checks(arrays, identity)
    with (stage / "metrics.parquet").open("xb") as file:
        pq.write_table(pa.table(arrays), file, compression="zstd")
        file.flush()
        os.fsync(file.fileno())
    _write(stage / "checks.json", checks)
    _write(stage / "complete.json", _receipt(stage, identity, checks))
    _sync(stage)
    receipt, _ = _validate(root, stage, identity)
    _open_is(root)
    _commit(stage, final)
    return receipt


def run_shard(run_dir, setting_id, fingerprint, columns, fx_only=False):
    """Publish a precomputed setting, with one row per grid.cells key in order."""
    root = Path(run_dir)
    protocol = _identity(fingerprint, fx_only)
    with _coordinator(root, protocol):
        return _publish(root, setting_id, protocol, columns)


def _scan(root, protocol, ids):
    valid = {}
    allowed = {f"{i:04}" for i in range(len(grid.GRID))}
    for path in (root / "shards").iterdir():
        if path.name not in allowed or path.is_symlink() or not path.is_dir():
            raise ValueError(f"unexpected R29 shard {path.name}")
    for i in ids:
        path = root / "shards" / f"{i:04}"
        if path.exists():
            try:
                valid[i] = _read(root, i, protocol)[0]
            except (ValueError, KeyError, TypeError, FileNotFoundError, pa.ArrowInvalid):
                # Corruption cannot be counted. Retain the entire rejected attempt separately.
                rejected = Path(mkdtemp(prefix=f"{i:04}-", dir=root / "quarantine"))
                path.rename(rejected)
                _sync(rejected.parent)
                _sync(path.parent)
    return valid


def resume(run_dir, fingerprint, fx_only=False):
    root = Path(run_dir)
    protocol = _identity(fingerprint, fx_only)
    ids = range(len(grid.GRID))
    with _coordinator(root, protocol):
        valid = _scan(root, protocol, ids)
        return [i for i in ids if i not in valid]


def _progress(root, count, requested):
    # Informational only. Never use progress to decide what to skip.
    with NamedTemporaryFile(dir=root / "staging", delete=False) as stream:
        stream.write(_json(dict(complete=count, requested=requested)))
    Path(stream.name).replace(root / "progress.json")


def _results(worker, ids, workers, initializer, initargs):
    if not ids:
        return
    if workers == 1:
        if initializer is not None:
            initializer(*initargs)
        for i in ids:
            yield i, worker(i)
        return
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=initializer,
        initargs=initargs,
    ) as pool:
        pending = {}
        rest = iter(ids)
        while True:
            while len(pending) < 2 * workers and (i := next(rest, None)) is not None:
                pending[pool.submit(worker, i)] = i
            if not pending:
                return
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                yield pending.pop(future), future.result()


def sweep(
    run_dir, fingerprint, worker, ids, workers=1, fx_only=False, initializer=None, initargs=()
):
    """Dispatch only unpublished IS settings. The parent owns publication and recovery."""
    ids = tuple(ids)
    for i in ids:
        grid.active(i)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("expected a nonempty unique set of R29 setting IDs")
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("expected one to four R29 workers")
    root = Path(run_dir)
    protocol = _identity(fingerprint, fx_only)
    with _coordinator(root, protocol):
        valid = _scan(root, protocol, ids)
        missing = [i for i in ids if i not in valid]
        for i, columns in _results(worker, missing, workers, initializer, initargs):
            valid[i] = _publish(root, i, protocol, columns)
            _progress(root, len(valid), len(ids))
        return [valid[i] for i in sorted(ids)]
