# Weekly Harvest R34 · lock record

**LOCKED · NO_RESULT** on 20 December 2026 at 10:24:18 ICT. The per-year timestamp requirement in [A1.3](PREREGISTER.md#a13-clock) stopped the study before price alignment. No R34 economic inference is available. A successful integrity check preserves this stop.

| Artifact | SHA-256 |
|---|---|
| [Preregistration and implementation record](PREREGISTER.md) | `1d2cf6eaf870cc916498ec6c4785532a8adacf84127a0095ace4779b7313816f` |
| [Local lock](../../../../runs/weekly-harvest-r34-20261220/lock.json) | `84e35e285b5f653ce5dacabcf4218a56b8eeb59f67e0e5b19168d845a57b60ed` |

## Timestamp evidence

The pre-lock review identified 17:00 ET as the start of the daily break. We checked the mapped **18:00 ET restart** against the first observed post-break M1 open. Each year needs ≥90% exactly on the predicted minute.

| Tape year | Breaks | Exact | One minute late | Exact share | A1.3 |
|---|---:|---:|---:|---:|---|
| 2015 | 206 | 0 | 206 | 0.00% | Fail |
| 2016 | 206 | 1 | 205 | 0.49% | Fail |
| 2017 | 205 | 0 | 205 | 0.00% | Fail |
| 2018 | 204 | 6 | 198 | 2.94% | Fail |
| 2019 | 204 | 204 | 0 | 100.00% | Pass |
| 2020 | 205 | 205 | 0 | 100.00% | Pass |

The check projected only timestamps from the six IS M1 sources, matched 2,118,138 distinct minutes and counted 120 duplicates. The independent raw timestamp review also found 18:01 as the dominant restart label for 2015–18. These observations cannot distinguish a missing first quote from a timestamp convention. They provide no basis to move event times by one minute. No tolerance was introduced.

The lock hashes named IS inputs, including seven external files, and the R29 v2 native and R31 Joint commitments. It validates the cost snapshot and prior R33 lock. Reading bytes for hashes does not require decoding prices or event records. No release was joined to gold, no native ledger was rebuilt, and no OOS or holdout data was opened. The R33 fill anchor and downstream economic checks were never reached on real data.

## Reproduce the verification

From the Mac repository root with the existing research environment, run the following commands.

```sh
logs/trade-journal/.venv-research/bin/python -m scripts.research.loop_tune.r34_run verify
logs/trade-journal/.venv-research/bin/python -m unittest discover -s tests -p 'test_r34*.py'
logs/trade-journal/.venv-research/bin/python -m unittest discover -s tests -p 'test_r33_research.py' -k Grid -k Pricer -k Book -k JointContract
ruff check scripts/research/loop_tune/r34_*.py tests/test_r34*.py
```

Verification rebuilds the canonical manifest and compares it byte for byte. Exit code 0 from `verify` establishes integrity. The evaluation entry point returns code 2 for this lock before loading the OHLC tape or event calendar. There is no override, seed switch or retry path. The local lock is gitignored. Retain the file alongside its recorded digest.

The synthetic suite passed 48 R34 tests and 17 R33 regressions. It exercises the full 144-configuration grid, 1,000 sign draws and 1,000 date draws, 9,999 shared shuffle draws on fixtures, and all 2,592 Joint cells on a synthetic account. It tests publication lags, strict cutoffs, controls and union eligibility, re-admission, swap, late paths, future perturbations, invalid injection and tamper detection. No real-data test class or full repository suite ran.

## Implementation

- [Registration](../../../../scripts/research/loop_tune/r34_lock.py) and [driver](../../../../scripts/research/loop_tune/r34_run.py)
- [Clock, calendars and shared placebos](../../../../scripts/research/loop_tune/r34_events.py)
- [Publication timing](../../../../scripts/research/loop_tune/r34_series.py) and [counterfactual 5751 gates](../../../../scripts/research/loop_tune/r34_gates.py)
- [FOMC-surprise sleeve](../../../../scripts/research/loop_tune/r34_fms.py) and [Joint diagnostic](../../../../scripts/research/loop_tune/r34_joint.py)

Any future clock proposal must preserve this failure, disclose the observed offsets and use a separate preregistration and lock. No promotion, forward shadow, Demo change or deployment follows. [Verdict](../../../reviews/2026-12-20-weekly-harvest-r34-verdict.md)
