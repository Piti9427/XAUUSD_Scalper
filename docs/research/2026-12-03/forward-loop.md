# Forward champion–challenger loop for 5751, cycle 0 (registration only)

Preregistered on the Mac (SHA-256 `acebb634…64ac`, 2026-12-03 13:46 ICT).
- **Champion:** 5751.
- **Frozen challengers:** S3, T24, ridge-state-2h and quantile-8h. Each is paired with the champion on its own engine.
- **Forward window:** T0 = 2026-12-07 00:00 UTC. The verdict is fixed at 52 weeks (DUE 2027-12-06) and is computed only once the data reaches 2027-12-20.

**Cycle 0 checks.**
- Parity matched all 12 arm and swap targets.
- The two champion engines agreed on 13 windows under both swaps.
- The legacy 5751, 38c4 and ff17 values reproduced.
- A rerun matched byte for byte.
- The mechanics smoke test passed 9 of 9 checks.

**Status:** `NO_FORWARD_DATA`. The registered data ends on 2026-11-24, before T0.

**Design diagnostic.** Each challenger differs from 5751 on only 0.25–0.83 trades a year. At 52 weeks the verdict will almost certainly be `INSUFFICIENT_DIFFERENCE`, and that does not confirm that 5751 is better.

**Before cycle 1 the owner must:**
- approve a data refresh;
- name a single data source. The source of the loss-reduce series is ยังไม่ยืนยัน.

**Pending:** the independent review and the Thai REPORT.md.

[Preregistration, NOTES and scripts](../../../logs/trade-journal/research/forward-loop-20261203/PREREGISTRATION.md)
