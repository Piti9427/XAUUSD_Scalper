# Weekly Harvest R34 v2 · recorded gold session restarts

20 December 2026 ICT · Mac only · 2015–2020 in sample (IS). The [v2 receipt](../../../../runs/weekly-harvest-r34-20261220-v2/lock.json) binds this text, the implementation, tests and the unchanged parent. The owner requested investigation, a separate registration and lock, then IS only after each prerequisite passes.

## Scope and prior evidence

[Original registration including A1](../weekly-harvest-r34/PREREGISTER.md) and [original failure](../weekly-harvest-r34/LOCK.md) remain intact. The parent lock SHA-256 is `84e35e285b5f653ce5dacabcf4218a56b8eeb59f67e0e5b19168d845a57b60ed`. Its terminal NO_RESULT applies to v1. V2 changes only the structural restart check in A1.3 and the handling of evidence in a separate directory. It inherits all other rules, controls, prior-knowledge disclosures, sources, costs, grid, seeds and stop conditions.

The v1 restart check expected an M1 observation at 18:00 ET every day. It missed 814 of 821 observed weekday restarts in 2015–18. The 2019–20 check matched all 409. Before v2 registration we inspected IS timestamps, zipped provider gap reports, Sunday opens, the earlier lock and code, column names, prior published counts and synthetic tests. We knew the structural results below when selecting this check. No v2 price alignment, event-return diagnostic, gate, economic replay or external-to-native join was performed before sealing. This timestamp diagnosis uses the same sample and cannot serve as an independent edge test.

## Source diagnosis

The [HistData FAQ](https://www.histdata.com/f-a-q/) describes M1 bid bars and gap reports. Its general fixed-EST convention is insufficient to reproduce the observed restart hours across both eras. The clock evidence here is file-specific.

Each pinned `x2015.zip` through `x2018.zip` includes a CSV and a same-stem HistData status TXT. For example the 2016-01-04 report brackets the break at raw 16:59:58 and 18:01:00. Floored to minutes, those are adjacent M1 labels in the original CSV. All 6,446 reported endpoint pairs match that way, including intraday gaps. Use the two recorded timestamps directly. The displayed gap length can disagree with their difference.

| Year | Report pairs checked | Daily breaks with report / observed | Reported next observation at 18:01 | At 18:00 |
|---|---:|---:|---:|---:|
| 2015 | 4,221 | 201/206 | 201 | 0 |
| 2016 | 952 | 200/206 | 199 | 1 |
| 2017 | 537 | 199/205 | 199 | 0 |
| 2018 | 736 | 198/204 | 192 | 6 |

Of the 814 v1 misses, 691 have a recorded 18:01:00 endpoint and 100 have 18:01:01. The remaining 23 starts at 18:01 have only minute evidence. Their preceding M1 stamps are between 12:59 and 14:47. All 23 remain in the denominator. An isolated early resumption occurred at 18:00:20 on 2016-02-10. Sunday opens moved from 18:01 on 2018-12-02 and 2018-12-09 to 18:00 on 2018-12-16, 23 and 30. Six consecutive observed weekday restarts from 2018-12-17 through 2018-12-27 have 18:00:06–08 endpoints.

The missing 18:00 observation was already absent in the source feed. The loader neither introduces a one-minute delay nor needs a one-minute correction. Which upstream venue, filtering rule or quoting policy caused that absence remains unconfirmed. The break identifies the first observed minute, not the time at which trading legally or technically became possible.

## Replacement for A1.3 structural check only

1. Verify the original lock against the pinned digest and rebuild its manifest. Project timestamps from the same six IS files. Reproduce all v1 annual offsets and use the same break population. Select the longest same-tape-date pause with ≥30 missing minutes and a restart at or after 20:00 tape time on Monday through Thursday. Keep the earliest in a tie.
2. Predict the recorded first M1 label at **18:01 New York time before 2018-12-16 and 18:00 from that date**. The date reflects the first Sunday of the persistent change. Keep the 2016 outlier as a miss. Use the original era-specific ET-to-tape mapping. No shifting, backfilling, discarding or retiming of market bars, decisions or announcements.
3. Require ≥90% exact hits each year and separately for both US/UK DST-mismatch and ordinary days in that year. Empty groups fail. A one-minute miss counts as a miss. For each legacy ZIP every reported pair must bracket adjacent M1 labels and ≥90% of selected breaks must have matching reports. Missing reports count against coverage. The later two CSVs lack this sidecar.
4. The observed exact counts before lock were 206/206, 205/206, 205/205, 204/204, 204/204, 205/205. All 83 mismatch breaks matched. Freeze every annual result and the complete timestamp-index digest. Recheck that digest against the actual loaded tape before reading releases.

## Unchanged order of later checks

- Only after the separate write-once v2 lock verifies and the structural check passes, call the frozen A1.3 price QA on every scheduled FOMC statement, NFP and CPI. Each of four era × DST strata must reach 80% within ±2 minutes of the absolute one-minute peak in ±10 minutes. Fewer than three observations requires all hits. Missing peaks count as misses. The ±90-minute histogram is diagnostic. Any failed stratum ends **both tracks** at NO_RESULT. No alternative offset, release subset or threshold search.
- On success require R33 fill parity and the original archived native control. Run the frozen IS gates and FMS through the same driver functions. Only G5, P1, P2 and their registered union are eligible on Track A. G1–G4 are diagnostics. Track B retains the 144 configurations, both swap-inclusive costs, K0, both K1 populations, S1, E1 and conditional Joint with ten placebos. No changes to risk, sizing or execution. Keep `COST_INCONCLUSIVE` and `DEPLOYMENT_BLOCKED`.
- Store the alignment evidence before subsequent work. Abort on drift, invalid inputs or any failed prerequisite. Preserve failed evidence and never relock or overwrite an existing evaluation. A successful candidate triggers an owner stop. No reserved window, live, Demo, VM or box action follows.

[Clock source](../../../../scripts/research/loop_tune/r34v2_clock.py) · [Driver](../../../../scripts/research/loop_tune/r34v2_run.py)
