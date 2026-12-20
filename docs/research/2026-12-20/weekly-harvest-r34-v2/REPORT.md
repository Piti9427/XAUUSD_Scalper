# Weekly Harvest R34 v2 · clock diagnosis and IS stop

**NO_RESULT at price alignment.** The timestamp check passed. Two of four required price-alignment strata failed. The frozen driver returned exit code 2 before reconstructing a native trade or estimating a strategy return. The original lock and its failed result remain verifiable.

## Why 18:01 appeared

The original assumption equated the scheduled restart with the first recorded M1 open. The feed already had gaps ending at 18:01 before timezone conversion. In the pinned HistData ZIPs, the two second-resolution endpoints of all **6,446** status-report gaps floor to adjacent raw M1 labels. For example, on 2016-01-04 the report records 16:59:58 and 18:01:00. The CSV jumps from 16:59 to 18:01. The [provider documentation](https://www.histdata.com/f-a-q/) describes bid-based bars and gap reports.

Of v1's 814 one-minute misses, 791 have explicit 18:01:00–01 endpoints. Another 23 have the same M1 restart but no matching report pair. The data establish a missing first minute at source. They do not identify the upstream quoting or filtering policy. Sunday restart labels changed on 2018-12-16, followed by six observed weekday restarts at 18:00 through year-end. [Pre-lock evidence and rule](PREREGISTER.md#source-diagnosis).

The revised prediction uses 18:01 ET before that Sunday and 18:00 ET thereafter. Event times, M1 labels, price paths and strategy decisions were left unchanged. Exact timestamp matches were **1,229/1,230** overall and **83/83** on US/UK DST-mismatch days. The 2016-02-10 observation at 18:00:20 remains a miss. Each year and each annual DST subset passed ≥90%. All four annual ZIP coverage checks also passed. These counts were known before registration and establish consistency with the source.

## Frozen price QA

All 191 scheduled events remained in the denominator. A hit requires the strongest absolute consecutive-minute close return in ±10 minutes to occur within ±2 minutes of the mapped release. Each stratum needs ≥80%. Each observed hit count below was independently recounted from the saved per-event offsets.

| Era | US/UK DST | Hits / events | Hit rate | Minimum hits | Result |
|---|---|---:|---:|---:|---|
| 2015–18 | Different | 13/14 | 92.86% | 12 | Pass |
| 2015–18 | Same | 88/114 | 77.19% | 92 | Fail |
| 2019–20 | Different | 4/5 | 80.00% | 4 | Pass |
| 2019–20 | Same | 38/58 | 65.52% | 47 | Fail |

The pooled count was 143/191. A descriptive breakdown from the saved QA receipt gives 36/47 scheduled FOMC, 60/72 NFP and 47/72 CPI. Four windows lacked a valid peak and counted as misses (NFP 2015-04-03 and CPI 2017-04-14, 2020-04-10, 2020-08-12). Even four additional hits would not close the 2019–20 ordinary-day shortfall of nine. There were no exclusions or alternative timing trials.

This test measures concentration of gold moves around scheduled times. A miss alone cannot establish a bad timestamp. Both ordinary-day strata failed, including the later tape with exact daily restarts. The locked rule stops both tracks. No R33 fill parity, 5751 book, gate mask, FMS, Joint, placebo outcome or reserved-window read followed. Future work must disclose exposure to the IS event-time price offsets, retain both locks and separately register any new rule. Costs remain inconclusive and deployment stays blocked.

## Record and verification

The v2 lock was created 2026-12-20 10:58:22 ICT. IS QA ran from 10:58:40 to 10:58:48 ICT. The lock's `READY_FOR_IS` is the pre-run status. The terminal status is recorded separately in `result.json`.

| Artifact | SHA-256 |
|---|---|
| [Parent lock](../../../../runs/weekly-harvest-r34-20261220/lock.json) | `84e35e285b5f653ce5dacabcf4218a56b8eeb59f67e0e5b19168d845a57b60ed` |
| [v2 registration](PREREGISTER.md) | `16bf5fb1cee7424ecced1d8a1f9722549101243290f1d5314b12870c984bb4b8` |
| [v2 lock](../../../../runs/weekly-harvest-r34-20261220-v2/lock.json) | `b3d02434fa7bb7f0a515941927de2531069208caea72685382cc0b816e1acc5e` |
| [Per-event alignment](../../../../runs/weekly-harvest-r34-20261220-v2/evaluation/alignment.json) | `e7bb7215b29828b333d07c719087bec238ee8add16031831292a535a2a069420` |
| [Final receipt](../../../../runs/weekly-harvest-r34-20261220-v2/evaluation/result.json) | `b624bc04983fe44cb3c1fdc5af6bd3badc95a28320b060f66a2d846a7a5cd5e1` |

Use the research interpreter from the Mac repo root. The verification command reconstructs both locks without repeating price QA. The gitignored local receipts are required. No overwrite or second evaluation is supported.

```sh
logs/trade-journal/.venv-research/bin/python -m scripts.research.loop_tune.r34v2_run verify
logs/trade-journal/.venv-research/bin/python -m unittest tests.test_weekly_r34v2_clock tests.test_weekly_r34v2_run
logs/trade-journal/.venv-research/bin/python -m unittest discover -s tests -p 'test_r34*.py'
logs/trade-journal/.venv-research/bin/python -m unittest discover -s tests -p 'test_r33_research.py' -k Grid -k Pricer -k Book -k JointContract
```

The focused checks passed 13 v2, 48 v1 and 17 R33 tests. Broader suites with unrelated historical inputs were outside the IS-only run. No execution, VM, release or Demo changes.
