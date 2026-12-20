# Weekly Harvest R34 · task book for the next agent

> **CLOSED 2026-12-20 12:29 ICT by the owner: NO_RESULT.** See the [closure note](../../../reviews/2026-12-20-weekly-harvest-r34-closure.md). Tasks T1–T5 below are void. Do not register or run v3 or any R34 follow-up unless the owner opens a new study. This book stays as the reference for the data, code and exposures.

Written 2026-12-20 ICT on the Mac. It hands off the R34 "new data source" study (FOMC surprise, event gates, GVZ, COT and Treasury real yields) to any agent that continues the work. Read it in full before touching anything. Every number here comes from a file named next to it. Nothing below authorizes a reserved read, a deploy, a Demo change or a push.

## 1. Current state

| Item | State | Evidence |
|---|---|---|
| Data acquisition | Done. 2015–2020 only, with SHA-256 provenance | `data/research_cache/r34_external/manifest.tsv` (gitignored) and [DATA_SOURCE_PROPOSAL.md](DATA_SOURCE_PROPOSAL.md) |
| Preregistration | DRAFT + Amendment A1 + implementation record, sealed by v1 | [PREREGISTER.md](PREREGISTER.md), sha256 `1d2cf6ea…7313816f` |
| R34 v1 | **LOCKED · NO_RESULT** at 10:24:18 ICT. The A1.3 restart check failed for 2015–18 (first M1 open at 18:01 ET, not 18:00) | [LOCK.md](LOCK.md), lock sha256 `84e35e28…a57b60ed`, [verdict](../../../reviews/2026-12-20-weekly-harvest-r34-verdict.md) |
| R34 v2 | **LOCKED · NO_RESULT** at price alignment (10:58 ICT). Clock passed 1,229/1,230. Two of four price-QA strata failed: 88/114 and 38/58 | [v2 REPORT](../weekly-harvest-r34-v2/REPORT.md), lock sha256 `b3d02434…6e1acc5e`, [verdict](../../../reviews/2026-12-20-weekly-harvest-r34-v2-verdict.md) |
| R34 v3 | **Code only.** No preregistration file, no lock, no run. `r34v3_run.py` expects `docs/research/2026-12-20/weekly-harvest-r34-v3/PREREGISTER.md`, which does not exist | `scripts/research/loop_tune/r34v3_*.py`, `tests/test_weekly_r34v3_*.py` |
| Economic result | **None.** Native parity, gate masks, FMS P&L, Joint and placebos never ran on real data | v1/v2 receipts |
| Cost status | `COST_INCONCLUSIVE`. Live promotion `BLOCKED` | both locks |
| Study | **CLOSED · NO_RESULT** by the owner, 2026-12-20 12:29 ICT | [closure](../../../reviews/2026-12-20-weekly-harvest-r34-closure.md) |

The outcome so far is that R34 produced no economic inference. A NO_RESULT is a valid, final answer for v1 and v2. Do not reopen either.

## 2. Hard constraints (owner rules, unchanged)

- Mac only. Never access the Oracle VM or the research box. Never place, close or modify orders. Never deploy or change Demo execution.
- Never commit to the owner's working branch and never push. The repo is public.
- Never read, print or commit secrets. Document secret locations and variable names only.
- Do not invent numbers. Write `ยังไม่ยืนยัน` for anything not verified.
- Never relax a gate, add a tolerance, change a seed or rerun an evaluation that already has a receipt. Every lock is write-once.
- Never modify frozen evidence: `runs/weekly-harvest-r3*-*/`, the two R34 locks and the v2 `evaluation/` receipts.
- **Reserved data stays closed.** Never open 2021+ gold minutes, `data/research_cache/*m1*`, `histdata/DAT_ASCII_XAUUSD_M1_2021*`, `hd/x2010–2014` zips, the R22 pickle, `data/XAUUSD_M15.csv`, any external row after 2020-12-31, or any pre-2015 data. Only the owner can authorize a reserved read.
- Never read `mps*_2015_2020.csv`. Those files hold look-ahead surprise factors. The code refuses them, and `tests/test_r34_lock.py` greps for them.
- Downloads need explicit owner approval. FRED and BLS returned 403 to automated clients. Do not bypass bot detection.
- After any research action, add a row to `docs/C22-OPERATIONS-PROCESS.md` with an ICT timestamp taken from a clock (`TZ=Asia/Bangkok date`). The box mirror cannot be synced from the Mac, so write "สำเนา box ยังไม่ได้ซิงก์".

## 3. Environment

```sh
cd /Users/nopparuj/my-agents/XAUUSD_Scalper
PY=logs/trade-journal/.venv-research/bin/python   # pandas 3.0.6, numpy, numba, pyarrow; no pytest
export PYTHONPATH=.
```

Tests use `unittest`. With pandas 3, `pd.to_datetime` returns `datetime64[us]`, so never call `.astype("int64")` on datetimes. Use `.as_unit("ns").asi8`.

## 4. Data rebuild (data is gitignored)

1. Raw files live in `data/research_cache/r34_external/`. `manifest.tsv` lists every URL, fetch time, HTTP code, size and sha256. Verify with `shasum -a 256` against the manifest before use.
2. If raw files are missing, ask the owner before downloading anything again. The sources are the FRBSF USMPD workbook, the monetary-policy-surprises zip, six CFTC disaggregated COT zips (2015–2020), the Fed `fomchistorical2015–2020.htm` pages, Cboe `GVZ_History.csv` and the Treasury real and nominal yield CSVs (2015–2020). BLS release dates came from two independent WebFetch extractions that agree 144/144.
3. Rebuild the derived files:
   ```sh
   $PY -m scripts.research.loop_tune.r34_fomc_calendar   # -> fomc_calendar_2015_2020.csv
   $PY -m scripts.research.loop_tune.r34_ingest          # -> clean/*.csv and ingest_report.json, cut at 2020-12-31
   ```
4. The gold M1 tape comes from `harvest_r29_native._read_minutes` (2015–18 hd zips and 2019–20 histdata CSVs). Its clock: the 2015–18 hd stamps are New York wall time, so the tape equals UTC+1 in US/UK DST-mismatch weeks. The 2019–20 CSVs are true UTC.

## 5. File map

| Path | Role |
|---|---|
| `scripts/research/loop_tune/r34_fomc_calendar.py` | Parses the Fed calendar pages |
| `scripts/research/loop_tune/r34_ingest.py` | Cleans and cuts every external series |
| `scripts/research/loop_tune/r34_events.py` | Event table, per-era tape clock, structural check, alignment QA, event-shuffle placebo |
| `scripts/research/loop_tune/r34_series.py` | Publication lags for GVZ, COT (incl. the 2018–19 shutdown) and Treasury |
| `scripts/research/loop_tune/r34_gates.py` | Track A/V/P counterfactual 5751 gates, controls, A1.7 conditions, shift placebos |
| `scripts/research/loop_tune/r34_fms.py` | Track B FOMC-surprise sleeve (144 configurations, K1/S1/E1) |
| `scripts/research/loop_tune/r34_joint.py` | Joint diagnostic |
| `scripts/research/loop_tune/r34_lock.py`, `r34_run.py` | v1 registration and driver (`verify`, `evaluate`) |
| `scripts/research/loop_tune/r34v2_clock.py`, `r34v2_run.py` | v2 source-gap clock rule and driver |
| `scripts/research/loop_tune/r34v3_*.py` | v3 draft: separate calendar, clock and price prerequisites. Not registered |
| `tests/test_r34_*.py`, `tests/test_weekly_r34v2_*.py`, `tests/test_weekly_r34v3_*.py` | Synthetic tests (48 + 13 + 32) |
| `runs/weekly-harvest-r34-20261220/` | v1 lock (gitignored, keep it) and the pre-registration critique |
| `runs/weekly-harvest-r34-20261220-v2/` | v2 lock and `evaluation/` receipts (gitignored, keep them) |
| `docs/reviews/2026-12-20-weekly-harvest-r34*-verdict.md` | Verdicts |

Reused frozen code: `harvest_r29_native.py` (native 5751 legacy stream, 128 trades, +347.24 Base / +295.27 Stress), `r33_fill.py`, `r33_screen.py`, `r33_signals.py`, `r33_causality.py` and the R21–R31 modules pinned in the v1 lock's `sources`.

## 6. Verification commands (all read-only)

```sh
$PY -m scripts.research.loop_tune.r34_run verify       # expect rc 0, status NO_RESULT, sha 84e35e28…
$PY -m scripts.research.loop_tune.r34v2_run verify     # expect rc 0, lock b3d02434…, structure true
$PY -m unittest discover -s tests -p 'test_r34*.py'    # 48 tests OK (verified 2026-12-20)
$PY -m unittest tests.test_weekly_r34v2_clock tests.test_weekly_r34v2_run \
  tests.test_weekly_r34v3_calendar tests.test_weekly_r34v3_clock \
  tests.test_weekly_r34v3_response tests.test_weekly_r34v3_run   # 45 tests OK (verified 2026-12-20)
ruff check scripts/research/loop_tune/r34*.py tests/test_r34*.py tests/test_weekly_r34*.py
```

`verify` rebuilds each manifest and compares it byte for byte. It never evaluates. If a source hash drifts, verification fails. In that case restore the file. Never re-lock.

## 7. Remaining tasks

Every task below starts only on the owner's explicit go-ahead. Each one is a new study with its own preregistration and lock. Never extend v1 or v2.

### T1 · Decide whether R34 continues (owner decision, blocking)

The v2 price QA has already exposed the gold price offsets around all 191 IS events. Any v3 that reruns price QA on the same events is no longer blind. Put these options to the owner:

- **(a) Close R34** as NO_RESULT. Recommended unless the owner wants the clock question settled. Write the final note (T5) and stop.
- **(b) Register v3** with full disclosure. The new preregistration must state that the v2 per-event offsets were seen, keep both locks, fix the QA rule before any rerun and justify why that rule was not tuned on the seen offsets. The v3 code expects its preregistration at `docs/research/2026-12-20/weekly-harvest-r34-v3/PREREGISTER.md`.
- **(c) Skip the event-time track** and test only the daily or weekly series gates (G5 GVZ, P1 COT, P2 real10). Those need no minute-level event alignment. This still needs a new preregistration and lock, because v1 tied both tracks to A1.3.

### T2 · If (b) or (c): preregistration and lock

1. Write the new preregistration and carry over A1.2–A1.10 unchanged except the disclosed clock or QA rule.
2. Run an independent adversarial review of the document before sealing it.
3. Run the synthetic tests, then the module's `lock` once and `verify`. A failed lock prerequisite ends the study as NO_RESULT.

Acceptance: the lock exists, `verify` returns rc 0 and the process-doc row is written.

### T3 · If the lock passes: evaluation (one run only)

Run the registered `evaluate` once. It must stop at the first failed prerequisite.

1. Native parity must give 128 trades, +347.2407 Base and +295.2667 Stress.
2. Track A tests G5, P1, P2 and the union. Each gate must pass A1.7 c1–c8, with Bonferroni p < 0.0125, and beat its control (G6, P1c, P2c) strictly on S = min(ΔBase, ΔStress).
3. Track B runs FMS K1 against both placebo types (1,000 draws each, 990th order statistic, strict), then S1 and E1 (≥ +196.41 / +210.18).
4. Joint stage 2 runs only for sleeve_ok cells, with the 10-seed Joint placebo.

Acceptance: a single receipt, every condition reported pass or fail including the unfavorable ones, and no reserved read.

### T4 · Report and verdict

Write `REPORT.md` and `docs/reviews/2026-12-20-weekly-harvest-r34-v3-verdict.md` (or the matching name). Include tables with exact counts, receipt hashes and reproduction commands. Any Track A pass can lead at most to a forward-shadow protocol, because the 5751 reserved windows were already seen. It cannot lead to promotion.

### T5 · Documentation and memory

- Add a process-doc changelog row (ICT clock time and "สำเนา box ยังไม่ได้ซิงก์").
- Update process-doc §7.19 (Weekly Harvest R34) and add a `CORE_STRATEGY.md` research addendum, following the existing R34 and R34 v2 addenda.
- Update the R34 memory note.

## 8. Known pitfalls

- Concurrent agents. On 2026-12-20 a Claude session and Codex sessions wrote the same `r34_*.py` files. The Claude overwrite was found and the files were restored to the exact v1 lock hashes (`r34_run verify` rc 0). Before editing any `r34*` file, run both `verify` commands. Coordinate so that only one agent edits a file set.
- Formatting. Locked sources were saved after `ruff format`. Do not run `ruff format` or `--fix` on locked files, because any byte change breaks `verify`.
- Clock. The 18:01 first bar in 2015–18 is a source gap: HistData gap reports end at 18:01:00. The v2 report documents it. It is not a timestamp convention you may shift.
- Week metrics. Positive week means net > 0.005. Positive weeks are counted over the full ISO week index, not only weeks with trades.

## 9. Native benchmark (for context only)

Native 5751 (identity `57511fc5eecd32d5`, $400 per split): IS +347.24 / PF 1.80 / 31 of 314 weeks positive / DD 13.47%. OOS +3094.32, Holdout +149.73. These come from the R32 handoff and R29 v2 registration. Do not recompute them on reserved data.
