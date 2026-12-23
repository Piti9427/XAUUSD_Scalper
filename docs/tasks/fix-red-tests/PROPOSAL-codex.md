# Reject boolean swap rates at the Demo cost gate

**Proposal only.** No runtime change or deployment.

With the synthetic v2 policy from `tests/demo/test_c22_cost_diagnostics.py`, replace only the broker's `swap_short` value with `False`. The stored rate is `0.0`. On Python 3.10, `swap_observation` reported `UNREADABLE` while `validate_policy` returned `attested_demo_assumptions`. This establishes a validator inconsistency. There is no evidence here that a broker supplied such a value or that an order was sent.

In `scripts/demo_runtime/costs.py`, `validate_evidence` rejects booleans in `_readable_swap` but then falls through to ordinary equality. Python compares `False == 0.0` and `True == 1.0` as equal.

For a separately approved release, reject unreadable live swap fields regardless of equality. Preserve the existing numeric drift warning. Cover both fields, both boolean aliases, missing and nonfinite values, finite numeric zero, and finite drift. Require `cost_spec_mismatch` and zero broker checks or sends on invalid input. Confirm the active manager still reconciles. Retain source pins, require a new release and review, and follow the owner-approved Demo rollout and rollback process.
