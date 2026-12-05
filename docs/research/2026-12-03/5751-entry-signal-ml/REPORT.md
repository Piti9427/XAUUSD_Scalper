# 5751 entry signal quality scenarios on Mac

This campaign used Codex model `gpt-6.2-sol` with reasoning effort `high`, as recorded in the Codex session metadata for the research replay and verification.

Keep 5751. Four scenarios tested whether local price action could screen out weak signals. The published parity and 2024–26 swap-aware MTM parity all passed. The January 2024 fit used 300 development candidates and evaluated four policies on the same 172 eligible 2024–26 signal candidates before portfolio admission.

| Scenario | Question | Candidate vetoes in 2024–26 | Base net / hourly MTM DD / trades |
|---|---|---:|---:|
| 5751 | Original execution | 0 | $3,194.21 / $125.30 / 107 |
| S1 rejection | Does a rejection wick flag a fragile signal? | 8 | $2,925.70 / $125.30 / 103 |
| S2 severe loss | Can ML predict a net loss worse than −0.50R? | 0 | $3,194.21 / $125.30 / 107 |
| S3 expected net | Does predicting payoff magnitude improve entry selection? | 0 | $3,194.21 / $125.30 / 107 |
| S4 agreement | Does agreement between loss and net models improve selectivity? | 0 | $3,194.21 / $125.30 / 107 |

S3 ranked highest on the 2018–23 development folds under the registered both-swap score. It was locked before validation.

| Gate | 5751, base swap | Frozen challenger or adaptive WF | Outcome |
|---|---:|---:|---|
| G1, continuous 2024–26 | 25.49 net/DD | 25.49 net/DD | Fail |
| G2, 2011–14 transfer | +$108.69 / 1.50 net/DD | +$108.69 / 1.50 net/DD | Pass |
| G3, adaptive WF 2018–26 | 27.18 net/DD | 27.23 net/DD | Pass |
| G4, family SPA | Four policies, 153 weekly observations | p = 1.0000 | Fail |

Stress swap gives the same pass/fail pattern. Continuous net/DD tied 5751 at 22.81. Transfer tied at +$11.32 and 0.12 net/DD. Walk-forward improved from 19.28 to 19.50. SPA p = 1.0000. Under base swap the whole adaptive walk-forward gain came from 2021, where three fewer trades improved net by $6.39. The frozen January 2024 models did not veto any 2024–26 candidate, showing no out-of-period action at the registered thresholds.

S1 directly vetoed three executed winners and two losers, including a baseline trade worth +$270.16. The changed position occupancy also replaced one baseline winner and admitted two new winners. Net effect was −$268.51. Full accounting is in [scenario trade deltas](results/scenario_trade_deltas.csv). The reused validation periods and modeled broker costs keep this work exploratory and `COST_INCONCLUSIVE`.

The full gated replay was repeated in a separate directory with byte-identical result files. From the Mac repo root:

```bash
bash logs/trade-journal/research/5751-entry-signal-ml-20261203/scripts/run_mac.sh "$PWD/runs/5751-entry-signal-ml-20261203"
```

[Preregistration](PREREGISTRATION.md) · [Gates](results/gates.csv) · [Frozen selection](results/frozen_selection.json) · [SPA](results/spa.json)
