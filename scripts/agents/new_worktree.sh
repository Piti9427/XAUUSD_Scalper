#!/bin/sh
# Create an isolated worktree for one agent and one task (invariant 1).
#
#   scripts/agents/new_worktree.sh <claude|codex> <task> [base-ref]   (default origin/develop)
# Optional: only when two agents must write at the same time; the default is start_task.sh.
#
# - worktree: ../XAUUSD_Scalper-<agent>-<task>, branch <agent>/<task>
# - links gitignored inputs back to the main checkout: logs/ whole, and every
#   ignored path under data/ and runs/ (those trees mix tracked and ignored files).
#   Linked runs/<study> folders are SHARED with the main checkout; write new studies
#   under runs/<new-study>/ (a real folder in the worktree) and freeze them with
#   freeze_lock.py, which registers the lock for every worktree.
# - starts shared claims (.git/agent-claims/<task>.md) and shared task state
#   (.git/agent-tasks/<task>.md) if they do not exist yet
# - refuses a base that does not contain the guard (set ALLOW_OLD_BASE=1 to override)
set -eu
agent=${1:?agent: claude or codex}
task=${2:?task id, e.g. r35-gvz}
case "$agent" in claude|codex) ;; *) echo "agent must be claude or codex" >&2; exit 2 ;; esac
case "$task" in *[!a-z0-9._-]*|"") echo "task id: lowercase letters, digits, . _ -" >&2; exit 2 ;; esac

common=$(git rev-parse --path-format=absolute --git-common-dir)
main=$(dirname "$common")
git -C "$main" fetch --quiet origin develop 2>/dev/null || true
base=${3:-$(git -C "$main" rev-parse --verify -q origin/develop || git -C "$main" rev-parse HEAD)}
wt="$(dirname "$main")/$(basename "$main")-$agent-$task"
branch="$agent/$task"

if [ ! -f "$common/agent-guard/claims.py" ]; then
  echo "guard not installed; run scripts/agents/install_hooks.sh first" >&2; exit 1
fi
if ! git -C "$main" show-ref --verify --quiet "refs/heads/$branch" \
   && ! git -C "$main" cat-file -e "$base:scripts/agents/claims.py" 2>/dev/null \
   && [ "${ALLOW_OLD_BASE:-0}" != 1 ]; then
  echo "base $base does not contain the agent guard or the new AGENTS.md rules." >&2
  echo "Merge the workflow branch first, pass a base that has it, or set ALLOW_OLD_BASE=1." >&2
  exit 1
fi
if [ -e "$wt" ]; then echo "exists: $wt" >&2; exit 1; fi
if git -C "$main" show-ref --verify --quiet "refs/heads/$branch"; then
  git -C "$main" worktree add "$wt" "$branch"
else
  git -C "$main" worktree add -b "$branch" "$wt" "$base"
fi

if [ -e "$main/logs" ] && [ ! -e "$wt/logs" ]; then
  ln -s "$main/logs" "$wt/logs"
fi
git -C "$main" ls-files -z --others --ignored --exclude-standard --directory -- data runs |
  tr '\0' '\n' | while IFS= read -r rel; do
    rel=${rel%/}
    [ -n "$rel" ] || continue
    if [ ! -e "$wt/$rel" ] && [ ! -L "$wt/$rel" ]; then
      mkdir -p "$(dirname "$wt/$rel")"
      ln -s "$main/$rel" "$wt/$rel"
    fi
  done

guard="$common/agent-guard/claims.py"
if [ ! -f "$common/agent-claims/$task.md" ]; then
  (cd "$wt" && python3 -I "$guard" init "$task" --shared "docs/tasks/$task/**" \
     --note "started by new_worktree.sh for $agent; add globs with claims.py set") 2>/dev/null \
   || [ -f "$common/agent-claims/$task.md" ]
fi
state="$common/agent-tasks/$task.md"
tpl="$main/docs/templates/task.md"
[ -f "$tpl" ] || tpl="$wt/docs/templates/task.md"
if [ ! -f "$state" ] && [ -f "$tpl" ]; then
  mkdir -p "$common/agent-tasks"
  sed "s/<task>/$task/g" "$tpl" > "$state"
fi

echo "worktree: $wt"
echo "branch:   $branch"
echo "claims:   $common/agent-claims/$task.md"
echo "state:    $state"
echo "next:     cd \"$wt\" && AGENT_ID=$agent python3 scripts/agents/claims.py whereami"
