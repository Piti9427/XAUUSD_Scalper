# Forward champion–challenger loop for 5751, v3: preregistration

Registered 2026-12-06 (ICT), before T0 and before any forward data exists. The SHA-256 of this file is in `PREREGISTRATION.sha256`. `arms.py` asserts that hash, so `parity.py`, `power.py` and `cycle.py` all stop if this file changes. `build_forward_data.py` does not import `arms.py`. It is covered by the code manifest instead (section 4).

This is research only, on Pitiii's Mac:
- it never touches the Oracle VM, the live bot, the live config or any position;
- it commits nothing.

A challenger that passes is only flagged for review. Changing live still needs owner approval, a new release and a review, and may not bypass the validator, the cost policy or the source pins (CLAUDE.md rules 3, 4 and 9).

## 0. Why v3, and what it replaces

**v3 supersedes v2** (`forward-loop-v2-20261204`, SHA-256 `9de56d8d…3379`), which superseded v1 (`forward-loop-20261203`). v2 ran only cycle 0, with status `NO_FORWARD_DATA`. No version has seen any forward data. v2's `NOTES-deviations.md` (section 9) and `REPORT.md` were completed on 2026-12-06 with the v2 review. From v3's registration on, the files of v1 and v2 stay unchanged as a record. Their `NOTES-deviations.md` hold the evidence quoted here.

**Main reason: v2 would very likely stop for good at cycle 1.**
- The registered data has no rows on Sunday 2026-11-22. Every other Sunday in 2026 has the opening hour (51–120 rows), for example 2026-11-15 23:00–23:59 UTC from the Dukascopy file. The 11-20/11-23 fetch skipped that day.
- v2's `FORWARD_REVISED` compared each cycle with the previous cycle that did not stop, so cycle 1, on builder data, was compared with cycle 0's registered rows.
- If the Dukascopy 2026-11-22 file holds the opening hour (likely; `ยังไม่ยืนยัน` without a download), cycle 1 stops. Every later cycle compares with cycle 0 again, so the loop can never run.
- This was shown in scratch, using local files only: with a stand-in Sunday file, cycle 1 gave `STOP_FORWARD_REVISED`; with an empty one, it passed.

**Changed in v3:**
- **Revision baseline.** Only earlier cycles on builder data serve as the revision baseline. The registered data never does (section 3).
- **Data for each cycle.** Cycle 0 alone uses the registered data. Every later cycle uses a builder folder, and its manifest is checked even before T0. The ledger's `source` says which data a cycle used.
- **Usage errors.** `run_cycle.sh` refuses them before parity runs, so a usage error never uses up a cycle id. It also makes DATA_DIR an absolute path (section 8).
- **Rebuild check.** Every builder cycle rebuilds its data from the recorded raw files. A drop in the last minute counts as a revision (section 3).
- **Runbook.** It adds a cumulative raw folder, builder refusals, locally built data only, and the effective `NUMBA_BOUNDSCHECK` setting (sections 2a, 8).
- **Code manifest.** It now covers every loaded module outside the interpreter and site-packages, including the 42 modules from `_deps/c22-d8-repo`, and every other input file read under `logs/trade-journal` (survivor lists, the regime library, preregistrations, locks). Cycle 0 writes a snapshot of all of them as the restore source, because `logs/` is not in git (section 4, item 4).
- **Environment.** Every cycle records the interpreter, platform and package versions. A change from cycle 0 is reported, not a stop (section 4, item 4).
- **Pre-T0 cycles and environment variables.** `run_cycle.sh` refuses a cycle ≥ 1 whose data ends before T0. It unsets `PYTHONPATH`, `NUMBA_DISABLE_JIT` and `NUMBA_BOUNDSCHECK`, and keeps numba caches in the round's `.numba-cache` folder (section 8).
- **Ledger hash chain and lock.** Each cycle checks that `ledger.csv` is exactly what the newest cycle left, and keeps a copy. Cycle ids must increase, and only one cycle runs at a time, so two runs started together cannot both reach the verdict (section 8).
- **Checks added after the v3 review.**
  - `DATA_OVERLAP`: every builder cycle checks that its rows from INV_CUT to the registered END equal the registered rows, except on 2026-11-22. So the first builder cycle is anchored to the registered data, though it has no revision baseline (section 3).
  - `STREAM`: the two stream invariants of section 2a are checked on every arm in every cycle.
  - `PREREG`: a later cycle stops if the preregistration hash differs from the one cycle 0 recorded. Cycle 0's snapshot also holds the preregistration.
  - Python's `-O` flag or `PYTHONOPTIMIZE` would strip the `assert`-based refusals, so `arms.py` and `cycle.py` refuse to run under it, and `run_cycle.sh` unsets it.
  - `run_cycle.sh` refuses a cycle id that is not 1–6 digits, an id not above the highest existing id, and a cycle ≥ 1 without cycle 0's baseline, all before parity runs.
- **Cycle 0 must pass before T0.** Cycle 0 runs once. If it stops or fails with an error, no baseline is written, no later cycle can run, and v3 is void. A v4 preregistration would then be needed before any forward data is loaded.
- **Ruin at the data end.** A trade still open at END is closed by the ruin row instead of being kept beside it (section 5). Ruin is not reached on the registered data, so no number changes.
- **Expected outcome.** It now says a challenger can end `HARM_RETIRED`, gives the admission bound beside the power figure, and corrects the S3 counts (section 1). These changes come from the v2 review. No forward data exists, so no outcome was seen.
- **Wording.** A rule can change only through a new preregistration, because every script asserts this file's hash. Dated amendments are not possible.

**Kept from v2.** Everything v2 added over v1 stays:
- the forked simulators (section 2a), which fix the upstream one-loss-per-day buffer that ends 2027-06-30;
- the data checks and the frozen builder;
- settled pairs;
- the harm look on fills in [T0, DUE);
- the fixed SPA week frame, the deferred verdict and the own-skip count exemption;
- the terminal state after the verdict.

**Unchanged from v2:** arms, dates, data before INV_CUT, thresholds and SPA settings.

## 1. Purpose, and what the loop can and cannot show

**Inference target.** For each challenger, the paired difference between its replay and the champion's replay, both on the same forward data, the same live gates and the same engine. This is not live P&L. Each replay starts a fresh 400 USD account at T0, and does not follow the live Demo balance.

**Expected outcome, stated before any forward data.** The design diagnostic `results/design/` (`power.py`, 2015–2026 history) was run in v1 before that registration and rerun in v2 and v3 (section 8). It selects nothing.

- **Rate of difference.** Each challenger differs from 5751 on few trades a year:

  | Challenger | Differing trades a year (base swap) |
  |---|---|
  | S3 | 0.67 |
  | T24 | 0.25 |
  | RS2 | 0.75 |
  | Q8 | 0.42 |

  The highest rate under either swap is 0.83 a year (RS2, x2). As a Poisson rate, the chance of at least 7 differing trades in 52 weeks is below 3e-5 for every challenger, and 6.5e-6 for S3 under base swap.
- **At the 52-week verdict, almost certainly no challenger reaches admission.** Each will end `INSUFFICIENT_DIFFERENCE` or `HARM_RETIRED`. Either way 5751 stays by default, not by evidence. It does not confirm 5751, and it does not show 5751 is better.
- **`HARM_RETIRED` is plausible.**
  - In the yearly folds, one differing trade crossed −62.65 in 2 of 48 challenger-years. Both were recent, and both crossed on the cumulative criterion: T24 in 2026 (−148.89 base) and RS2 in 2025 (−74.82 base).
  - A review probe of the latest 52 weeks of registered data, with T0 at 2025-11-10, retires RS2 at −127.79 base and −120.64 x2. That probe is illustrative only.
  - A retirement is a risk stop, not evidence of harm (section 6).
- **S3.**
  - It is the only challenger with a positive historical weekly mean: 0.131 USD a week, sd 1.974.
  - 56% of that mean comes from one 2026 trade. Over 2015–2023 alone the mean is 0.075 USD a week, from 7 differing trades, 6 of them with a nonzero paired difference.
  - The normal-approximation power of about 12% at 52 weeks, with about 1,400 weeks needed for 80%, is crude, because about 99% of weeks show no difference.
  - That 12% is not the chance of a positive verdict. A positive verdict first needs admission (section 7), and the chance of admission is about 6.5e-6 for S3.
  - The design counts some weeks twice. The yearly folds share 11 boundary weeks, and the 2022 fold extends one week further, giving 634 frame weeks against 622 calendar weeks. This lowers the quoted weekly means by about 2%, and no conclusion changes.

**Selection caveat.**
- All four challengers were evaluated on 2024–26 in their source rounds, and each source round decided to keep 5751.
- For S3, no year in 2015–2026 is a clean holdout.
- Forward α is spent only on these four arms. The forward data is unseen, so α is not inflated.
- Their historical numbers are optimistic, and any forward effect should be expected to shrink.
- The four were fixed in the loop proposal of 2026-12-03, before the diagnostic ran. The diagnostic was not used to add or drop any arm.

**What the loop does provide:**
- an append-only ledger of forward replays, recomputed each cycle and checked against earlier cycles (section 3);
- invariance checks;
- a risk stop (section 6) that retires a challenger once its settled paired loss reaches 62.65 USD, possibly on a single trade, or once its MTM DD exceeds the champion's by more than 62.65 USD;
- a fixed-horizon verdict that cannot be reached by peeking.

## 2. Arms (frozen; identical to v1)

| Arm | Role | Engine | Definition |
|---|---|---|---|
| CHAMP-c | champion | combine-strengths `ccore` streams, `fsim.csim` N=1 | 5751 (ckey `57511fc5eecd32d5`), `S3=0\|NEWS=0\|T24=0\|C1=off\|GENE=none` |
| CHAMP-e | champion | enhance-round2 `ecore.build()` stream, `fsim.esim` | 5751 |
| C0-S3 | challenger vs CHAMP-c | csim | `S3=1\|NEWS=0\|T24=0\|C1=off\|GENE=none` (smc-choch S3 SELL skip) |
| C0-T24 | challenger vs CHAMP-c | csim | `S3=0\|NEWS=0\|T24=1\|C1=off\|GENE=none` (leg A: `A.tst=96`, `A.tsr=0`) |
| C0-RS2 | challenger vs CHAMP-e | esim | `5751-exit-ml-20261203` frozen ridge-state-2h (lock prereg `a0245bf0…`) |
| C0-Q8 | challenger vs CHAMP-e | esim | `5751-downside-ml-20261203` frozen quantile-8h, eligibility `features[:,1] < -0.10`, threshold 0.05 (lock prereg `5ce3c701…`) |
| REF-ff17regime | reference, descriptive only | csim, 14-day max hold | bare `named()["ff17"]` regime config, lot mult 1; **not** the live F2+F3 contract |
| REF-38c4 | reference, descriptive only | csim, 14-day max hold | `bases()["38c4"]` (ckey `38c4696550de68bf`) |

- Reference arms get no inference, no α and no verdict. Their values on this engine (2024–26 base: ff17regime 1697.21 / 248.23 / 429, 38c4 2632.54 / 228.53 / 131) are not the legacy published values (1826.95 / 224.89 and 2722.65 / 208.35, from `xsim` with no max hold).
- ML models stay frozen. A retrained model counts as a new challenger.

### 2a. Forked simulators

`scripts/make_fsim.py` generates `scripts/fsim.py` from the two upstream functions. The copy is verbatim except:
1. The fixed buffer is replaced by a day buffer. It runs from the start day to the day before the end, widened to the signal day and the exit day of every candidate whose fill falls in [start, end).
2. Numba bounds checking is switched on, but it guards only indices past the end of the buffer. Negative indices wrap, as in Python. Coverage below the start rests on two stream invariants, checked on every arm's stream in every cycle (a failure gives `STOP_STREAM`):
   - sg ≤ ts ≤ tx;
   - sg is on the same UTC day as ts.
   `run_cycle.sh` unsets `NUMBA_BOUNDSCHECK`, and `cycle.json` records the effective setting.
3. The fork raises `ValueError` when the end is more than one day before the start.

`arms.py` asserts that `fsim.py` is byte-equal to `make_fsim.render()`.

Parity (section 4, item 5) must show two things:
- **Trade-for-trade equality** with the upstream simulators, for all 8 arms, on every yearly fold from 2015 to 2026 and on 2024–26, under both swaps.
- **Identical trades after a shift.** The same arms on 2024–26, with every time moved 104 weeks later (to 2025-12-28 17:00 UTC … 2028-11-21), must give identical trades. This compares the fork with itself, not with the upstream simulators, whose fixed buffer does not reach those dates.

## 3. Data

**Registered data.**
- Files: `f2f3-validate-20261124/m1.pkl` (sha256 `abe9394d…dfee`) and `m15.pkl` (sha256 `9af181b6…2ccb5`).
- END is 2026-11-24 01:00 UTC.
- It was assembled in four segments, as read from the build scripts:
  1. HistData M1 from 2015-01-01 23:01 UTC to 2018 (`f2f3/hd/`).
  2. `research/m1.pkl`, built by `research/load.py`: HistData up to its last row on 2026-11-13, about 21:58 UTC, then Dukascopy BID M1 candles to 2026-11-19.
  3. Dukascopy BID M1 candles for 2026-11-20 and 11-23 (`native-tune-20261124`).
  4. Dukascopy BID ticks for 2026-11-24 00:00–00:59, aggregated to M1.
- On 2026-11-15 to 2026-11-24 00:59, every registered row equals the local Dukascopy candle files. Those files are in `research/duka`, `native-tune-20261124/duka` and `replacement-search-20261129/fresh`.
- **Known hole.** The registered data has no rows on Sunday 2026-11-22, which is after INV_CUT. Builder data holds whatever the 2026-11-22 file holds. So between INV_CUT and the registered END, builder rows may differ from the registered rows.
  - No forward statistic uses fills before T0.
  - Invariance (section 4) covers only decisions before INV_CUT.
  - Bars before T0 can still reach later decisions through indicator lookbacks, as real market data, equally for every arm.
- The upstream build chain cannot be rerun from the Mac.
- In 2023-02-01 … 2023-07-31, 110 of 129 weekdays in the HistData segment have only 900–1,020 rows, two have fewer (898 on 2023-06-19 and 896 on 2023-06-26), and Good Friday 2023-04-07 has none. This looks like missing hours and is `ยังไม่ยืนยัน`. It is before INV_CUT and does not change these rules.

**Forward data: one source, one builder.**
- The registered source is `dukascopy-bid-m1-candles`: Dukascopy XAUUSD BID M1 candle day files. The registered rows from INV_CUT onward are this source, except 2026-11-24 00:00–00:59, which were aggregated from ticks. Those rows equal the candles.
- Every cycle after cycle 0 reads a folder written by `scripts/build_forward_data.py`. The builder never downloads. It works as follows:
  - It splices the registered rows before **INV_CUT = 2026-11-17 00:00 UTC** onto candle rows with volume > 0 for every day from INV_CUT to LAST_DAY, parsed exactly as `research/load.py`.
  - It requires a file for every non-Saturday day.
  - It builds M15 as left-labelled 15-minute OHLC, as `f2f3 build_data.py`.
  - It writes `build_manifest.json` with the builder hash, the hash of each input file and the hashes of the output pickles.
- Each download is a manual step that the owner approves for that refresh. Downloading needs explicit permission.
- Swapping in another single source needs a new preregistration. Once forward data has been loaded, that preregistration must disclose every interim result already seen, as at the end of the loop (section 8).

**Data checks in every cycle.** Any failure gives `STOP_<reason>` and no forward statistic.
- `DATA`: the rows before INV_CUT hash-equal the registered values. This hash covers the ms index plus OHLC as float64.
  - m1: 4,155,077 rows, `5710d03a0703cf80f0db30f20f6f4c177a270308736f1970710317d7b73b3adf`
  - m15: 277,671 rows, `2aa3db2b9131cf476ac4f7573511ef955f7a59adabdafd950faccb8b96b11935`
- `DATA_TAIL`: the last M1 minute < data END ≤ the last M1 minute + 15 minutes.
- `DATA_M15`: from INV_CUT on, M15 equals the M15 resample of M1 exactly.
- `DATA_GAP`: every complete Mon–Fri UTC day from INV_CUT onward has at least 900 M1 rows, except the registered closures 2026-12-25, 2027-01-01, 2027-03-26 and 2027-12-24.
  - The closures are Christmas and New Year, which have about 0–60 rows; Good Friday, which has 0; and the observed Christmas when Dec 25 falls on a Saturday, which had 0 in 2021.
  - From 2023-08 to 2026-11-13 (HistData) every weekday other than Christmas and New Year (56–60 rows) and Good Friday (0 rows) had at least 960 rows; the lowest was 960 on 2025-12-05. The local Dukascopy day files have 1,380 rows Mon–Thu, and on Fridays 1,320 in winter and 1,260 in summer. Dukascopy counts on forward early-close days are `ยังไม่ยืนยัน`.
  - An unexpected closure stops the cycle. If it does not clear when the data is refreshed, the loop has ended, and continuing needs a new preregistration (section 8).
- `DATA_END_DECREASED`: END is at or after the END of the previous cycle that did not stop.
- `DATA_OVERLAP`: for every builder cycle, the builder rows from INV_CUT to the earlier of the registered END and the last minute equal the registered rows (6,900 rows, sha256 `43242179…c012`), except on 2026-11-22, where the registered data has no rows.
- `FORWARD_REVISED`: the revision baseline is the latest earlier cycle that did not stop and whose data came from the builder. Cycle 0's registered data is never a baseline. The M1 rows from INV_CUT to the baseline's last minute must hash-equal what the baseline recorded, because rows already used cannot change. The first builder cycle has no baseline.
- `MANIFEST_*` and `SOURCE`, for every cycle after cycle 0, before T0 as well:
  - the data folder holds `build_manifest.json`;
  - its builder hash equals the current builder;
  - its pickle hashes match the files;
  - its source is `dukascopy-bid-m1-candles`;
  - `MANIFEST_RAW`: the recorded raw folder still holds the same day files, with the same hashes;
  - `MANIFEST_REBUILD`: rebuilding from that raw folder gives exactly the loaded M1 and M15. The manifest cannot vouch for itself, so the data must be reproducible from the raw files.
- A drop in the last M1 minute below the revision baseline's last minute is also a `FORWARD_REVISED` stop.

## 4. Invariance (every cycle, before any forward statistic)

1. **Data** checks as in section 3.
2. **Stream fingerprints.** For every arm, the sha256 of stream entries decided before INV_CUT, and of the outcomes closed before INV_CUT, must equal cycle 0's. The fields are `sg, d, ts, en, RR, mult, lslw, lslf`, the skip mask, and `tx, pnl, ng`.
3. **Replays.** For every arm and swap, the replay from 2024-01-01 to INV_CUT must have the same closed trades as in cycle 0.
4. **Code.** The code manifest must equal cycle 0's. It covers:
   - every loaded module outside the interpreter and site-packages: this round's scripts (including `fsim.py`, `make_fsim.py` and `build_forward_data.py`), earlier rounds' modules and the `_deps/c22-d8-repo` modules;
   - every other file read under `logs/trade-journal` outside this round, except market-data pickles, raw `.bi5` day files and `build_manifest.json`, which sections 3 and 4.1 check;
   - both ML lock files.

   Cycle 0 also writes `results/cycle-000/code-snapshot.tar`, holding every file in the cycle and parity manifests, and records its hash in `cycle.json`. It is the restore source after a `CODE` or `PARITY_CODE` stop.

   Every cycle records its environment in `cycle.json`: Python, platform, package versions, a hash of the installed distributions and the effective numba settings. Any change from cycle 0 is listed in `environment_changed` and disclosed in `NOTES-deviations.md`. A change is not a stop, because parity and invariance check behaviour directly.
5. **Parity.** `scripts/parity.py` runs on the registered data before each cycle. It must pass with cycle 0's parity code manifest, and its data end must be the registered END.
   - If parity fails, the cycle still writes `STOP_PARITY` rows.
   - If no parity file exists, the cycle writes `STOP_PARITY_MISSING`.
6. **Champion copies.** In the forward window, CHAMP-c and CHAMP-e have identical closed trades and pending counts under both swaps. Otherwise the cycle stops with `STOP_CHAMPION_DIVERGED`. Later data still covers the diverging trade, so this ends the loop, and continuing needs a new preregistration.

## 5. Forward window and replay

**Window.**
- T0 = 2026-12-07 00:00 UTC, a Monday.
- Every forward statistic uses fills in [T0, min(END, DUE)), with MTM from T0 to END.
- Fills at or after DUE are never used.

**Account and gates.**
- Each arm starts a fresh 400 USD account with no carried positions.
- Live gates: 10% risk cap, daily stop, 30-minute cooldown, one-loss-per-UTC-day, stale-signal rule, one position.
- Swaps: base and x2.

**Pending trades.** A trade whose exit is at or after the data's last M1 minute is still open at END. It is left out of every closed statistic and counted as pending.

**Ruin.** On MTM ruin, the account closes at the ruin hour. Trades that exited before it, and before the data's last M1 minute, are kept. One closing row replaces the rest, including a trade still open at END: net is −400 minus their sum, and its exit is min(ruin, last minute − 1 minute). Ruin is not reached on the registered data.

**Per arm and swap:** closed count, closed net, MTM max DD from T0 to END, ruin flag.

**Per challenger against its own champion, settled pairs only.**
- *settled_until* is the earliest fill time of any pending trade in either arm, or none.
- Only trades of both arms filled before settled_until count. By construction all of them are closed.
- From those trades:
  - **differing trades:** keyed by fill time, side and repeat index. A trade differs if it is missing in one arm or its exit or net differs.
  - **cumulative paired net difference.**
  - **exit-week paired differences:** weeks start Monday 00:00 UTC. The frame runs from T0's week to the week of VERDICT_MIN − 1 ms, extended only if an exit falls later.

## 6. Harm look: a risk stop, one way only (every cycle)

A challenger is retired permanently (`HARM_RETIRED`) if, under either swap, either holds:
- its settled cumulative paired net difference is at or below **−62.65 USD**;
- its MTM DD exceeds the champion's by more than **62.65 USD**. This DD is per arm, runs from T0 to END and includes open trades, so it is not settled. In 2015–2026 history it never fired; the largest excess at a monthly cut was 4.68.

The threshold 62.65 is half the champion's 2024–26 base MTM DD (125.30).

At 0.25–0.83 differing trades a year, one trade can trigger this. It is a risk stop, not evidence that the challenger is worse. It can only retire a challenger, never promote one.

## 7. Verdict (once, fixed horizon)

**When.** The verdict uses fills in [T0, DUE), where DUE = **2027-12-06 00:00 UTC** (52 weeks). It runs at the first cycle that meets all three conditions:
- the cycle does not stop;
- its data END is at or after **2027-12-20 00:00 UTC** (DUE + 14 days, the max hold);
- no arm has a pending trade among those fills. While any does, the verdict is deferred and the cycle says so.

**Rules for each challenger that is not retired:**

1. **Admission.** Fewer than **7** differing settled trades under base swap means `INSUFFICIENT_DIFFERENCE`. 7 is the smallest n at which a unanimous one-sided sign test reaches 0.05/4 (0.5^7 = 0.0078). It counts trades, not decisions: one decision can remove one trade and add another. So 7 is an admission threshold, not a test.
2. **SPA.** The other challengers enter an **unscaled** SPA, run separately for each swap on their exit-week paired differences.
   - Settings: stationary bootstrap, p = 0.25, 10,000 draws, seed 5751.
   - Implementation: `5751-exit-ml-20261203/scripts/replay.py::spa`.
   - `spa_with_best` reruns the same bootstrap to find each challenger's statistic and asserts that the statistic matches.
3. **`CANDIDATE_FOR_REVIEW`** goes only to a challenger that meets all of these:
   - it has the largest SPA statistic **under both swaps**;
   - SPA p < 0.05 under both swaps;
   - every no-regression guard holds under both swaps:
     - MTM DD at or below the champion's;
     - no ruin;
     - closed net at least the champion's;
     - closed count at least 90% of (the champion's closed count minus the champion trades that the challenger's own registered entry veto removes). Only S3 has such a veto. Without this exemption, a skip filter could never meet both the admission threshold and the count guard.

   Every other challenger in the SPA gets `NO_EVIDENCE`.

**What the verdict means.**
- `CANDIDATE_FOR_REVIEW` changes nothing on live. It starts the owner's process: approval, a new release, a review, the cost policy and the validator.
- `INSUFFICIENT_DIFFERENCE` and `NO_EVIDENCE` mean 5751 stays by default, not by evidence.

## 8. Cycles, ledger, end of the loop

**Cycle 0 (this registration)** consists of:
- parity, including the fork checks;
- the design diagnostic rerun;
- the invariance baseline on the registered data (`results/cycle-000/invariants.json`);
- a smoke test of the mechanics and the builder on historical and local data, which writes to the session scratchpad only and from which nothing is inferred.

The registered data ends before T0, so cycle 0's status is `NO_FORWARD_DATA`.

**Cycle n ≥ 1** runs monthly, after an owner-approved download and a build:
1. `python3 -I scripts/build_forward_data.py RAW_DIR DATA_DIR LAST_DAY`
2. `bash scripts/run_cycle.sh N DATA_DIR`

Rules for running cycles:
- Before parity runs, `run_cycle.sh` refuses a cycle ≥ 1 without a builder folder, a cycle ≥ 1 whose `last_day` is before T0, and a cycle 0 with a builder folder. Dry runs belong in scratch.
- `run_cycle.sh` unsets `PYTHONPATH`, `NUMBA_DISABLE_JIT` and `NUMBA_BOUNDSCHECK`. It sets `NUMBA_CACHE_DIR` to the round's `.numba-cache` folder, so no cache is written into other rounds.
- `cycle.py` refuses cycle 0 on builder data, and any later cycle on the registered data.
- Before parity, `run_cycle.sh` also checks the id format, that the id is above every existing id, that cycle 0's baseline exists for a cycle ≥ 1, and that `last_day` is a valid date after 2026-12-06. A refusal there uses up nothing.
- Python's `-O` flag and `PYTHONOPTIMIZE` are refused. `run_cycle.sh` also unsets `PYTHONHOME`, `C22_DATA`, `XMODE` and every `FWDLOOP_*` variable before it sets its own, and writes no bytecode into the round.
- A stopped cycle writes `STOP_*` rows and is not a baseline. The next id may run on refreshed data. `STOP_DATA_OVERLAP` and `STOP_STREAM` mean data or code changed under the loop; they do not clear with a refresh, so they end the loop. Like `STOP_CHAMPION_DIVERGED`, this is a rule for the operator: the code does not refuse the next id. `STOP_PREREG`, `STOP_CODE` and `STOP_PARITY_CODE` clear only by restoring the files from cycle 0's snapshot.
- A refusal inside `cycle.py` after parity has run (for example the ledger chain or the id order; a second run waits for the lock, then refuses on the id order) uses up that id like an error does.
- If `cycle.py` fails with an error after parity has run, and writes no `cycle.json`, that id is never reused. The next id runs, and the orphan folder is recorded in `NOTES-deviations.md`.

**Ledger.** `results/ledger.csv` is append-only:
- one row per cycle × arm × swap;
- a cycle id that already exists is refused;
- no row is ever edited;
- each `cycle.json` records the ledger's sha256 before and after its own rows, and the cycle folder keeps a copy, `ledger-after.csv`. A cycle refuses to start unless the ledger matches the hash in the newest `cycle.json`, so a missing or edited ledger is refused. If it refuses, restore `ledger.csv` from that cycle's copy and record the event in `NOTES-deviations.md`;
- cycle ids must increase, and only one cycle runs at a time: `cycle.py` takes a lock in the results folder, and a second run waits, then sees the first run's rows;
- after each cycle, the changelog row in `docs/C22-OPERATIONS-PROCESS.md` records the cycle id and the ledger's sha256. The code cannot detect a whole cycle folder deleted together with its rows; that changelog row is the outside record that can.

Each cycle's details go to `results/cycle-NNN/cycle.json`. That file includes the interim paired values.

- Files are written in place, not atomically. If the disk fills during a cycle, `cycle.json` or `ledger.csv` can be left partial. Then the next cycle refuses (the ledger chain, or a `JSONDecodeError` on `cycle.json`). Restore `ledger.csv` from the `ledger-after.csv` of the newest cycle whose `cycle.json` is complete; cycle 0 keeps one too. If a partial `cycle.json` is the newest, move that cycle folder out of `results/` to a backup outside the round, and never reuse its id. Record every move and restore in `NOTES-deviations.md`.
- `cycle.py` refuses when `ledger.csv` exists but no `cycle-NNN/cycle.json` does, and when `results/` holds an entry starting with `cycle` that is not `cycle-NNN`. A folder `cycle-NNN` without `cycle.json` is an orphan: its id is never reused, which is a rule for the operator, not a code check.
- **Fixed calendar.** Cycles run on the first Monday of each month. LAST_DAY is the last weekday before that Monday that is not a registered closure (for the first cycle, 2027-01-04, it is 2026-12-31). The DD part of the harm stop depends on when cycles run, so the calendar does not change with results. A missed date runs as soon as possible and is recorded. The historical harm and DD figures in sections 0 and 6 were measured at fold ends and at calendar-month cuts, not on this calendar.
- **Files outside the round.** The code manifest covers files in earlier rounds and in `_deps`. They must not be edited during the loop. A box-to-Mac sync must not overwrite them. If one changes, the cycle stops with `CODE`; restore it from cycle 0's snapshot (the box copies of the f2f3 `m1.pkl` and `m15.pkl` are the restore source for those).
- **power.py.** Rerun as `NUMBA_CACHE_DIR=<round>/.numba-cache python3 -I scripts/power.py`, so no cache goes into another round.

**Runbook for the data.**
- **One cumulative raw folder.** Keep one raw folder for the whole loop, outside the round. Each refresh adds only new days. A day file used by a cycle that did not stop is never replaced, because any change to a used minute stops the loop for good (`FORWARD_REVISED`). The rebuild check (section 3) needs the recorded raw folder to stay in place.
- **Raw folder care.** Keep the raw folder on a durable path, and `chmod a-w` its day files after each cycle. Set LAST_DAY at least 2 days before the download, so no day file is still being filled. Check the `rows` of every Sunday in the manifest's `files` list: a Sunday with 0 rows needs a re-download before the cycle runs.
- **Empty days.** Write a 0-byte file only for a registered closure date. If Dukascopy serves no file for a day the market was closed, write a 0-byte file for that day and list it in `NOTES-deviations.md`. The manifest then shows it with 0 rows.
- **Builder refusals.** When the builder refuses because a file is missing or a day is short, no cycle runs. Record the refusal and the affected day in `NOTES-deviations.md`. If a re-download does not clear it, the loop has ended.
- **Locally built data only.** `FWDLOOP_DATA` must point to a folder built locally by the builder from that raw folder, never to a pickle from anywhere else. The pickles are loaded before any check.
- **Import-time asserts.** An `AssertionError` at import (prereg hash, `fsim.py` against `make_fsim`) counts as a code stop. Restore the original files and never regenerate them.

**Not verified** (`ยังไม่ยืนยัน`):
- the real Dukascopy 2026-11-22 file has never gone through the builder and a cycle; only stand-in files have;
- Dukascopy row counts on forward early-close days, and whether any closure falls outside the registered list (none is registered for 2028; the loop ends in 2027-12);
- numbers from review probes that were not rerun in this round are illustrative only.

**End of the loop.** Once a verdict row exists, `cycle.py` refuses to run. The loop is over. Continuing or extending it needs a new preregistration, and that preregistration must disclose every interim result already seen.

## 9. Out of scope

- No new challengers. A structurally different challenger needs its own development round, with selection on 2015–23 and gates G1–G4, and a new preregistration.
- No VM access, no live change, no commit.
