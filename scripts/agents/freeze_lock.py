"""Make a lock's evidence read-only after verifying it, and register it (invariant 3).

Usage: freeze_lock.py runs/<study>/lock.json [--receipts] [--root REPO]

Every path in the lock's ``sources`` must match its recorded SHA-256 before
anything happens; a single mismatch freezes nothing and exits 1. Then the
sources are copied into the shared registry ``<git-common-dir>/agent-locks/<study>.json``
so the commit guard in every worktree sees the lock, wherever lock.json lives.
With ``--receipts`` the lock file and every file under its folder are frozen too.
There is no thaw command on purpose: unfreezing evidence is an owner decision.
"""

import argparse
import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path

WRITE = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(lock: Path, root: Path, receipts: bool):
    sources = json.loads(lock.read_bytes()).get("sources")
    if not isinstance(sources, dict) or not sources:
        raise ValueError(f"{lock}: no 'sources' dict")
    bad, files = [], []
    for rel, sha in sorted(sources.items()):
        p = root / rel
        if not p.is_file():
            bad.append(f"missing {rel}")
        elif digest(p) != sha:
            bad.append(f"hash drift {rel}")
        else:
            files.append(p)
    if receipts:
        files += sorted(q for q in lock.parent.rglob("*") if q.is_file() and not q.is_symlink())
    return sources, files, bad


def register(lock: Path, sources: dict, root: Path) -> Path | None:
    r = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode:
        return None
    reg = Path(r.stdout.strip()) / "agent-locks"
    reg.mkdir(exist_ok=True)
    out = reg / f"{lock.parent.name}.json"
    payload = {"lock": str(lock), "lock_sha256": digest(lock), "sources": sources}
    if out.exists() and json.loads(out.read_text()).get("lock_sha256") != payload["lock_sha256"]:
        raise FileExistsError(f"{out} already registers a different lock for {lock.parent.name}")
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return out


def freeze(files):
    for p in files:
        p.chmod(p.stat().st_mode & ~WRITE)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("lock", type=Path)
    ap.add_argument("--receipts", action="store_true")
    ap.add_argument(
        "--root", type=Path, default=Path.cwd(), help="repo root the source paths are relative to"
    )
    a = ap.parse_args(argv)
    lock, root = a.lock.resolve(), a.root.resolve()
    sources, files, bad = plan(lock, root, a.receipts)
    if bad:
        print("refusing to freeze:", *bad, sep="\n  ", file=sys.stderr)
        return 1
    reg = register(lock, sources, root)
    freeze(files)
    print(
        f"froze {len(files)} files read-only"
        + (f"; registered {reg}" if reg else "; not a git repo, unregistered")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
