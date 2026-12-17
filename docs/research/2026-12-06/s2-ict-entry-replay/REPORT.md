# S2 ICT entry replay on XAUUSD

2026-12-06 ICT · Mac only · Codex `gpt-6.2-sol`, reasoning effort `high`

**Decision: retain Silver Bullet as a research observation. No S2 candidate advances to portfolio testing from this comparison.** Silver Bullet narrowed the loss relative to the unfiltered FVG CE entry in both periods and cost scenarios. It still had negative net R in the independent 2018–19 executable check.

| Period / cost | FVG CE control, fills / net R | Locked Silver Bullet, fills / net R |
|---|---:|---:|
| 2015–17 development / base | 541 / −186.90R | 65 / −14.89R |
| 2015–17 development / stress | 523 / −259.36R | 65 / −21.70R |
| 2018–19 check / base | 375 / −122.07R | 52 / −4.63R |
| 2018–19 check / stress | 357 / −158.39R | 47 / −11.85R |

All nine configurations were negative in development under both costs. Under the registered overlap-preserving score, Silver Bullet ranked first among challengers, then OTE and full-containment Unicorn. The development score uses the same unfiltered setup count for every arm, so the opportunity loss from filtering is accounted for. Only Silver Bullet and the CE control were executed in the 2018–19 check.

The result was also less negative per filled trade. Silver averaged **−0.089R** at base and **−0.252R** under stress, compared with **−0.326R** and **−0.444R** for CE control. The base win rate increased from 25.6% to 32.7%. Silver hit stop on 32 of 52 base fills, hit target on 17 and timed out on three. Seven base and six stress Silver paths crossed a missing-minute interval while open. Results breakdown by year and direction is descriptive and was not used to revise the policy.

## Interpretation

The time filter retained fewer trades and improved average net per fill, yet the remaining opportunities did not clear zero under either cost model. The positive check result for 2019 BUY alone did not repeat in 2018 or across both sides, so it is not a selection rule. The named Silver Bullet arm is the registered M5 FVG reversal setup at those windows and is not intended to reproduce all variants described in the source.

This check used overlapping independent order paths with executable Bid/Ask approximations and both modeled swap schedules. Fees were not included because historical commission data were not verified. R totals describe the sum of independent paths and cannot be read as account returns or drawdown. The S2 portfolio replay still requires D1–D8 and synced VO-41–46 sources. Keep the live rules and frozen forward challengers unchanged.

## Verification and reproduction

Published and swap-aware 5751 baseline parity passed on Mac. Six synthetic checks passed, the chosen rule and implementation hash were written before the 2018–19 check, and a fresh run reproduced every result file byte-for-byte.

```bash
source logs/trade-journal/mac-research/c22_env.sh
campaign="$C22_RESEARCH/s2-ict-entry-replay-20261206"
out="$PWD/runs/s2-ict-entry-replay-20261206-verified"
python "$campaign/scripts/test_entry_replay.py"
python "$campaign/scripts/entry_replay.py" develop "$out"
python "$campaign/scripts/entry_replay.py" check "$out"
```

[Registered order and scoring rules](PREREGISTRATION.md) · [Development table](results/develop_summary.csv) · [Locked rule](results/locked_selection.json) · [Check table](results/check_summary.csv) · [Decision](results/decision.json)
