# Deviations and provenance (forward loop v3)

`PREREGISTRATION.md` was written and hashed at 2026-12-06 14:00:08 ICT. Its sha256 is `d50731e0ae204c15bd8ad31fb9e3b99bcbf82518849b4eaecbbe4da381622c93` (`PREREGISTRATION.sha256`). After registration, no arm, rule, threshold, date or script was changed. Times are ICT (UTC+7), taken from file times and the session log.

## 1. Before registration (2026-12-04 08:52 to 2026-12-06 14:00 ICT)

- **Text.** The text was derived from v2's preregistration by a scratch generator, `scratchpad/v3-prereg/make_v3_text.py`. Earlier generator versions are kept beside it as `.v1.py`, `.v2.py` and `.v3.py`. The output is `draft3.md`. `PREREGISTRATION.md` is `draft3.md` with the registration date filled in.
- **`PREREGISTRATION.draft.md`.** This is an unchanged copy of v2's text from 2026-12-04 08:52, with sha256 `9de56d8d…3379`. It is left in place as the starting point. No script reads it.
- **Placeholders.** Until 14:00 on 12-06, `PREREGISTRATION.md` and `.sha256` were temporary copies of v2's files. They existed so the scripts could import during development. No result was written to `results/` before registration.
- **Code.** The code was changed after the v2 review (v2 `NOTES-deviations.md` section 9) and again after the v3 review (section 2 below). Mechanics were tested only in scratch, with smoke runs pre1 to pre9:
  - pre5: the concurrency check was too narrow. The higher id took the lock first, so the refusal was "ids must increase". The check now accepts either refusal.
  - pre7: the overlap check was too strict, because `FORWARD_REVISED` also fires. It now requires `DATA_OVERLAP` and no `MANIFEST_*` stop.
  - pre8: failed with `OSError: [Errno 28]` (disk full).
  - pre9: 59/59 passed.
- **Pre-registration artifacts in `scripts/__pycache__`.** There are fsim numba caches from 12-04 13:52 and cpython-314 `.pyc` files from 12-04 13:57–13:58. They come from the development runs. Registered runs use `.numba-cache` and write no bytecode. The `.pyc` files are not loaded by those runs.
- **Facts checked on the registered data for the text** (14:00 on 12-06, read-only):
  - The first row is 2015-01-01 23:01 UTC.
  - 2026 has 46 Sundays with rows, holding 51–120 rows each.
  - 2023-02-01 … 07-31 has 129 weekdays, after reindexing to a Mon–Fri calendar. 110 of them hold 900–1,020 rows. Two hold fewer: 898 on 06-19 and 896 on 06-26. 04-07 (Good Friday) holds none.
  - 2023-08 … 2026-11-13: every weekday except Christmas and New Year (56–60 rows) and Good Fridays (0 rows) holds at least 960 rows. The lowest is 960, on 2025-12-05.
- **Other session's files.** The code manifest includes files from `enhance-round2-20261202` and `smc-choch-20261202`, which are the challengers' source rounds. Another session was writing in those rounds' `results/` folders. None of the 97 manifest files outside this round had changed from smoke pre9's recorded hashes at 14:00 on 12-06, and none had been modified in the preceding 72 hours.
- **Scratch deletions.** These were approved by Pitiii ("ลบ scratch เก่าได้ (แนะนำ)") because the disk was full. The deleted items were:
  - `v2-smoke-1` and `v2-smoke-2`;
  - `v3-smoke-pre1` to `pre6` and `pre8`;
  - `fwd-smoke-1` and `fwd-review2`;
  - the pkl, bi5 and numba files inside `review-*`;
  - earlier, a stray empty file `make_v3_text.py.extra`.

  Nothing in the project or in `~/c22-mac-sync-tmp/` was deleted.

## 2. v3 review

A review workflow (`wf_dd59cf56-584`, journal in this session's `subagents/workflows/`) had four lenses: code, prereg, fragility and adversary.
- All four lenses returned findings.
- 2 of the 50 started verifiers finished. Both rated their finding real.
- The completeness critic did not finish, because of repeated usage limits.

So most findings were not adversarially verified. Each one was handled anyway, as shown below.

| Finding | Handling |
|---|---|
| The first builder cycle had no anchor to the registered rows on 11-17 … 11-24 (fragility, blocks) | `DATA_OVERLAP` stop added (section 3) |
| `PYTHONOPTIMIZE` strips the assert-based refusals (fragility, adversary; verified real) | `arms.py` and `cycle.py` refuse under `-O`, and `run_cycle.sh` unsets it |
| Cycle 0 runs only once (adversary, prereg; verified real) | Section 0 and 8 say a failed cycle 0 voids v3; `run_cycle.sh` refuses N ≥ 1 without a baseline |
| The preregistration was not in the snapshot or the baseline (code, prereg, fragility, adversary) | The snapshot holds the prereg; a `PREREG` stop applies to later cycles |
| Folder and id checks (code) | Id regex, increasing ids and refusal of odd entries, in both `run_cycle.sh` and `cycle.py` |
| Dry runs on forward data (adversary) | Smoke asserts its data ends by 2026-12-07; `run_cycle.sh` refuses pre-T0 data for N ≥ 1 |
| Environment detail (fragility) | Distribution list and interpreter flags recorded |
| Stream invariants were checked only by a probe (prereg) | `STREAM` stop in every cycle |
| Wording (several) | Sunday rows, shift dates, HistData start, the 2023 band, vendor of each row figure, source swap, 634 vs 622 weeks, runbook (calendar, disk-full recovery, files outside the round, raw-folder care, a not-verified list) |

**Correction to v2's NOTES section 9.** It says every nit was "handled in v3". Two fork nits were only documented:
- the shift check compares the fork with itself;
- the fork raises `ValueError` when the end is more than one day before the start.

v3 section 2a now states both. v2's files are not edited again.

## 3. After registration

| Time (ICT) | Step | Output |
|---|---|---|
| 14:00 | Final smoke. The first try failed: `KeyError: C22_RESEARCH`, because the env script was not sourced. The second try failed: `ModuleNotFoundError: entry_exit_26b8`, because the venv and `C22_D8_REPO` were missing. The third, with `c22_env.sh` sourced, passed **59/59**. The failed tries wrote only to scratch (`v3-smoke-final2`) and used no cycle id. | scratch `v3-smoke-final3`, `v3-smoke-final3.log` |
| 14:02:57–14:03:11 | **Real cycle 0** via `bash scripts/run_cycle.sh 0`. `PARITY OK`. No stops. Status `NO_FORWARD_DATA` for all 16 rows. | `results/cycle-000/`, `results/ledger.csv` |
| 14:03:24 | `power.py` with `NUMBA_CACHE_DIR` set to the round's `.numba-cache`. Both files are byte-identical to v2's. | `results/design/` |
| after | Reproduction in scratch (`v3-rerun`): parity, cycle 0 through the override file with the registered dates, and power. | see section 4 |

**Cycle 0 result.**
- Data END 2026-11-24 01:00 UTC.
- Source `registered-f2f3-validate-20261124`.
- `code_sha256` `920505110ec9426ad46ef349cc6745f76d4bfb9b776b6e85eb4c0e4734c6e553` (97 files).
- `parity_code_sha256` `11d493e7dc6945b105a661389d2b163eb46db0873a804cc6b08740451c60577e`.
- `code_snapshot_sha256` `1e55029c90b9ad819177422a55f614880f595a74cbb4d01d9458f09d160b37df`.
- `ledger_sha256_after` `4ac6b5993ad58a7861e1f9a91227fc141e7eb1900609574999f503188eb5dbfc` (16 rows).
- `parity.json` is byte-identical to the final smoke's.

## 4. Reproduction

- `parity.json`, `code-snapshot.tar`, `power_by_year.csv` and `power_summary.json` are byte-identical (`cmp`).
- `invariants.json` differs only in `environment.numba_cache_dir`, which is the scratch path.
- `cycle.json` differs only in `run_utc`, `smoke`, `environment.numba_cache_dir` and `ledger_sha256_after`.
- The 16 ledger rows differ only in `run_utc`.

Hashes are in `REPRODUCTION.sha256`.

## 5. Files written outside this round

Since registration, a search of the research tree found new files only in `5751-drawdown-attribution-20261206/`, which is another session's round. This round wrote nothing outside its folder except the session scratchpad. Numba caches went to `.numba-cache` inside this round.

## 6. Known gaps (`ยังไม่ยืนยัน`)

- The real Dukascopy 2026-11-22 file has never gone through the builder and a cycle.
- Dukascopy row counts on forward early-close days are not known.
- Most v3 review findings were not adversarially verified, because of usage limits. Probe numbers quoted from review agents and not rerun here are illustrative only.
- The box mirror of `docs/C22-OPERATIONS-PROCESS.md` was not updated from this session.
