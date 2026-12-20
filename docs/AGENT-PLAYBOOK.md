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
  9. Codex runs `finish_task.sh`. Claude reviews the PR. The owner merges into `develop`.
- **Quick fix / ops tooling / refactor (the usual case):** Claude writes a 5-line brief, Codex implements on `codex/<task>` and opens the PR, Claude reviews it, the owner merges. Skip prereg and locks.
- **Spike / exploration:** one agent works alone on its own branch (or a worktree if the other agent needs the folder at the same time). Nothing gets locked, and nothing counts as evidence. Throw it away or promote it into a full round.
- **Pair debugging:** one agent builds the reproduction and a failing test, and the other proposes the fix. This stops "fixed" claims that nobody can reproduce.
- **Parallel independent pieces:** one branch per piece, run one after another in the folder (or one in a worktree), one claim glob per piece, so the PRs never conflict.
- **Second opinion only:** the other agent reviews the PR on GitHub and edits nothing.

Cross-check principle (default, not mandatory): **whoever wrote something should not be its only verifier.** Spec tests from the designer, and a numbers check from the implementer, are the cheapest pairings.

## 3. The task loop (branch → PR → review → merge)

```text
Claude: brief (+ spec tests) ─┐
                              ▼
Codex: start_task.sh codex <task> → implement, test, commit → finish_task.sh (push + PR → develop)
                              ▼
CI: CI Checks + Agent Guard   ▼
Claude: review the PR (no checkout needed) → findings as PR comments
                              ▼
Codex: fix on the same branch (start_task.sh again resumes it) → finish_task.sh
                              ▼
Owner: merge into develop ……… later: merge develop into main = release
```

**Brief (Claude → Codex), five lines, pasted into Codex in the main folder:**
1. task id and goal
2. "run `scripts/agents/start_task.sh codex <task>` (ask for escalated permission: it writes .git and fetches), then `python3 scripts/agents/claims.py whereami`"
3. where the spec lives (a file on `develop`, or the brief itself)
4. which gates are open and which need the owner's GO
5. the next step and what done looks like, ending with "finish with `scripts/agents/finish_task.sh`"

**Claude's review before the merge:**
- `gh pr diff <n>` and `gh pr checks <n>`
- `python3 scripts/agents/claims.py audit <branch> --base origin/develop`
- run the PR's tests from a throwaway detached worktree if needed (`git worktree add --detach <scratch-dir> origin/<branch>`, then `git worktree remove` it), never in the folder Codex holds
- post the verdict with `gh pr review <n> --comment` (one GitHub account, so "approve" is not available), listing blocking findings first
- tell the owner: merge, or wait for fixes

**Shared task state** lives in `.git/agent-tasks/<task>.md` (`claims.py task <task>` prints the path). Keep it short: goal, pattern, gates, next step, blockers. Record the owner's data-exposure GO only with `claims.py go`.

Before an edit: `claims.py whereami`, `git status`, and `claims.py check <agent> <paths>`. If the task has a lock, run its `verify`.

## 4. Ending a task

1. Put changelog rows in `docs/tasks/<task>/CHANGELOG-<agent>.md` (ICT time from a clock) and lessons in `docs/tasks/<task>/LESSONS-<agent>.md` on the task branch. Zero lessons is fine.
2. Run `finish_task.sh`. The folder goes back to `develop`, and the baton is free.
3. Once the PR is merged, the integrator folds the changelog into `docs/C22-OPERATIONS-PROCESS.md` and the lessons into §7. It works on `integrator/<task>` (`start_task.sh integrator <task>`) and sends its own PR. The owner may delete merged branches.
4. Release: when the owner decides, the owner opens a PR from `develop` into `main` and merges it.

## 5. Adapting this playbook

- Agents propose playbook changes in their `LESSONS-<agent>.md`. The integrator folds them in and cites the task. This file belongs to the integrator, so a proposal never conflicts.
- A lesson that repeats **≥2 times** can be proposed as a new invariant. The owner approves it, and then it moves into AGENTS.md and, where possible, the hook.
- An invariant that only adds friction, with no incident behind it, can be proposed for removal. That also needs the owner.

## 6. Known gaps (be honest about them)

- The guard checks commits and pushes. It does not stop an agent from *editing* files while another agent holds the folder, which is the exact R34 failure. `whereami` at the start of every turn and the baton habit cover this. A write-time hook (`PreToolUse` in Claude and Codex) would be stronger, but it needs owner approval.
- Both agents use the owner's GitHub account, so a PR review can only be a comment, and GitHub cannot require approval from "the other agent". The owner's merge is the gate.
- `pull_request` CI runs the workflow file from the PR itself, so a PR could edit a workflow. `Agent Guard` loads the guard script from the base branch, and it flags any change to `.github/**` because those files belong to the integrator. `pull_request_target` would pin the workflow file too, but GitHub restricts it on public repositories by default, and turning it on is a security setting only the owner can change.
- Invariant 4 (GO before data exposure) is an honor system with a record. No script can tell which data a run will read.
- The R34 lock pins shared modules (`windows.py`, `weekly_challengers.py` and R21–R33 code). Agents therefore cannot change those files, and the owner only gets a warning. If a future task needs to change one of them, the owner decides, and R34 `verify` will then fail by design.
- Only the R34 and R34-v2 locks carry a `sources` dict. Older locks (R21–R33) record their hashes under other keys, so the guard does not freeze those files.

## 7. Lessons (newest first)

- **2026-12-20 · R34.**
  - Claude and Codex edited the same `r34_*.py` in one checkout on one branch. The files were untracked, so git could not detect the overwrite, and recovery meant replaying Codex's `apply_patch` log plus `ruff format` to get back to the lock hashes. → Invariants 1–3, the hook and `freeze_lock.py`.
  - Codex ran v2 price QA soon after v1 failed. That exposed every IS event offset and made any v3 non-blind. → Invariant 4: GO before any data-exposing step.
  - The design-to-critique loop worked well. The 4-lens critique caught the wrong native stream, COT look-ahead and the era-dependent clock before lock. Keep it for every prereg.
  - Several sessions wrote the process doc at once, and unrelated rows got into a commit. → Changelog fragments, with the integrator as the single writer.
