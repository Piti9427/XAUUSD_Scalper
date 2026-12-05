# 5751 admission cohort ML

Codex model `gpt-6.2-sol`, reasoning effort `high`, verified in the Mac session metadata.

Keep 5751. Training only on previously admitted paths produced more vetoes, but it excluded two profitable positions directly and added two losing positions as the portfolio path changed. The all-path control ranked first in development. All three variants used the same frozen Ridge features, target, and threshold.

The January 2024 fit had 300 eligible paths. Of these, 186 were admitted in annual 5751 base-swap replay. Mean untrimmed net was +0.140R for admitted paths versus +0.084R for the other 114. A loss worse than −0.50R occurred in 42.47% vs 44.74%. This is a descriptive comparison of the development cohorts.

| Training population | Development score, min net/DD across costs | 2024–26 candidate vetoes | Base net / MTM DD / executed trades | Stress net / MTM DD |
|---|---:|---:|---:|---:|
| 5751 | −0.401 | 0 | $3,194.21 / $125.30 / 107 | $3,014.45 / $132.14 |
| C1 all paths | −0.137 | 0 | $3,194.21 / $125.30 / 107 | $3,014.45 / $132.14 |
| C2 admitted only | −0.895 | 3 | $3,099.68 / $125.45 / 105 | $2,928.86 / $149.60 |
| C3 weighted | −0.290 | 0 | $3,194.21 / $125.30 / 107 | $3,014.45 / $132.14 |

C2 cut base-swap net by $94.53. Its three candidate vetoes directly excluded two executed winners totaling $58.92. After those vetoes the portfolio also lost access to one other winner and one loser and admitted two new losers. The full paired accounting is in [scenario trade deltas](results/scenario_trade_deltas.csv).

| Gate | C1 vs 5751, base swap | Outcome for both costs |
|---|---|---|
| G1, continuous 2024–26 | 25.49 vs 25.49 net/DD | Fail |
| G2, yearly 2011–14 | Both +$108.69 and 1.50 net/DD | Pass |
| G3, adaptive WF 2018–26 | 27.23 vs 27.18 net/DD | Pass |
| G4, family Hansen SPA | p = 1.0000, both risk-matched and unscaled | Fail |

C1 reproduces the previous expected-net policy on both validation windows. The base-swap adaptive walk-forward gain remains attributable to 2021. The two new training treatments do not justify a live change, and the frozen forward campaign is unchanged. The study is exploratory with reused evaluation history and modeled costs, so its status remains `COST_INCONCLUSIVE`.

All four required parity results passed before replay. A fresh Mac run reproduced the generated result files byte-for-byte.

```bash
bash logs/trade-journal/research/5751-admission-cohort-ml-20261204/scripts/run_mac.sh "$PWD/runs/5751-admission-cohort-ml-20261204"
```

[Preregistration](PREREGISTRATION.md) · [Cohort diagnostics](results/cohort_stats.csv) · [Decision lock](results/frozen_selection.json) · [Gates](results/gates.csv)
