#!/bin/sh
# Hand the task to review: scripts/agents/finish_task.sh [--no-pr] [base]
# Requires a clean folder on your own branch. Pushes it, opens a pull request into
# <base> (default develop) unless an open one exists, releases the baton and returns the
# folder to an up-to-date <base>. The other agent reviews; the owner merges.
# Codex: needs escalated permission (network, .git).
set -eu
pr=1
[ "${1:-}" = "--no-pr" ] && { pr=0; shift; }
base=${1:-develop}
common=$(git rev-parse --path-format=absolute --git-common-dir)
guard="$common/agent-guard/claims.py"
branch=$(git symbolic-ref --short HEAD)
case "$branch" in claude/*|codex/*|integrator/*) ;; *) echo "not on an agent branch: $branch" >&2; exit 1 ;; esac
if [ -n "$(git status --porcelain --untracked-files=normal)" ]; then
  echo "uncommitted or untracked work; commit it (or ask the owner) before finishing:" >&2
  git status --short >&2
  exit 1
fi
trap 'echo "finish_task stopped before the end: you still hold the baton on $branch. Fix the error and run finish_task.sh again." >&2' EXIT
git push --quiet -u origin "$branch"
if [ "$pr" = 1 ]; then
  url=$(gh pr list --head "$branch" --base "$base" --state open --json url -q '.[0].url' 2>/dev/null || true)
  if [ -n "$url" ]; then
    echo "PR (updated): $url"
  else
    task=${branch#*/}
    sig=""
    [ "${branch%%/*}" != codex ] && sig="

🤖 Generated with [Claude Code](https://claude.com/claude-code)"
    gh pr create --base "$base" --head "$branch" --title "$branch" --body "Task: \`$task\` (${branch%%/*}).

- Task state: \`.git/agent-tasks/$task.md\` on the owner's machine (not in git).
- Changelog / lessons: \`docs/tasks/$task/\`.
- Review: the other agent runs \`claims.py audit $branch --base origin/$base\` and reviews the code. The owner merges.$sig"
  fi
fi
python3 -I "$guard" baton release
git switch --quiet "$base"
git fetch --quiet origin "$base" && git merge --quiet --ff-only "origin/$base" 2>/dev/null || true
trap - EXIT
echo "folder is back on $base and free"
