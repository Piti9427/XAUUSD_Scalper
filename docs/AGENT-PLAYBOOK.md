# Claude × Codex playbook

This playbook keeps changing. It does **not** fix a format. Pick from it, adapt it, and record what you learn. The only fixed rules are the invariants in [AGENTS.md › Claude–Codex collaboration](../AGENTS.md#claudecodex-collaboration-mandatory). A script enforces them. Everything here is a default you can change for a task. When you change one, say why in the task's `TASK.md`.

## 1. Strength map (defaults from evidence; update it as evidence changes)

| | Codex | Claude |
|---|---|---|
| Strong | Fast, tight implementation. Fail-closed drivers, write-once locks, tamper detection, broad synthetic tests (R34: 48 tests, all 2,592 Joint cells on fixtures) | Spec and prereg design, multi-lens adversarial critique (R34: 54 findings, 4 blockers caught before lock), data sourcing with provenance, process-doc discipline, forensics and recovery |
| Weak, seen in practice | Runs straight into steps that expose data. R34 v2 price QA exposed the IS offsets of 191 events. v3 was started with no prereg. Parallel sub-sessions overlapped on the same files | Overwrote another agent's files (R34). Implementation bugs such as pandas `datetime64[us]` astype. Loses working state after context compaction |
| Cover it with | Owner GO before any data-exposing step (invariant 4). Claims per task. Claude reviews before lock | Worktree, claims and hook (invariants 1–2). Codex owns production code by default. State goes in `TASK.md`, not chat |

Default roles: **Claude designs and reviews, Codex implements and runs, and the main Claude session integrates when the owner says so.** Change them per task when the work leans the other way. For example, Claude can own a data-sourcing or forensics task, and Codex can own a tooling refactor. Record the change with `claims.py set`.

## 2. Pattern menu (pick by size and risk; mix freely)

- **Full research round** (anything that may end in a promotion or a verdict):
  1. Claude writes the spec or prereg and runs an adversarial critique.
  2. Codex reviews feasibility, read-only.
  3. Owner approves.
  4. Codex implements while Claude writes spec tests from the prereg in parallel, without reading the implementation.
  5. Claude reviews the code. Codex fixes the findings.
  6. Owner approves the lock. Codex runs lock and `freeze_lock.py`.
  7. Owner GO. Codex runs evaluate once.
  8. Claude audits the receipts and writes the report. Codex re-checks the numbers.
  9. The integrator merges.
- **Quick fix / ops tooling / refactor:** one agent implements, the other reviews the diff, then integrate. Skip prereg and locks.
- **Spike / exploration:** one agent works alone in its worktree. Nothing gets locked, and nothing counts as evidence. Throw it away or promote it into a full round.
- **Pair debugging:** one agent builds the reproduction and a failing test, and the other proposes the fix. This stops "fixed" claims that nobody can reproduce.
- **Parallel independent pieces:** split by files, with one claim glob per piece, so nobody shares a file.
- **Second opinion only:** the other agent reads and comments in `REVIEW-<agent>.md` and edits nothing.

Cross-check principle (default, not mandatory): **whoever wrote something should not be its only verifier.** Spec tests from the designer, and a numbers check from the implementer, are the cheapest pairings.

## 3. Starting a task (about two minutes)

The owner or the main Claude session sets up both sides:

```sh
sh scripts/agents/install_hooks.sh                   # once per clone, and after any guard change (owner)
scripts/agents/new_worktree.sh claude r35-gvz        # ../XAUUSD_Scalper-claude-r35-gvz
scripts/agents/new_worktree.sh codex  r35-gvz        # ../XAUUSD_Scalper-codex-r35-gvz
python3 scripts/agents/claims.py set r35-gvz 'scripts/research/loop_tune/r35_*.py' codex
python3 scripts/agents/claims.py set r35-gvz 'tests/test_r35_*.py' codex
python3 scripts/agents/claims.py set r35-gvz 'tests/spec_r35_*.py' claude
python3 scripts/agents/claims.py set r35-gvz 'docs/research/*/r35/**' claude
python3 scripts/agents/claims.py show r35-gvz
```

Claims you forget are not fatal. The first agent to commit an unclaimed path gets it, and a path the other branch already touched must be claimed before anyone else commits it.

**Shared task state** is `.git/agent-tasks/<task>.md`. `claims.py task <task>` prints its path. Both agents see it immediately, because it is not on a branch. Keep it short: goal, chosen pattern and why, gates, next step, blockers. Record the owner's data-exposure GO only with `claims.py go <task> "<owner's words>"`.

**Handing a task to Codex.** Open Codex with its working folder set to `../XAUUSD_Scalper-codex-<task>`, with `AGENT_ID=codex` if possible, and paste a 5-line brief:
1. task id and goal
2. "run `python3 scripts/agents/claims.py whereami` first; stop if it says STOP"
3. where the spec lives (often `../XAUUSD_Scalper-claude-<task>/docs/...`, read-only for Codex)
4. which gates are open and which need the owner's GO
5. the next step and what done looks like

Before an edit:
1. `claims.py whereami`
2. `git status`
3. `claims.py check <agent> <paths>`
4. If the task has a lock, run its `verify`.

## 4. Ending a task

1. Write changelog rows in `docs/tasks/<task>/CHANGELOG-<agent>.md` (ICT time from a clock) and lessons in `docs/tasks/<task>/LESSONS-<agent>.md`. Zero lessons is fine. Per-agent files mean the two branches never conflict.
2. Commit on your own branch and never push.
3. The integrator, on the owner's command, does three things:
   - runs `claims.py audit <agent>/<task>`
   - merges the branch
   - folds the changelog rows into `docs/C22-OPERATIONS-PROCESS.md` and the lessons into §7 below
4. When the task is done, the owner removes the worktrees (`git worktree remove`).

## 5. Adapting this playbook

- Agents propose playbook changes in their `LESSONS-<agent>.md`. The integrator folds them in and cites the task. This file belongs to the integrator, so a proposal never conflicts.
- A lesson that repeats **≥2 times** can be proposed as a new invariant. The owner approves it, and then it moves into AGENTS.md and, where possible, the hook.
- An invariant that only adds friction, with no incident behind it, can be proposed for removal. That also needs the owner.

## 6. Known gaps (be honest about them)

- The guard checks commits. It does not stop an agent from *editing* files outside its worktree and never committing them, which is the exact R34 failure. The start-of-turn `whereami` check plus the habit of working only in your own worktree are what cover this. Stronger write-time options need owner approval:
  - a Claude `PreToolUse` hook that runs `claims.py check` on every Edit/Write
  - launching Codex with only its worktree writable
- Invariant 4 (GO before data exposure) is an honor system with a record. No script can tell which data a run will read.
- The R34 lock pins shared modules (`windows.py`, `weekly_challengers.py` and R21–R33 code). Agents therefore cannot change those files, and the owner only gets a warning. If a future task needs to change one of them, the owner decides, and R34 `verify` will then fail by design.
- Only the R34 and R34-v2 locks carry a `sources` dict. Older locks (R21–R33) record their hashes under other keys, so the guard does not freeze those files.

## 7. Lessons (newest first)

- **2026-12-20 · R34.**
  - Claude and Codex edited the same `r34_*.py` in one checkout on one branch. The files were untracked, so git could not detect the overwrite, and recovery meant replaying Codex's `apply_patch` log plus `ruff format` to get back to the lock hashes. → Invariants 1–3, the hook and `freeze_lock.py`.
  - Codex ran v2 price QA soon after v1 failed. That exposed every IS event offset and made any v3 non-blind. → Invariant 4: GO before any data-exposing step.
  - The design-to-critique loop worked well. The 4-lens critique caught the wrong native stream, COT look-ahead and the era-dependent clock before lock. Keep it for every prereg.
  - Several sessions wrote the process doc at once, and unrelated rows got into a commit. → Changelog fragments, with the integrator as the single writer.
