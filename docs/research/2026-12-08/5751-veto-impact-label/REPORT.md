# 5751 account-impact labels for entry vetoes

2026-12-08 ICT · Mac only · Codex `gpt-6.2-sol`, reasoning effort `high`

**Keep native 5751.** Learning the estimated incremental account value of keeping an entry improved the development forecast slightly over learning that trade's standalone return. Both frozen models dropped the same winner in 2024–26. The challenger passed one of four gates under each modeled swap view.

| Gate | Base swap, 5751 → challenger | Stress swap, 5751 → challenger |
|---|---|---|
| G1 continuous 2024–26 | +$3,194.21 / $125.30 DD / 107 trades → +$3,154.43 / $125.45 DD / 106 trades. Net/DD 25.49 → 25.14. Fail. | +$3,014.45 / $132.14 DD / 107 trades → +$2,977.34 / $149.60 DD / 106 trades. Net/DD 22.81 → 19.90. Fail. |
| G2 yearly 2011–14 | +$108.69 / 1.50 net/DD for both. Pass by equality. | +$11.32 / 0.12 net/DD for both. Pass by equality. |
| G3 adaptive 2018–26 | Net/DD 27.18 → 26.79. Fail. | Net/DD 19.28 → 18.98. Fail. |
| G4 family Hansen SPA | p=1.0000, risk-matched and unscaled. Fail. | p=1.0000, risk-matched and unscaled. Fail. |

Single-entry development counterfactuals changed at least one other execution in 69 of 190 5751 replays. The estimated value of the targeted trade reversed sign in 22 of 190. This validates the motivation for accounting for replacement trades. It does not establish that the six price features can predict those replacements. The January 2024 fit used 171 feature-complete samples. On 110 matched out-of-fold observations, mean absolute error versus the account-impact outcome moved from 0.988R to 0.972R. The challenger outperformed the matched model on worst-swap development net/DD (−0.7055 vs −0.9287), behind native 5751 (−0.4012). The adaptive policy tried the challenger only in 2020 and locked 5751 from January 2024.

The sole difference in 2024–26 was the removal of a winner worth $39.79 at base swap and $37.10 at stress swap. No replacement entered. Both 2011–14 transfer paths stayed identical to native 5751. Joint vetoes can have effects unlike one-entry counterfactuals, and the training label reflects the subsequent purged annual account path. The history is reused and the broker costs are unverified. Status `COST_INCONCLUSIVE`. Both parity checks passed, the three label fixtures passed, every label and trade delta reconciled, and the complete replay reproduced byte for byte. No changes to live or the registered forward study.

```bash
source logs/trade-journal/mac-research/c22_env.sh
round="$C22_RESEARCH/5751-veto-impact-label-20261208"
out="$PWD/runs/5751-veto-impact-label-rerun"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python "$round/scripts/test_impact.py"
C22_DATA=main python "$round/scripts/impact.py" "$out"
C22_DATA=hold python "$round/scripts/impact.py" "$out"
python "$round/scripts/summarize.py" "$out"
```

[Preregistration](PREREGISTRATION.md) · [Gate calculations](results/gates.csv) · [Frozen fit](results/frozen_selection.json) · [Trade audit](results/trade_summary.csv) · [Development label audit](../../../../runs/5751-veto-impact-label-20261208/label_audit.csv)
