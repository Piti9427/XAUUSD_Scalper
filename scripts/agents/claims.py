"""Claude x Codex collaboration guard: shared claims, task state and the git hooks.

Workflow (owner decision 2026-12-20): one branch per task, ``<agent>/<task>`` cut from
``develop``, pushed to GitHub and merged into ``develop`` through a pull request that
the other agent (normally Claude) reviews and the owner merges. ``main`` is the release
branch: the owner merges ``develop`` into it. Agents take turns in the owner's main
folder; the *baton* says who holds the folder (agent worktrees stay optional).

Shared state lives in the git common dir so every worktree sees it at once and
nothing about it is committed:
  .git/agent-baton.json         who holds the main folder and on which branch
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
  claims.py whereami                       # start-of-turn check: identity, folder, branch, baton
  claims.py baton status|take <agent> <task>|release
  claims.py ci-check [--base REF] [--branch NAME]  # GitHub Actions: check a PR's commits
  claims.py task <task>                    # print the shared task-state path
  claims.py go <task> "<owner's words>"    # record a data-exposure GO with ICT time
  claims.py audit <branch> [--base REF]    # integrator: check every commit before merging
  claims.py hook | merge-hook | push-hook  # git hook entry points (push-hook reads stdin)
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
INTEGRATION = "develop"  # PR base; ``main`` is the release branch
PROTECTED = ("main", "develop")
ZERO = "0" * 40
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
    (".github/**", "integrator"),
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
    re.compile(
        rb"https://(?:discord(?:app)?\.com/api/webhooks|hooks\.slack\.com|ntfy\.sh)/[A-Za-z0-9_/-]{8,}"
    ),
    re.compile(rb"\b(?:ghp_|github_pat_|sk-ant-|sk-)[A-Za-z0-9_-]{30,}"),
)


# ---------------------------------------------------------------- paths


def git(*args, cwd=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode().strip()}")
    return r.stdout


def common_dir(cwd=None) -> Path:
    return Path(
        git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd).decode().strip()
    )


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
    return any(matches(g, path) for g in EXCLUDED) and not any(
        matches(g, path) for g in EXCLUDED_OK
    )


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
    lines = [
        f"# Claims · {task}",
        "",
        f"Created {stamp()} — {note}",
        "",
        "## Rules (last match wins)",
        "",
    ]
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
        fh.write(f'\n- **GO** {stamp()} (recorded by {safe_agent(cwd)}): owner said: "{words}"\n')
    return p


# ---------------------------------------------------------------- baton (who holds the main folder)


def baton_path(cwd=None) -> Path:
    return common_dir(cwd) / "agent-baton.json"


def baton(cwd=None):
    try:
        b = json.loads(baton_path(cwd).read_text())
        return b if isinstance(b, dict) and b.get("holder") in AGENTS else None
    except (OSError, ValueError):
        return None


def dirty(cwd=None):
    """Tracked changes plus untracked files that are not ignored."""
    return [
        ln
        for ln in git("status", "--porcelain", "--untracked-files=normal", cwd=cwd)
        .decode()
        .splitlines()
        if ln
    ]


def take_baton(agent, task, cwd=None, out=sys.stdout, env=None) -> int:
    branch_prefix = agent
    if (
        agent == "integrator"
    ):  # the main Claude session folding docs: holder claude, integrator/<task>
        agent = "claude"
    """Give the main folder to <agent> for <task>. The caller must be that agent (or the owner)
    and the folder must be clean. Creating the baton file is atomic."""
    if agent not in AGENTS or not TASK_RE.match(task):
        print(f"usage: baton take <claude|codex|integrator> <task>  (got {agent} {task})", file=out)
        return 2
    try:
        who = detect_agent(cwd, env)
    except ValueError as exc:
        print(f"IDENTITY CONFLICT: {exc}", file=out)
        return 1
    if who is not None and (who if who != "integrator" else "claude") != agent:
        print(f"REFUSED: {who} cannot take the baton for {agent}", file=out)
        return 1
    cur = baton(cwd)
    if cur and cur["holder"] != agent:
        print(
            f"BUSY: {cur['holder']} holds the folder on {cur['branch']} since {cur['since']}.",
            file=out,
        )
        return 1
    d = dirty(cwd)
    if d:
        print(
            "REFUSED: the folder has uncommitted or untracked work; commit, move or ask the owner:",
            file=out,
        )
        print("\n".join("  " + x for x in d[:20]), file=out)
        return 1
    data = (
        json.dumps({"holder": agent, "branch": f"{branch_prefix}/{task}", "since": stamp()}) + "\n"
    )
    path = baton_path(cwd)
    try:
        if cur:  # the same agent moves to another task
            tmp = path.with_suffix(".tmp")
            tmp.write_text(data)
            os.replace(tmp, path)
        else:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(fd, "w") as fh:
                fh.write(data)
    except FileExistsError:
        print(
            "BUSY: another agent took the baton a moment ago; run `claims.py baton status`",
            file=out,
        )
        return 1
    except OSError as exc:
        print(
            f"REFUSED: cannot write {path} ({exc.strerror}). Codex: ask for escalated permission "
            "for start_task.sh/finish_task.sh and git commands (the sandbox keeps .git read-only).",
            file=out,
        )
        return 1
    print(f"baton: {agent} holds the folder for {branch_prefix}/{task}", file=out)
    return 0


def release_baton(cwd=None, force=False, out=sys.stdout, env=None) -> int:
    """Only the holder (or the owner) releases; ``force`` (uncommitted work present) is owner-only."""
    cur = baton(cwd)
    if not cur:
        print("baton: nobody holds the folder", file=out)
        return 0
    try:
        who = detect_agent(cwd, env)
    except ValueError as exc:
        print(f"IDENTITY CONFLICT: {exc}", file=out)
        return 1
    if who is not None and (who if who != "integrator" else "claude") != cur["holder"]:
        print(f"REFUSED: {cur['holder']} holds the baton; {who} cannot release it", file=out)
        return 1
    if force and who is not None:
        print("REFUSED: --force is for the owner only", file=out)
        return 1
    d = dirty(cwd)
    if d and not force:
        print(
            f"REFUSED: {cur['holder']} still has uncommitted work here; commit it first:", file=out
        )
        print("\n".join("  " + x for x in d[:20]), file=out)
        return 1
    try:
        baton_path(cwd).unlink()
    except OSError as exc:
        print(
            f"REFUSED: cannot remove the baton ({exc.strerror}); Codex needs escalated permission",
            file=out,
        )
        return 1
    print(f"baton: released by {cur['holder']} ({cur['branch']})", file=out)
    return 0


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
        if marker == "codex" and explicit != "codex":
            raise ValueError(f"AGENT_ID={explicit} from a codex session; codex is always codex")
        if marker == "claude" and explicit not in ("claude", "integrator"):
            raise ValueError(
                f"AGENT_ID={explicit} from a claude session; only claude or integrator"
            )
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
    refs = git(
        "for-each-ref", "--format=%(refname:short)", *[f"refs/heads/{a}/" for a in other], cwd=cwd
    )
    for ref in refs.decode().split():
        base = git("merge-base", "HEAD", ref, cwd=cwd, check=False).decode().strip()
        if base:
            for p in (
                git("diff", "--name-only", "--no-renames", base, ref, cwd=cwd, check=False)
                .decode()
                .split()
            ):
                seen.setdefault(p, []).append(ref)
    return seen


def check_entries(entries, agent, branch, cwd=None, in_main=False, holder=None, content_only=False):
    """Shared by the commit hook, the audit and CI. Returns (errors, warnings, unclaimed).

    ``holder`` is the baton dict; it only matters when ``in_main`` (the owner's folder).
    ``content_only`` (pushes, merge commits) skips branch, baton, task claims and overlap checks."""
    errors, warns, unclaimed = [], [], []
    locks = lock_sources(cwd)
    claims = load(cwd) if agent else {}
    overlap = other_branch_paths(agent, cwd) if agent in AGENTS and not content_only else {}

    if agent == "integrator" and branch in PROTECTED and not content_only:
        errors.append(
            f"integrator never commits on {branch}; use an integrator/<task> branch and a PR"
        )
    if content_only:
        pass
    elif agent in AGENTS:
        if not branch.startswith(f"{agent}/"):
            errors.append(
                f"{agent} may commit only on {agent}/* branches (current: {branch or 'detached'})"
            )
        if in_main and not (holder and holder["holder"] == agent and holder["branch"] == branch):
            who = (
                f"{holder['holder']} holds it on {holder['branch']}"
                if holder
                else "nobody holds it"
            )
            errors.append(
                f"{agent} does not hold the main folder for {branch or 'detached'} ({who}); "
                f"run scripts/agents/start_task.sh {agent} <task>"
            )
    if (
        agent == "integrator"
        and in_main
        and branch.startswith("integrator/")
        and not (holder and holder["holder"] == "claude" and holder["branch"] == branch)
    ):
        errors.append(
            f"integrator does not hold the main folder for {branch}; run start_task.sh integrator <task>"
        )
    if agent == "integrator" and in_main and holder and holder["holder"] != "claude":
        errors.append(
            f"{holder['holder']} holds the main folder; the integrator waits for finish_task.sh"
        )
    if agent == "integrator" and branch.startswith("codex/"):
        errors.append("integrator never commits on a codex/* branch; review it in the PR instead")

    for status, mode, sha, p in entries:
        data = blob(sha, cwd) if status != "D" else None
        if excluded(p):
            errors.append(f"{p}: excluded file (secrets/handoff never committed)")
        elif agent in AGENTS and any(matches(g, p) for g in AGENT_EXCLUDED):
            errors.append(
                f"{p}: agents never commit runs/, data/ or logs/ (outputs, inputs, worktree links)"
            )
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
                errors.append(
                    f"{p}: owned by {owner} ({', '.join(src)}); agree, then `claims.py set`"
                )
            elif agent in AGENTS and p in overlap and owner != agent:
                errors.append(
                    f"{p}: also changed on {', '.join(overlap[p])} and not claimed by {agent}; claim it first"
                )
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
            print(
                f"[agent-guard] warn ({agent}): {p}: unclaimed; claim it with claims.py set",
                file=out,
            )
        return
    try:
        for p in paths:
            set_rule(task, p, agent, cwd, who=f"{agent} (auto, first commit)")
        print(f"[agent-guard] auto-claimed {len(paths)} path(s) for {agent} in {task}", file=out)
    except OSError as exc:
        print(
            f"[agent-guard] warn ({agent}): could not auto-claim ({exc}); run claims.py set",
            file=out,
        )


def _report(who, errors, warns, out):
    for w in warns:
        print(f"[agent-guard] warn ({who}): {w}", file=out)
    for e in errors:
        print(f"[agent-guard] BLOCK ({who}): {e}", file=out)
    if errors:
        print(
            "[agent-guard] see AGENTS.md 'Claude–Codex collaboration'. Do not use --no-verify.",
            file=out,
        )


def merge_sources(cwd=None, env=None):
    """Commits being merged in: MERGE_HEAD (pre-commit after a conflict) or, in
    pre-merge-commit where MERGE_HEAD is not written yet, the refs named in GIT_REFLOG_ACTION."""
    env = os.environ if env is None else env
    gitdir = Path(git("rev-parse", "--path-format=absolute", "--git-dir", cwd=cwd).decode().strip())
    for f in (gitdir / "MERGE_HEAD",):
        if f.exists():
            return f.read_text().split()
    action = env.get("GIT_REFLOG_ACTION", "")
    if not action.startswith("merge "):
        return []
    out = []
    for word in action.split()[1:]:
        sha = (
            git("rev-parse", "-q", "--verify", f"{word}^{{commit}}", cwd=cwd, check=False)
            .decode()
            .strip()
        )
        if sha:
            out.append(sha)
    return out


def drop_merged_in(entries, cwd=None, env=None):
    """During a merge, ignore paths whose staged content is exactly a merged-in side's."""
    theirs_refs = merge_sources(cwd, env)
    if not theirs_refs:
        return entries
    keep = []
    for status, mode, sha, p in entries:
        same = False
        for ref in theirs_refs:
            theirs = (
                git("rev-parse", "-q", "--verify", f"{ref}:{p}", cwd=cwd, check=False)
                .decode()
                .strip()
            )
            if (status == "D" and not theirs) or (status != "D" and theirs == sha):
                same = True
        if not same:
            keep.append((status, mode, sha, p))
    return keep


def run_hook(cwd=None, env=None, out=sys.stderr) -> int:
    try:
        agent = detect_agent(cwd, env)
    except ValueError as exc:
        _report("?", [str(exc)], [], out)
        return 1
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd, check=False).decode().strip()
    in_main = toplevel(cwd).resolve() == main_checkout(cwd).resolve()
    entries = drop_merged_in(staged(cwd), cwd, env)
    errors, warns, unclaimed = check_entries(entries, agent, branch, cwd, in_main, baton(cwd))
    _report(agent or "owner", errors, warns, out)
    if errors:
        return 1
    if agent in AGENTS:
        _auto_claim(agent, branch, unclaimed, cwd, out)
    return 0


def commit_entries(c, cwd=None):
    """[(entries, is_merge)] for one commit. A merge yields only its 'evil' paths: content that
    matches none of its parents (conflict resolutions or sneaked-in changes)."""
    parents = git("rev-list", "--parents", "-n", "1", c, cwd=cwd).decode().split()[1:]
    if len(parents) <= 1:
        args = ["diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", "--no-commit-id"]
        raw = git(*args, *(["--root", c] if not parents else [parents[0], c]), cwd=cwd)
        return parse_raw(raw), False
    first = parse_raw(
        git("diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", parents[0], c, cwd=cwd)
    )
    evil = []
    for status, mode, sha, p in first:
        others = [
            git("rev-parse", "-q", "--verify", f"{q}:{p}", cwd=cwd, check=False).decode().strip()
            for q in parents[1:]
        ]
        if not any((status == "D" and not o) or (status != "D" and o == sha) for o in others):
            evil.append((status, mode, sha, p))
    return evil, True


def net_entries(base, head="HEAD", cwd=None):
    raw = git("diff", "--raw", "-z", "--no-renames", "--no-abbrev", base, head, cwd=cwd)
    return parse_raw(raw)


PUSH_PREFIXES = {
    "claude": ("claude/",),
    "codex": ("codex/",),
    "integrator": ("integrator/", "claude/"),
}
PUSH_SCAN_LIMIT = 2000


def check_push(agent, lines, cwd=None, remote="origin"):
    """Errors for ``pre-push`` stdin lines: <local ref> <local sha> <remote ref> <remote sha>.

    Agents push only their own ``<agent>/*`` branches, never delete, never force.
    The owner and the integrator may not force-push or delete ``main``/``develop`` either."""
    errors = []
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        lref, lsha, rref, rsha = parts
        name = rref.removeprefix("refs/heads/")
        if not rref.startswith("refs/heads/"):
            if agent:
                errors.append(f"{agent} pushes branches only, not {rref}")
            continue
        if agent and not (name.startswith(PUSH_PREFIXES[agent]) and lref == rref):
            errors.append(
                f"{agent} may push only its own branch under the same name, not {lref} -> {rref}"
            )
            continue
        if lsha == ZERO:
            if agent or name in PROTECTED:
                errors.append(f"deleting {rref} is not allowed here")
            continue
        if rsha != ZERO and (agent or name in PROTECTED):
            ok = subprocess.run(
                ["git", "merge-base", "--is-ancestor", rsha, lsha], cwd=cwd, capture_output=True
            )
            if ok.returncode:
                errors.append(
                    f"{rref}: not a fast-forward of the remote branch (force push or rebase). "
                    "Bring develop in with `git merge origin/develop`, never rebase a pushed branch."
                )
                continue
        # Content: everything pushed is PUBLIC. Scan each new commit before it leaves.
        excl = [f"^{rsha}"] if rsha != ZERO else []
        new = (
            git("rev-list", lsha, *excl, "--not", f"--remotes={remote}", cwd=cwd, check=False)
            .decode()
            .split()
        )
        if len(new) > PUSH_SCAN_LIMIT:
            errors.append(
                f"{rref}: {len(new)} new commits; too many to scan, push in smaller steps"
            )
            continue
        for c in new:
            entries, merge = commit_entries(c, cwd)
            errs, _, _ = check_entries(
                entries, None if merge else agent, name, cwd, content_only=True
            )
            errors += [f"{c[:10]} {e}" for e in errs]
    return errors


def run_push_hook(cwd=None, env=None, out=sys.stderr, stdin=None, remote=None) -> int:
    try:
        agent = detect_agent(cwd, env)
    except ValueError as exc:
        _report("?", [str(exc)], [], out)
        return 1
    lines = (stdin if stdin is not None else sys.stdin).read().splitlines()
    errors = check_push(agent, lines, cwd, remote or "origin")
    _report(agent or "owner", errors, [], out)
    return 1 if errors else 0


def audit(branch, base=None, cwd=None, out=sys.stdout) -> int:
    """Check every commit on <branch> since <base> (default: merge-base with HEAD).

    Covers what the commit hook cannot see: revert, cherry-pick, rebase and clean merges."""
    agent = branch_agent(branch)
    base = base or git("merge-base", "HEAD", branch, cwd=cwd).decode().strip()
    errors = review_range(base, branch, agent, cwd)
    for e in errors:
        print(f"BLOCK: {e}", file=out)
    print(
        f"audit {branch} since {base[:10]}: {'clean' if not errors else f'{len(errors)} problem(s)'}",
        file=out,
    )
    return 1 if errors else 0


def branch_agent(branch):
    head = branch.split("/", 1)[0] if "/" in branch else ""
    return head if head in AGENTS + ("integrator",) else None


def review_range(base, head, agent, cwd=None):
    """Every commit's content (merges: only paths that match no parent) plus the net diff
    with the full rules for the branch's agent. Returns a list of error strings."""
    mb = git("merge-base", base, head, cwd=cwd).decode().strip()
    errors = []
    for c in git("rev-list", "--reverse", f"{mb}..{head}", cwd=cwd).decode().split():
        entries, merge = commit_entries(c, cwd)
        errs, _, _ = check_entries(entries, None if merge else agent, head, cwd, content_only=True)
        errors += [f"{c[:10]} {e}" for e in errs]
    errs, _, _ = check_entries(net_entries(mb, head, cwd), agent, head, cwd, content_only=True)
    errors += [f"net diff: {e}" for e in errs]
    return errors


def ci_check(base=None, branch=None, cwd=None, env=None, out=sys.stdout) -> int:
    """GitHub Actions entry: check every commit of a pull request against the fixed rules.

    The runner has no claims or locks, so this checks what does not need them: the
    agent prefix of the head branch, integrator-only files (including CI itself),
    excluded files, secrets, runs/data/logs and symlinks."""
    env = os.environ if env is None else env
    branch = branch or env.get("GITHUB_HEAD_REF") or env.get("GITHUB_REF_NAME", "")
    base = base or f"origin/{env.get('GITHUB_BASE_REF') or INTEGRATION}"
    agent = branch_agent(branch)
    errors = review_range(base, "HEAD", agent, cwd)
    for e in errors:
        print(f"::error::{e}", file=out)
    mb = git("merge-base", base, "HEAD", cwd=cwd).decode().strip()
    for status, mode, sha, p in net_entries(mb, "HEAD", cwd):
        owner = resolve(p, {})[0]
        if owner == "integrator" or any(matches(g, p) for g in AGENT_EXCLUDED) or mode == "120000":
            level = "warning" if agent in (None, "integrator") else "error"
            if level == "warning":
                print(
                    f"::warning::{p}: integrator-only, runs/data/logs or symlink; the owner must review it",
                    file=out,
                )
    print(
        f"agent-guard ci-check {branch or 'HEAD'} ({agent or 'not an agent branch'}) vs {base}: "
        f"{'clean' if not errors else f'{len(errors)} problem(s)'}",
        file=out,
    )
    return 1 if errors else 0


def whereami(cwd=None, env=None, out=sys.stdout) -> int:
    try:
        agent = detect_agent(cwd, env)
    except ValueError as exc:
        print(f"IDENTITY CONFLICT: {exc}", file=out)
        return 1
    top = toplevel(cwd)
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd, check=False).decode().strip()
    in_main = top.resolve() == main_checkout(cwd).resolve()
    hold = baton(cwd)
    held = f"{hold['holder']} on {hold['branch']} since {hold['since']}" if hold else "free"
    print(
        f"agent={agent or 'owner'} folder={top} branch={branch or 'detached'} baton={held}",
        file=out,
    )
    if agent not in AGENTS:
        return 0
    if not branch.startswith(f"{agent}/"):
        print(
            f"STOP: {agent} must not write on {branch or 'detached'}. "
            f"Run scripts/agents/start_task.sh {agent} <task> (reading and reviewing are fine).",
            file=out,
        )
        return 1
    if in_main and not (hold and hold["holder"] == agent and hold["branch"] == branch):
        print(
            f"STOP: {agent} does not hold the main folder for {branch} (baton: {held}).", file=out
        )
        return 1
    return 0


# ---------------------------------------------------------------- cli


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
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
    b = sub.add_parser("baton")
    b.add_argument("action", choices=("status", "take", "release"))
    b.add_argument("agent", nargs="?")
    b.add_argument("task", nargs="?")
    b.add_argument(
        "--force", action="store_true", help="owner only: release with uncommitted work present"
    )
    ci = sub.add_parser("ci-check")
    ci.add_argument("--base")
    ci.add_argument("--branch")
    for name in ("whereami", "hook", "merge-hook"):
        sub.add_parser(name)
    ph = sub.add_parser("push-hook")
    ph.add_argument("remote", nargs="*")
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
    elif a.cmd == "baton":
        if a.action == "status":
            cur = baton()
            print(json.dumps(cur) if cur else "free")
        elif a.action == "take":
            return take_baton(a.agent or "", a.task or "")
        else:
            return release_baton(force=a.force)
    elif a.cmd == "ci-check":
        return ci_check(a.base, a.branch)
    elif a.cmd in ("hook", "merge-hook"):
        return run_hook()
    elif a.cmd == "push-hook":
        return run_push_hook(remote=a.remote[0] if a.remote else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
