# Weekly Harvest R34: new data source proposal (2026-12-20)

Status: **proposal, awaiting owner approval to download**. Nothing has been downloaded, no account was created, no code was run on new data.

## Why a new source

R26–R33 searched price-only features (gold M15/H1, EURUSD/USDJPY H1). In R32 and R33, random-direction placebos matched or beat the best real configurations. Another grid over the same inputs is unlikely to help. R34 therefore needs information that is not in gold's own price path, with a published reason to expect an effect, and with provable publication times.

## How candidates were found

- **Local inventory** (file names only; no reserved file opened): only gold prices (histdata/Exness M1, M15/H1) and the FX used in R32. No macro, positioning, volatility-index or event data exists locally, and none was used in R21–R33.
- **External scouting**: a workflow ran 3 scouts (rates/dollar, positioning/flows/volatility, events/cross-asset), returning 18 candidates. One adversarial auditor then checked each candidate's release timing, revisions, history start, licence and citations.
- **Raw output**: [scout_and_audit.json](scout_and_audit.json). Citations marked unverified there remain unverified.

## Ranked result

| # | Source | Use | Cost | Point-in-time rule | Auditor score |
|---|---|---|---|---|---|
| 1 | FRBSF US Monetary Policy Event-Study Database (raw FOMC surprises) | Signed FOMC surprise, then gold drift after the window | Free (~190 KB xlsx + ~73 KB zip) | Known at window end (statement −10/+20 min). Raw series only; the orthogonalised Bauer-Swanson series uses a full-sample regression, so it is excluded | 7 |
| 2 | Databento CME 1-min rates futures (ZN, ZQ) | Market-implied surprise for FOMC/NFP/CPI | **Paid**, needs sign-up | Bar close. Before May 2017 the timestamp is SendingTime | 6.5 |
| 3 | Fed FOMC calendar (statement 14:00 ET, press conference, minutes) | Stand-aside / volatility gate | Free (web pages) | Scheduled in advance. Unscheduled 2020 actions excluded from ex-ante gates | 6 |
| 4 | BLS schedule (NFP, CPI 08:30 ET) | Stand-aside / volatility gate | Free (web pages) | Scheduled in advance | 5.5 |
| 5 | Cboe GVZ daily close (FRED `GVZCLS`) | Size or stand aside by implied volatility | Free, "Copyrighted: Citation Required" | Close of day t used from the t+1 Asia open. Must beat a realised-vol baseline from gold M1 | 5 |
| 5 | CFTC COT gold (088691), Disaggregated | Weekly positioning-extreme filter | Free, public | Tuesday data released Friday 15:30 ET, usable from the Monday open. Holiday weeks use a conservative rule | 5 |
| 6 | FRED `DFII10`, `T10YIE` | Weekly real-yield regime control | Free | Value for day t used from t+1 ≈ 16:15 ET | 4.5 |

**Dropped:**
- ForexFactory/Investing calendars: consensus values cannot be shown as-of-release, and the licence is unclear.
- XAGUSD, SPX/UDX M1: price-only, the same family the placebos matched.
- GLD holdings: flows follow price.
- DTWEXBGS: up to a 7-day lag.
- FedWatch: redundant with ZQ futures, paid.
- COMEX stocks, LBMA vaults, IMF reserves: fail point-in-time or 2015 coverage.
- ECB calendar: indirect effect on gold; about 48 events.
- Treasury par curve: duplicates ALFRED with weaker timing guarantees.

## What the evidence realistically supports

- **Direction from FOMC surprises (track B):**
  - Awartani, Hussain & Virk (2024, IRFA 95) is the most supportive study. From its abstract only, gold keeps adjusting for more than 5 minutes after FOMC shocks, with a stronger response to easing.
  - Whether that continues over M15+ by enough to clear 0.34 per trade (spread 0.24 + slip 0.10) is **ยังไม่ยืนยัน**.
  - The IS window has only about 48 statements, so this can only be a sparse sleeve.
- **Event gates (track A):**
  - Gold absorbs scheduled macro news within minutes (Smales & Yang 2015; Elder, Miao & Ramchander 2012).
  - The equity pre-FOMC drift faded after 2015 (Kurov, Wolfe & Gilbert 2021).
  - So the realistic gain is avoiding bad 5751 fills around events, not a new edge.
  - Known risk: earlier entry-filter work on the native strategy failed LOYO (memory 2026-11-12). Gate windows must therefore be fixed in advance and few in number.
- **GVZ:** a volatility forecaster, not a direction signal. It helps only if 5751's losing weeks cluster in volatility spikes, and it must beat a realised-vol baseline built from data we already have.
- **COT and real yields:** slow state variables with weak priors that may just proxy lagged price momentum. Lowest priority.

**Most likely outcome:** at best an event or volatility gate that trims 5751's bad weeks. A large new directional edge is unlikely. This is stated before any data is seen.

## Proposed R34 design (to be preregistered after download, before any result)

**Track A: gates on 5751**
- Compute counterfactual 5751 trades on IS. Every gate uses only scheduled times and a GVZ value lagged one day.
- At most 6 gates, fixed in advance. Examples:
  - no entry from 30 min before to 60 min after FOMC 14:00 ET, NFP or CPI 08:30 ET
  - no entry on FOMC/NFP days
  - half size when lagged GVZ is above its trailing 252-day 80th percentile
- Placebos:
  - shuffled event dates (same count, same weekday/hour)
  - random GVZ days
  - LOYO over 2015–2020
- Gates unchanged from R33: weekly wins, DD, Base and Stress net all must not get worse than native.

**Track B: FOMC surprise sleeve**
- Trade gold in the sign of the raw surprise mapped through the real-rate channel (tightening → short gold). Enter at the first M15 bar after the window closes.
- Holds and SL/TP: a small fixed set in the R33 style.
- Placebos: sign-flip and shuffled-date. Then the R33 S1 / K1 / E1 kill order.

**Track C: optional and low priority.** COT managed-money extreme (trailing percentile) and the sign of the 5-day change in real yields, each as a weekly long-only or short-only filter on 5751, with block-shuffle placebos.

**Paid data (Databento) is deferred.** It is proposed only if A or B shows a signal that passes placebo. That would need a separate purchase approval with an exact quote from the API cost endpoint.

## Downloads that need owner approval (free sources only)

| # | File | Source | Size |
|---|---|---|---|
| 1 | USMPD Excel workbook | frbsf.org, *US Monetary Policy Event-Study Database* page | ~190 KB (from the page) |
| 2 | Monetary policy surprises ZIP (data + R code) | frbsf.org, *Monetary Policy Surprises* page | ~73 KB (from the page) |
| 3 | `GVZCLS` daily CSV | fred.stlouisfed.org `fredgraph.csv?id=GVZCLS` (no API key) | ยังไม่ยืนยัน (expected < 200 KB) |
| 4 | `DFII10`, `T10YIE` daily CSV | FRED `fredgraph.csv` (no API key) | ยังไม่ยืนยัน (expected < 200 KB each) |
| 5 | COT Disaggregated futures-only annual zips 2015–2020 (6 files) | cftc.gov historical compressed files | ยังไม่ยืนยัน (a few MB per year expected) |
| 6 | FOMC calendar 2015–2020, BLS schedules 2015–2020 | federalreserve.gov, bls.gov pages, read and transcribed to a timestamp CSV | HTML only |

**Handling rules:**
- Each download goes into its own new directory under `data/research_cache/r34_external/` (already gitignored via `data/research_cache/`).
- Every file is hashed (SHA-256) and logged with its URL and download time.
- **Reserved-window rule:** the ingest script cuts every series to timestamps ≤ 2020-12-31 before anything is printed or analysed. Rows from 2021 onward are never inspected, the same treatment as the reserved gold minutes.
- No sign-up, no API key, no form submission.

## Download outcome (2026-12-20, owner approved all 6 items)

- **Manifest:** `data/research_cache/r34_external/manifest.tsv` (URL, UTC time, HTTP code, bytes, SHA-256)
- **Clean ≤2020 outputs:** `clean/`, built by [r34_ingest.py](../../../../scripts/research/loop_tune/r34_ingest.py) and [r34_fomc_calendar.py](../../../../scripts/research/loop_tune/r34_fomc_calendar.py). Rows after 2020-12-31 are dropped on read and never printed.

| # | Result |
|---|---|
| 1 USMPD | OK, 200,339 B. 2015–2020: 54 statements (47 scheduled, all 14:00 ET; 7 unscheduled), 33 press conferences, 48 minutes (all 14:00 ET) |
| 2 Surprises ZIP | OK, 79,607 B. **`mps.csv` and `mps_minutes.csv` are normalised by a full-sample regression, so they contain look-ahead and must not be used as a signal.** Use raw USMPD window changes (for example `MP1`, `ED4`, `UST2Y`) with a sign and scale fixed in advance |
| 3 GVZCLS (FRED) | **FAILED: HTTP 403** from curl, and the built-in browser was refused. Bot protection was not bypassed |
| 4 DFII10, T10YIE (FRED) | **FAILED: HTTP 403**, same as above |
| 5 COT 2015–2020 | OK, 6 zips (1.70–1.98 MB each). Gold 088691: 313 weekly rows |
| 6 FOMC + BLS calendars | FOMC: 6 pages fetched and parsed. All 47 scheduled statements and all 47 minutes match USMPD dates; the only differences are unscheduled actions. BLS: curl got 403, so two independent WebFetch extractions were run (yearly calendars vs news-release archive filenames). They agree 144/144 (72 NFP, 72 CPI, all 08:30 ET) |

**Still missing:** GVZ and real yields. Possible substitutes, each a new source that needs owner approval:
- Cboe's own GVZ history CSV (cdn.cboe.com)
- Treasury daily real yield curve CSV (home.treasury.gov). It has weaker publication-timing guarantees than ALFRED.
- Or drop GVZ and use a realised-vol gate from gold M1 already on disk.

### Substitutes downloaded (owner approved Cboe + Treasury, 2026-12-20)

| # | Result |
|---|---|
| 3b GVZ (Cboe `GVZ_History.csv`, cdn.cboe.com) | OK, 91,047 B. 2015-01-02..2020-12-31: 1,507 days, 0 nulls, range 8.88–48.98. Close of day t is used from the t+1 Asia open |
| 4b Treasury real + nominal par curves 2015–2020 (12 yearly CSVs, home.treasury.gov) | OK. Inner join gives 1,501 days, 0 nulls. Series: `real10`, `nominal10`, `breakeven10 = nominal10 − real10`. Day t is used from the t+1 Asia open, because the posting time (usually by 18:00 ET) is not guaranteed and there are no vintages. The series break flagged on the Treasury page has not been checked: ยังไม่ยืนยัน |

All approved data is now on disk and cut to ≤2020. Next step: R34 preregistration before any result is computed.
