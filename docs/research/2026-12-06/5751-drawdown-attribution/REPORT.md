# 5751 development drawdown attribution

6 Dec 2026 ICT · Mac research · Codex `gpt-6.2-sol`, reasoning effort `high`

Across purged 2015–23 folds, damage already booked into the closed balance accounted for 85.2% of summed annual maximum drawdowns with base swap and 87.7% with stress swap. This is peak-to-trough net realized P&L, not gross stopped-out P&L. Drawdown was spread across several trades. No individual trade accounted for more than half of gross adverse contributions in any fold under either cost assumption.

| Annual maximum drawdown decomposition | Base swap | Stress swap |
|---|---:|---:|
| Baseline fills across nine purged folds | 200 | 197 |
| Sum of annual hourly MTM maximum drawdowns | $554.87 | $671.68 |
| Closed-balance deterioration | $472.84 (85.2%) | $588.89 (87.7%) |
| Floating P&L deterioration | $82.04 (14.8%) | $82.79 (12.3%) |
| Positive floating P&L at the starting peaks | $68.85 | $74.58 |
| Years where floating deterioration accounts for over half | 1/9 (2018) | 0/9 |
| Years where peak and trough share an open trade | 0/9 | 0/9 |

In 2023, the largest annual drawdown in both views, the closed balance fell by $100.85 of $113.12 with base swap and by $143.16 of $150.45 with stress swap. There were 15 and 19 adverse trade contributions, respectively. The best next research question is whether information available before entry can identify clusters of weak setups while preserving winners. The decomposition cannot establish that any of those historical losses were predictable. It also does not establish that earlier trade exits would have failed. A strategy experiment would still be required to measure earlier exits and execution-path changes.

The existing forward challenger design records 0.25–0.83 differing trades per year in historical replay and requires at least seven differing settled trades before a 52-week verdict. The registered experiment therefore anticipates insufficient observations to compare those specific arms. [Forward design](../../../../logs/trade-journal/research/forward-loop-v3-20261204/PREREGISTRATION.md)

Parity reproduced +$3,194.21, $125.30 hourly MTM drawdown and 107 fills, plus the three published windows. The diagnostic matched the engine and archived 5751 results in all 18 cells. Four focused fixtures passed, including terminal-slot settlement, and the verified outputs matched the initial outputs byte for byte. The first synthetic terminal fixture incorrectly credited a trade closing after the sample. Correcting terminal handling changed neither CSV. The two swap views overlap, annual maxima are descriptive, and sums across folds are not portfolio drawdowns. Modeled swap settles at close and marks use the engine's existing spread approximation. No candidate was ranked and no G1–G4 evaluation was performed. Keep 5751 for live.

```bash
source logs/trade-journal/mac-research/c22_env.sh
round="$C22_RESEARCH/5751-drawdown-attribution-20261206"
python "$round/scripts/test_attribute.py"
C22_DATA=main python "$round/scripts/attribute.py" \
  "$PWD/runs/5751-drawdown-attribution-rerun" \
  "$PWD/runs/5751-ict-opposite-veto-20261206/development.csv"
```

[Preregistration](PREREGISTRATION.md) · [Annual episodes](results/episodes.csv) · [Per-trade reconstruction](../../../../runs/5751-drawdown-attribution-20261206-verified/trade_contributions.csv)
