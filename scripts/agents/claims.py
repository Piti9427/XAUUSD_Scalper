"""Claude x Codex collaboration guard: shared claims, task state and the git hooks.

Shared state lives in the git common dir so every worktree sees it at once and
nothing about it is committed:
  .git/agent-claims/<task>.md   who owns which paths (last matching rule wins)
  .git/agent-tasks/<task>.md    live task state, including the owner's data-exposure GO
  .git/agent-locks/<study>.json lock sources registered by freeze_lock.py
  .git/agent-guard/claims.py    pinned copy the hooks run (install_hooks.sh)

Stdlib only; the hooks run it with ``python3 -I``.

Usage:
  claims.py init <task> [--claude GLOB ...] [--codex GLOB ...] [--shared GLOB ...]
  claims.py set <task> <glob> <owner>      # role swap / hand-over, logged
  claims.py show [<task>]
  claims.py owner <path>
  claims.py check <agent> <path> ...       # exit 1 if a path is not the agent's
  claims.py whereami                       # start-of-turn check: identity, worktree, branch
  claims.py task <task>                    # print the shared task-state path
  claims.py go <task> "<owner's words>"    # record a data-exposure GO with ICT time
  claims.py audit <branch> [--base REF]    # integrator: check every commit before merging
  claims.py hook | merge-hook | push-hook  # git hook entry points
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

AGENTS = ("claude", "codex")
OWNERS = AGENTS + ("integrator", "shared")
TASK_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
RULE_RE = re.compile(r"^- `([^`]+)`\s*(?:->|→|:)\s*([a-z]+)\s*$")
FOLDER_RE = re.compile(r"-(claude|codex)-")
ICT = timezone(timedelta(hours=7))
MAX_SCAN = 2_000_000  # bytes; larger blobs are not secret-scanned

# Repo-wide owners that hold whatever a task claims.
GLOBAL_RULES = (
    ("docs/C22-OPERATIONS-PROCESS.md", "integrator"),
    ("AGENTS.md", "integrator"),
    ("CLAUDE.md", "integrator"),
    ("docs/AGENT-PLAYBOOK.md", "integrator"),
    ("scripts/agents/**", "integrator"),
    ("tests/test_agent_claims.py", "integrator"),
)
# Never committed by anyone.
EXCLUDED = (
    "docs/handoff/C22-*",
    "**/credentials.local.env",
    "CLAUDE.local.md",
    "**/*.env",
    "**/.env",
)
EXCLUDED_OK = ("**/*.example.env", "**/.env.example")
# Agents additionally never commit inputs/outputs or the worktree's links to them.
AGENT_EXCLUDED = ("runs/**", "data/**", "logs/**")
_VALUE = (
    rb"[ \t]*[:=][ \t]*"
    rb"(?:\"[^\"\n<$]{4,}\"|'[^'\n<$]{4,}'|(?![\"'<$]|os\.|getenv|environ)[^\s,;#\"'<$(){}\[\]]{4,})"
)
SECRET_RES = (
    re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(rb"(?i)[\"']?\b(?:XAUUSD_MT5_PASSWORD|WEBHOOK_URL|WEBHOOK_AUTH)\b[\"']?" + _VALUE),
    re.compile(rb"https://(?:discord(?:app)?\.com/api/webhooks|hooks\.slack\.com|ntfy\.sh)/[A-Za-z0-9_/-]{8,}"),
    re.compile(rb"\b(?:ghp_|github_pat_|sk-ant-|sk-)[A-Za-z0-9_-]{30,}"),
)


# ---------------------------------------------------------------- paths


def git(*args, cwd=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode().strip()}")
    return r.stdout


def common_dir(cwd=None) -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd).decode().strip())


def toplevel(cwd=None) -> Path:
    return Path(git("rev-parse", "--show-toplevel", cwd=cwd).decode().strip())


def main_checkout(cwd=None) -> Path:
    return common_dir(cwd).parent


def state_dir(kind, cwd=None) -> Path:
    return common_dir(cwd) / f"agent-{kind}"


def claims_dir(cwd=None) -> Path:
    return state_dir("claims", cwd)


def worktrees(cwd=None):
    out = git("worktree", "list", "--porcelain", cwd=cwd, check=False).decode()
    return [Path(line[9:]) for line in out.splitlines() if line.startswith("worktree ")]


# ---------------------------------------------------------------- globs


@lru_cache(maxsize=None)
def glob_re(pattern: str) -> re.Pattern:
    """``**`` spans directories, ``*`` and ``?`` stay inside one segment."""
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def matches(pattern: str, path: str) -> bool:
    return bool(glob_re(pattern).match(path))


def excluded(path: str) -> bool:
    return any(matches(g, path) for g in EXCLUDED) and not any(matches(g, path) for g in EXCLUDED_OK)


# ---------------------------------------------------------------- claims


def parse(text: str):
    """Rules in file order; a later rule for the same glob overrides an earlier one."""
    rules = {}
    for line in text.splitlines():
        m = RULE_RE.match(line.strip())
        if m:
            glob, owner = m.groups()
            if owner not in OWNERS:
                raise ValueError(f"unknown owner {owner!r} for {glob}")
            rules.pop(glob, None)
            rules[glob] = owner
    return list(rules.items())


def load(cwd=None):
    d = claims_dir(cwd)
    return {p.stem: parse(p.read_text()) for p in sorted(d.glob("*.md"))} if d.is_dir() else {}


def resolve(path: str, claims) -> tuple[str | None, list[str]]:
    """Return (owner, sources). Global rules win; then the last matching rule per task.

    Two tasks that claim one path for different owners is a conflict (owner ``None``)."""
    for glob, owner in GLOBAL_RULES:
        if matches(glob, path):
            return owner, ["global"]
    found = {}
    for task, rules in claims.items():
        hit = [o for g, o in rules if matches(g, path)]
        if hit:
            found[task] = hit[-1]
    owners = {o for o in found.values() if o != "shared"}
    if len(owners) > 1:
        return None, sorted(f"{t}:{o}" for t, o in found.items())
    if owners:
        return owners.pop(), sorted(found)
    if found:
        return "shared", sorted(found)
    return "unclaimed", []


def allowed(agent: str, owner: str | None) -> bool:
    if owner is None:
        return False
    if agent == "integrator":
        return True
    return owner in (agent, "shared", "unclaimed")


def stamp():
    return datetime.now(ICT).strftime("%Y-%m-%d %H:%M ICT")


def write_claims(task, rules, note, cwd=None):
    if not TASK_RE.match(task):
        raise ValueError(f"bad task id {task!r}")
    d = claims_dir(cwd)
    d.mkdir(exist_ok=True)
    p = d / f"{task}.md"
    lines = [f"# Claims · {task}", "", f"Created {stamp()} — {note}", "", "## Rules (last match wins)", ""]
    lines += [f"- `{g}` → {o}" for g, o in rules]
    with open(p, "x") as fh:  # atomic: two agents cannot both create it
        fh.write("\n".join(lines) + "\n")
    return p


def set_rule(task, glob, owner, cwd=None, who=None):
    if owner not in OWNERS:
        raise ValueError(f"owner must be one of {OWNERS}")
    p = claims_dir(cwd) / f"{task}.md"
    if not p.exists():
        raise FileNotFoundError(f"no claims for {task}; run init first")
    with p.open("a") as fh:
        fh.write(f"- `{glob}` → {owner}\n  <!-- set {stamp()} by {who or safe_agent(cwd)} -->\n")
    return p


def task_path(task, cwd=None) -> Path:
    if not TASK_RE.match(task):
        raise ValueError(f"bad task id {task!r}")
    return state_dir("tasks", cwd) / f"{task}.md"


def record_go(task, words, cwd=None):
    p = task_path(task, cwd)
    if not p.exists():
        raise FileNotFoundError(f"no task state for {task}: {p}")
    with p.open("a") as fh:
        fh.write(f"\n- **GO** {stamp()} (recorded by {safe_agent(cwd)}): owner said: \"{words}\"\n")
    return p


# ---------------------------------------------------------------- agent identity


def _env_agent(env):
    if env.get("CLAUDECODE"):
        return "claude"
    if any(k.startswith("CODEX_") for k in env):
        return "codex"
    return None


def detect_agent(cwd=None, env=None) -> str | None:
    """Return claude/codex/integrator, or None for a human (the owner).

    Raises ValueError on contradictory or disallowed identity: an AGENT_ID that is
    not recognised, AGENT_ID other than the folder's agent inside an agent worktree,
    or a tool marker that disagrees with the worktree folder."""
    env = os.environ if env is None else env
    try:
        name = toplevel(cwd).name
    except RuntimeError:
        name = ""
    m = FOLDER_RE.search(name + "-")
    folder = m.group(1) if m else None
    explicit = env.get("AGENT_ID", "").strip().lower()
    marker = _env_agent(env)
    if explicit:
        if explicit not in AGENTS + ("integrator", "owner"):
            raise ValueError(f"AGENT_ID={explicit!r} is not one of claude/codex/integrator/owner")
        if folder and explicit != folder:
            raise ValueError(f"AGENT_ID={explicit} inside the {folder} worktree {name}")
        return None if explicit == "owner" else explicit
    if folder:
        if marker and marker != folder:
            raise ValueError(f"{marker} tool detected inside the {folder} worktree {name}")
        return folder
    return marker


def safe_agent(cwd=None):
    try:
        return detect_agent(cwd) or "owner"
    except ValueError:
        return "unknown"


# ---------------------------------------------------------------- locks


def _lock_file_sources(lock: Path):
    try:
        src = json.loads(lock.read_bytes()).get("sources")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(src, dict):
        return {}
    return {p: s for p, s in src.items() if isinstance(s, str) and len(s) == 64}


def lock_sources(cwd=None, roots=None):
    """{path: {sha256}} from the lock registry plus runs/*/lock.json in every worktree."""
    out = {}

    def add(src):
        for path, sha in src.items():
            out.setdefault(path, set()).add(sha)

    reg = state_dir("locks", cwd)
    if reg.is_dir():
        for f in reg.glob("*.json"):
            add(_lock_file_sources(f))
    for root in roots if roots is not None else [main_checkout(cwd), *worktrees(cwd)]:
        runs = Path(root) / "runs"
        if runs.is_dir():
            for lock in runs.glob("*/lock.json"):
                add(_lock_file_sources(lock))
    return out


# ---------------------------------------------------------------- staged changes


def parse_raw(raw: bytes):
    """Parse ``git diff --raw -z --no-renames`` into (status, new_mode, new_sha, path)."""
    parts = raw.split(b"\0")
    out, i = [], 0
    while i + 1 < len(parts) and parts[i]:
        meta = parts[i].decode().lstrip(":").split()
        out.append((meta[4][0], meta[1], meta[3], parts[i + 1].decode()))
        i += 2
    return out


def staged(cwd=None):
    return parse_raw(git("diff", "--cached", "--raw", "-z", "--no-renames", "--no-abbrev", cwd=cwd))


def blob(sha, cwd=None):
    if set(sha) == {"0"}:
        return None
    size = git("cat-file", "-s", sha, cwd=cwd, check=False).decode().strip()
    if not size or int(size) > MAX_SCAN:
        return None
    return git("cat-file", "blob", sha, cwd=cwd, check=False)


def other_branch_paths(agent, cwd=None):
    """{path: [refs]} changed on the other agent's branches since they forked from HEAD."""
    other = [a for a in AGENTS if a != agent]
    seen = {}
    refs = git("for-each-ref", "--format=%(refname:short)", *[f"refs/heads/{a}/" for a in other], cwd=cwd)
    for ref in refs.decode().split():
        base = git("merge-base", "HEAD", ref, cwd=cwd, check=False).decode().strip()
        if base:
            for p in git("diff", "--name-only", "--no-renames", base, ref, cwd=cwd, check=False).decode().split():
                seen.setdefault(p, []).append(ref)
    return seen


def check_entries(entries, agent, branch, cwd=None, in_main=False):
    """Shared by the commit hook and the integrator audit. Returns (errors, warnings, unclaimed)."""
    errors, warns, unclaimed = [], [], []
    locks = lock_sources(cwd)
    claims = load(cwd) if agent else {}
    overlap = other_branch_paths(agent, cwd) if agent in AGENTS else {}

    if agent in AGENTS:
        if not branch.startswith(f"{agent}/"):
            errors.append(f"{agent} may commit only on {agent}/* branches (current: {branch or 'detached'})")
        if in_main:
            errors.append(f"{agent} must work in its own worktree, not the owner's main checkout")
    if agent == "integrator" and branch.startswith(tuple(f"{a}/" for a in AGENTS)):
        errors.append("integrator commits go on the owner's branch, not an agent branch")

    for status, mode, sha, p in entries:
        data = blob(sha, cwd) if status != "D" else None
        if excluded(p):
            errors.append(f"{p}: excluded file (secrets/handoff never committed)")
        elif agent in AGENTS and any(matches(g, p) for g in AGENT_EXCLUDED):
            errors.append(f"{p}: agents never commit runs/, data/ or logs/ (outputs, inputs, worktree links)")
        if agent in AGENTS and mode == "120000":
            errors.append(f"{p}: agents never commit symlinks")
        if p in locks:
            new = hashlib.sha256(data).hexdigest() if data is not None else None
            if new not in locks[p]:
                msg = f"{p}: frozen by a lock; this {'delete' if status == 'D' else 'change'} breaks its hash"
                if agent:
                    errors.append(msg)
                else:
                    warns.append(msg + " (owner: allowed, but that lock's verify will fail)")
        if data and any(r.search(data) for r in SECRET_RES):
            errors.append(f"{p}: looks like it contains a secret value")
        if agent:
            owner, src = resolve(p, claims)
            if owner is None:
                errors.append(f"{p}: conflicting claims {src}; fix the claims first")
            elif not allowed(agent, owner):
                errors.append(f"{p}: owned by {owner} ({', '.join(src)}); agree, then `claims.py set`")
            elif agent in AGENTS and p in overlap and owner != agent:
                errors.append(f"{p}: also changed on {', '.join(overlap[p])} and not claimed by {agent}; claim it first")
            elif owner == "unclaimed" and agent in AGENTS:
                unclaimed.append(p)
    return errors, warns, unclaimed


def _auto_claim(agent, branch, paths, cwd, out):
    """First committer claims unclaimed paths for its task (best effort: .git may be read-only)."""
    task = branch.split("/", 1)[1] if "/" in branch else ""
    if not paths:
        return
    if not TASK_RE.match(task) or not (claims_dir(cwd) / f"{task}.md").exists():
        for p in paths:
            print(f"[agent-guard] warn ({agent}): {p}: unclaimed; claim it with claims.py set", file=out)
        return
    try:
        for p in paths:
            set_rule(task, p, agent, cwd, who=f"{agent} (auto, first commit)")
        print(f"[agent-guard] auto-claimed {len(paths)} path(s) for {agent} in {task}", file=out)
    except OSError as exc:
        print(f"[agent-guard] warn ({agent}): could not auto-claim ({exc}); run claims.py set", file=out)


def _report(who, errors, warns, out):
    for w in warns:
        print(f"[agent-guard] warn ({who}): {w}", file=out)
    for e in errors:
        print(f"[agent-guard] BLOCK ({who}): {e}", file=out)
    if errors:
        print("[agent-guard] see AGENTS.md 'Claude–Codex collaboration'. Do not use --no-verify.", file=out)


def run_hook(cwd=None, env=None, out=sys.stderr) -> int:
    try:
        agent = detect_agent(cwd, env)
    except ValueError as exc:
        _report("?", [str(exc)], [], out)
        return 1
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd, check=False).decode().strip()
    in_main = toplevel(cwd).resolve() == main_checkout(cwd).resolve()
    errors, warns, unclaimed = check_entries(staged(cwd), agent, branch, cwd, in_main)
    _report(agent or "owner", errors, warns, out)
    if errors:
        return 1
    if agent in AGENTS:
        _auto_claim(agent, branch, unclaimed, cwd, out)
    return 0


def run_push_hook(cwd=None, env=None, out=sys.stderr) -> int:
    try:
        agent = detect_agent(cwd, env)
        why = ""
    except ValueError as exc:
        agent, why = "?", str(exc)
    if agent:
        print(f"[agent-guard] BLOCK ({agent}): agents never push. {why}".strip(), file=out)
        return 1
    return 0


def audit(branch, base=None, cwd=None, out=sys.stdout) -> int:
    """Check every commit on <branch> since <base> (default: merge-base with HEAD).

    Covers what the commit hook cannot see: revert, cherry-pick, rebase and clean merges."""
    agent = branch.split("/", 1)[0] if branch.startswith(tuple(f"{a}/" for a in AGENTS)) else None
    base = base or git("merge-base", "HEAD", branch, cwd=cwd).decode().strip()
    bad = 0
    for c in git("rev-list", "--reverse", "--no-merges", f"{base}..{branch}", cwd=cwd).decode().split():
        raw = git("diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", "--no-commit-id", f"{c}^", c, cwd=cwd)
        errors, _, _ = check_entries(parse_raw(raw), agent, branch, cwd)
        for e in errors:
            print(f"{c[:10]} BLOCK: {e}", file=out)
        bad += len(errors)
    print(f"audit {branch} since {base[:10]}: {'clean' if not bad else f'{bad} problem(s)'}", file=out)
    return 1 if bad else 0


def whereami(cwd=None, env=None, out=sys.stdout) -> int:
    try:
        agent = detect_agent(cwd, env)
    except ValueError as exc:
        print(f"IDENTITY CONFLICT: {exc}", file=out)
        return 1
    top = toplevel(cwd)
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd, check=False).decode().strip()
    in_main = top.resolve() == main_checkout(cwd).resolve()
    print(f"agent={agent or 'owner'} worktree={top} branch={branch or 'detached'}", file=out)
    if agent in AGENTS and (in_main or not branch.startswith(f"{agent}/")):
        print(f"STOP: {agent} must not write here. Run scripts/agents/new_worktree.sh {agent} <task>.", file=out)
        return 1
    return 0


# ---------------------------------------------------------------- cli


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("task")
    for o in OWNERS:
        i.add_argument(f"--{o}", nargs="*", default=[])
    i.add_argument("--note", default="")
    s = sub.add_parser("set")
    s.add_argument("task")
    s.add_argument("glob")
    s.add_argument("owner")
    sh = sub.add_parser("show")
    sh.add_argument("task", nargs="?")
    o = sub.add_parser("owner")
    o.add_argument("path")
    c = sub.add_parser("check")
    c.add_argument("agent", choices=AGENTS + ("integrator",))
    c.add_argument("paths", nargs="+")
    t = sub.add_parser("task")
    t.add_argument("task")
    g = sub.add_parser("go")
    g.add_argument("task")
    g.add_argument("words")
    au = sub.add_parser("audit")
    au.add_argument("branch")
    au.add_argument("--base")
    for name in ("whereami", "hook", "merge-hook", "push-hook"):
        sub.add_parser(name)
    a = ap.parse_args(argv)

    if a.cmd == "init":
        rules = [(gl, own) for own in OWNERS for gl in getattr(a, own)]
        print(write_claims(a.task, rules, a.note or "init"))
    elif a.cmd == "set":
        print(set_rule(a.task, a.glob, a.owner))
    elif a.cmd == "show":
        d = claims_dir()
        files = [d / f"{a.task}.md"] if a.task else sorted(d.glob("*.md")) if d.is_dir() else []
        for f in files:
            print(f.read_text() if f.exists() else f"(no claims for {f.stem})")
    elif a.cmd == "owner":
        owner, src = resolve(a.path, load())
        print(f"{a.path}: {owner or 'CONFLICT'} {src}")
    elif a.cmd == "check":
        claims, bad = load(), 0
        for p in a.paths:
            owner, src = resolve(p, claims)
            ok = allowed(a.agent, owner)
            bad += not ok
            print(f"{'ok  ' if ok else 'DENY'} {p}: {owner or 'CONFLICT'} {src}")
        return 1 if bad else 0
    elif a.cmd == "task":
        print(task_path(a.task))
    elif a.cmd == "go":
        print(record_go(a.task, a.words))
    elif a.cmd == "audit":
        return audit(a.branch, a.base)
    elif a.cmd == "whereami":
        return whereami()
    elif a.cmd in ("hook", "merge-hook"):
        return run_hook()
    elif a.cmd == "push-hook":
        return run_push_hook()
    return 0


if __name__ == "__main__":
    sys.exit(main())
