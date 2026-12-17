# 5751 opposite ICT setup veto

2026-12-06 ICT · Mac only · Codex `gpt-6.2-sol`, reasoning effort `high`

**Keep 5751.** The experiment tested using a recent, valid M5 Sweep → MSS → Displacement → FVG against a planned 5751 entry as a veto. The Silver Bullet and Unicorn variants only used a subset of those events. Position sizing, stops, exits and execution gates came from the same 5751 replay.

In purged 2015–23 development folds, `opp_m5` was the sole policy meeting the preregistered support floor. It directly vetoed three baseline executions under each cost view. The Silver Bullet and Unicorn subsets directly vetoed one and zero, respectively. The worse of the base/stress net/DD ratios was −0.588 for the eligible policy versus −0.609 for 5751. The choice was frozen before scanning the full main window.

| Gate | 5751, base swap | Locked M5 veto / adaptive WF | Outcome |
|---|---|---|---|
| G1, 2024–26 continuous | +$3,194.21 / $125.30 MTM DD / 107 trades | Identical, with no changes to any executed trade | Fail |
| G2, 2011–14 yearly | +$108.69 / 1.50 net/DD | +$92.71 / 1.21 net/DD | Fail |
| G3, 2018–26 adaptive WF | 27.18 net/DD | 27.18 net/DD | Fail |
| G4, family Hansen SPA | Three challengers, 153 weeks | p = 1.0000, risk-matched and unscaled | Fail |

Under stress swap the continuous and adaptive results also tie 5751, SPA p = 1.0000, and the 2011–14 net falls from +$11.32 to −$4.65. All three arms give the same 2024–26 path as 5751 under both costs. In the 2014 base attribution, the locked veto directly removed a +$10.61 winner. The changed account path subsequently admitted losses of $2.93 and $9.62 and displaced a $7.19 loss, for −$15.97 total. Counts are low and the historical coverage is reused, so the result is `COST_INCONCLUSIVE`.

5751 parity passed both the modeled swap-aware series and all published main windows. The two synthetic As-of checks passed. Development-prefix inputs produced the same historical vetoes as the full tape, and an independent replay reproduced all outputs byte-for-byte. The active bot and the frozen 5751 forward challengers were not changed.

```bash
source logs/trade-journal/mac-research/c22_env.sh
round="$C22_RESEARCH/5751-ict-opposite-veto-20261206"
out="$PWD/runs/5751-ict-opposite-veto-20261206"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python "$round/scripts/test_veto.py"
C22_DATA=main python "$round/scripts/veto.py" "$out"
C22_DATA=hold python "$round/scripts/veto.py" "$out"
```

[Preregistration](PREREGISTRATION.md) · [Development lock](results/frozen_selection.json) · [G1–G4](results/gates.csv) · [SPA](results/spa.json)
