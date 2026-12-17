# XAUUSD ICT signal coverage for C22 S2

2026-12-06 ICT · Mac only · Codex `gpt-6.2-sol`, reasoning effort `high`

The point-in-time audit found **1,469 Sweep → MSS → Displacement → FVG candidates** on 349,428 complete M5 bars in 2015–19. These are development signal counts. The audit did not select a candidate strategy or simulate order fills, profit, drawdown, or the combined portfolio.

| Condition on the same starting cohort | Candidates | UTC months with a signal |
|---|---:|---:|
| All qualifying setups | 1,469 | 60 |
| H4 bias | 673 | 60 |
| London or NY Killzone | 545 | 60 |
| H4 bias and Killzone | 275 | 59 |
| Silver Bullet, all three windows | 199 | 60 |
| Unicorn proxy, any positive overlap | 759 | 60 |
| Unicorn proxy, full FVG containment | 202 | 58 |
| Unicorn proxy, FVG CE inside overlap | 477 | 60 |
| FVG CE in the defined OTE band | 192 | 58 |
| CE in the directional half of the prior range | 697 | 60 |
| At least 2R of geometric room to prior-day extreme | 1,057 | 60 |
| Later inversion close within 12 M5 bars | 684 | 60 |

The funnel observed 9,778 qualifying sweeps, 3,813 first MSS breaks and 1,848 qualifying displacement bars. The Silver Bullet counts were 80 at 03:00 NY, 67 at 10:00 NY and 52 at 14:00 NY. The fact that the H4-plus-Killzone rule retained 18.7% of the starting cohort describes selectivity. Neither it nor Unicorn establishes economic value from these counts.

## Portfolio experiments to carry forward

1. Use the FVG setup as a matched control and hold fill, expiry, stop and target rules fixed for the H4 Bias × Killzone comparison. Add Silver Bullet as a separately registered time-window arm.
2. Compare ordinary FVG, partial Unicorn overlap, and full containment with the same order mechanics. Test OTE as one additional gate using the same CE entry. Keep prior range position and DOL as distinct features so their contributions can be attributed.
3. Replay IFVG as a separate entry strategy that can place an order only after the inversion close. Any retest, quote and cost evidence must come from the eventual executable replay.
4. Lock S2 portfolio decisions D1–D8 and sync the VO-41–46 research inputs before the combined economic replay. Verify parity with S2 disabled and measure the seven S2 gates under the registered cost assumptions.

The required 5751 baseline parity passed. Four synthetic checks passed and the pre-2018 prefix was invariant for 878 candidates. An independent run reproduced the event CSV, summary and manifest byte-for-byte. This is a feasibility result only. The live bot and locked 5751 forward challengers were outside the audit.

From the Mac repo root:

```bash
source logs/trade-journal/mac-research/c22_env.sh
round="$C22_RESEARCH/s2-ict-signal-audit-20261206"
python "$round/scripts/test_coverage.py"
python "$round/scripts/coverage_scan.py" "$C22_RESEARCH/f2f3-validate-20261124/m1.pkl" runs/s2-ict-signal-audit-20261206
```

[Preregistered definitions](PREREGISTRATION.md) · [Coverage by scenario and year](results/coverage.csv) · [Input manifest](results/manifest.json)
