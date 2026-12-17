# 5751 same-side shadow feedback ML

2026-12-07 ICT · Mac only · Codex `gpt-6.2-sol`, reasoning effort `high`

**Keep native 5751.** Adding the 90-day same-side modeled return of already settled native candidate paths to the entry score lowered development out-of-fold mean absolute error from 1.195R to 1.173R across 197 scored paths. The small prediction gain did not carry through to the trading gates.

| Gate | Base swap, 5751 → challenger | Stress swap, 5751 → challenger |
|---|---|---|
| G1 continuous 2024–26 | +$3,194.21 / $125.30 DD / 107 trades for both, net/DD 25.49, fail | +$3,014.45 / $132.14 DD / 107 trades for both, net/DD 22.81, fail |
| G2 yearly 2011–14 | +$108.69 / 1.50 net/DD → +$52.79 / 0.67, fail | +$11.32 / 0.12 net/DD → −$34.73 / −0.36, fail |
| G3 adaptive 2018–26 | 27.1792 → 27.1084 net/DD, fail | 19.2809 → 19.2792 net/DD, fail |
| G4 family Hansen SPA | p=1.0000, risk-matched and unscaled, fail | p=1.0000, risk-matched and unscaled, fail |

The January 2024 model fit 300 development candidates. Across purged 2018–23 simulation folds the challenger directly vetoed 24 native fills in each cost view, versus 17 for the price-only control. At base swap it directly removed seven winners totaling $83.47 and 14 losers totaling −$84.19. Net was higher than 5751 by $2.57 but hourly MTM drawdown rose from $113.12 to $119.05. Across the same development folds, the respective worst-swap net/DD values were −0.4012 for 5751, −0.1374 for the price-only control and −0.0224 for the challenger. Under the registered rule the adaptive strategy adopted the challenger in 2021 and locked it in January 2024.

In 2024–26 both model arms preserved every native execution under both swaps. In the 2011–14 transfer the challenger directly vetoed two winners totaling $64.18 and two losers totaling −$11.85 at base swap. Four replacement fills left a net difference of −$55.89. Stress swap also lost two directly vetoed winners and finished $46.06 behind its benchmark. These outcomes separate score accuracy from the value of the decisions made at the veto threshold.

Both parity checks passed, the prefix feedback matched the full-input computation, all three timing fixtures passed, and the January 2024 frozen price-only coefficients matched the archived all-path Ridge control exactly. The complete experiment reproduced byte for byte. The validation windows have been reused, the returns of blocked paths are hypothetical, and all reported costs are modeled. Status `COST_INCONCLUSIVE`. No changes to live or the registered forward study.

```bash
source logs/trade-journal/mac-research/c22_env.sh
round="$C22_RESEARCH/5751-shadow-feedback-20261207"
out="$PWD/runs/5751-shadow-feedback-rerun"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python "$round/scripts/test_shadow.py"
C22_DATA=main python "$round/scripts/shadow.py" "$out"
C22_DATA=hold python "$round/scripts/shadow.py" "$out"
python "$round/scripts/summarize.py" "$out"
```

[Preregistration](PREREGISTRATION.md) · [Gate calculations](results/gates.csv) · [Frozen model](results/frozen_selection.json) · [Trade audit](results/trade_summary.csv)
