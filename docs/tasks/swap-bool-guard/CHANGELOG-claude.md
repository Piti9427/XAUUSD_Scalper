# swap-bool-guard

| Time (ICT) | Change | Verification and scope |
| --- | --- | --- |
| 2026-12-23 11:49 | `validate_evidence` now refuses an unreadable live `swap_long`/`swap_short` even when Python equality matches the stored rate (`False == 0.0`, `True == 1.0`). A stored policy or draft with a non-numeric swap rate is refused too. Numeric swap drift remains a warning. | New validator, review-flow and entry-cycle tests failed before the fix and pass after it. No evidence that a broker ever supplied such a value. Source only: no release, deploy, review renewal or VM change. Takes effect only in a new owner-approved release. |

Follows [the Codex proposal](../fix-red-tests/PROPOSAL-codex.md).
