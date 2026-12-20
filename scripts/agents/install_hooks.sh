#!/bin/sh
# Install (or refresh) the agent guard: pins claims.py into <common-dir>/agent-guard/
# and installs pre-commit, pre-merge-commit and pre-push for every worktree.
# Re-run after changing claims.py. Refuses to overwrite a different existing hook.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
common=$(git rev-parse --path-format=absolute --git-common-dir)
if [ -n "$(git config --get core.hooksPath || true)" ]; then
  echo "core.hooksPath is set; install manually into that folder" >&2
  exit 1
fi
case "$(git symbolic-ref --short -q HEAD || true)" in
  claude/*|codex/*|integrator/*) echo "refusing: the folder is on an agent branch; pin the guard from develop or the owner's branch" >&2; exit 1 ;;
esac
if [ -f "$common/agent-baton.json" ]; then echo "refusing: an agent holds the folder (baton); wait for finish_task.sh" >&2; exit 1; fi
mkdir -p "$common/hooks" "$common/agent-guard" "$common/agent-claims" "$common/agent-tasks" "$common/agent-locks"
for h in pre-commit pre-merge-commit pre-push; do
  dst="$common/hooks/$h"
  if [ -e "$dst" ] && ! cmp -s "$here/hook" "$dst" && ! grep -q "agent guard" "$dst"; then
    echo "a different $h hook exists at $dst; merge it by hand" >&2
    exit 1
  fi
done
rm -f "$common/agent-guard/claims.py"
cp "$here/claims.py" "$common/agent-guard/claims.py"
chmod 444 "$common/agent-guard/claims.py"
for h in pre-commit pre-merge-commit pre-push; do
  cp "$here/hook" "$common/hooks/$h"
  chmod 755 "$common/hooks/$h"
done
echo "installed hooks and pinned guard $(shasum -a 256 "$common/agent-guard/claims.py" | cut -c1-12)"
