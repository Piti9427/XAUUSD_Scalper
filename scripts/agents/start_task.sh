#!/bin/sh
# Take the main folder for one task:
#   scripts/agents/start_task.sh <claude|codex|integrator> <task> [base]
# Refuses if another agent holds the baton or the folder is not clean. Creates or resumes
# branch <agent>/<task> (integrator: integrator/<task>) from origin/<base> (default develop).
# Codex: git and this script write .git and use the network; ask for escalated permission.
set -eu
usage="usage: start_task.sh <claude|codex|integrator> <task> [base]"
agent=${1:?$usage}
task=${2:?$usage}
base=${3:-develop}
case "$agent" in claude|codex|integrator) ;; *) echo "$usage" >&2; exit 2 ;; esac
common=$(git rev-parse --path-format=absolute --git-common-dir)
guard="$common/agent-guard/claims.py"
[ -f "$guard" ] || { echo "pinned guard missing; the owner runs scripts/agents/install_hooks.sh" >&2; exit 1; }
[ -w "$common" ] || { echo ".git is read-only here (Codex sandbox?): ask for escalated permission to run start_task.sh" >&2; exit 1; }
branch="$agent/$task"
git fetch --quiet origin "$base" || echo "warn: could not fetch origin/$base; using local refs" >&2
git fetch --quiet origin "$branch" 2>/dev/null || true
python3 -I "$guard" baton take "$agent" "$task"
# From here on, give the baton back if anything fails.
trap 'echo "start_task failed; releasing the baton" >&2; python3 -I "$guard" baton release >&2 || true' EXIT
if git show-ref --verify --quiet "refs/heads/$branch"; then
  git switch --quiet "$branch"
  if git show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    git merge --quiet --ff-only "origin/$branch" 2>/dev/null \
      || echo "warn: local $branch and origin/$branch differ; reconcile with git merge, never rebase" >&2
  fi
elif git show-ref --verify --quiet "refs/remotes/origin/$branch"; then
  git switch --quiet -c "$branch" --track "origin/$branch"
else
  start="origin/$base"
  git rev-parse --verify --quiet "$start" >/dev/null || start="$base"
  git switch --quiet -c "$branch" --no-track "$start"
fi
trap - EXIT
python3 -I "$guard" init "$task" --shared "docs/tasks/$task/**" --note "start_task $agent" >/dev/null 2>&1 || true
state=$(python3 -I "$guard" task "$task")
if [ ! -f "$state" ]; then
  tpl="$(git rev-parse --show-toplevel)/docs/templates/task.md"
  if [ -f "$tpl" ]; then sed "s/<task>/$task/g" "$tpl" > "$state"; else printf '# Task · %s\n\n- **Goal:**\n- **Next step:**\n' "$task" > "$state"; fi
fi
echo "branch: $branch (base $base)"
echo "state:  $state"
id=$agent; [ "$agent" = integrator ] && id="integrator (AGENT_ID=integrator)"
echo "next:   python3 scripts/agents/claims.py whereami   # as $id"
