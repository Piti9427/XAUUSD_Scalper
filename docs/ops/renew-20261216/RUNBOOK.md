# C22 5751 renewal runbook - 16 Dec 2026 (prepared 15 Dec 2026 ~19:25 ICT, NOT run)

Scope: same-release 168 h renewal of the execution review + cost policy for the live 5751 Demo sender only
(account 434295529, XAUUSDm, release selected-24f6df0a526759a5, candidate 98d2a6ae846ae160, magic 22261025).
No strategy, release, lot, risk, daily-stop, F3 or cooldown change. The kit never closes or modifies positions and never sends orders.
Owner approval: `owner-renew-approval-20261216.txt` (Pitiii, answer card in the Jacopo chat, 15 Dec ~19:14 ICT).

Current review/policy: approved 2026-12-09T00:47:50.737568Z, expires **2026-12-16T00:47:50.737568Z = 07:47:50 ICT 16 Dec**.

## Files
- VM kit: `~/c22-demo/state/staging-5751-20261216/renew-v6-5751/` (go-renew-v6.sh refuses any folder not named `staging-5751-*/renew-v6-5751`, so the folder is `staging-5751-20261216`, not `staging-renew-v6-20261216`).
- VM: `staging-5751-20261216/owner-renew-approval-20261216.txt`, `staging-5751-20261216/preflight.sh` (read-only).
- Box: `/workspace/c22-renew-20261216/`: `build_sources.py`, `run-renewal.sh`, `preflight.sh`, owner file, `vm-staging-copy/` (kit copy + preflight log), `draft/` (15 Dec draft sources + fetched pages), `logs/`.
- Kit MANIFEST sha256 (file itself): edff98f52ce3165c701915ca217305cb1b476f68695b03fa545c841ccac35547.

## What changed vs the 9 Dec copy (staging-5751-20261209/renew-v6-5751)
- `v6/renewal_transition_v6.py`: PREVIOUS_CUTOFF 2026-12-02T00:17:57.486449+00:00 -> 2026-12-09T00:47:50.737568+00:00; PREVIOUS_SWAP_LONG -434.4 -> -467.9; PREVIOUSLY_AUDITED_NATIVE_IDS unchanged (same 20 ids, = 9 Dec provenance; no new native openings since 30 Nov), comment only.
- `v6/mkdecision_v6.py`: allowed_spec_change.from -434.4 -> -467.9 (and the print line); NEW fail-closed guard: the probe swap_long must be inside the kit band around -467.9 (swap_guard.swap_within_band, adverse 10 / favourable 25 points, 10% cap => accepted -477.9 ... -442.9) and swap_short must be 0.0. If not, the decision is not written and go-renew restores the old review/policy ("decision build failed"). Reason: the go script itself only classifies swap drift (SWAP-WARN release) and would otherwise renew with any reading; the approval names no swap value.
- `MANIFEST.sha256` regenerated for those two files (9 Dec copy kept as MANIFEST.sha256.orig-20261209). All other kit files byte-identical to 9 Dec (go-renew-v6.sh, build_candidate_v6.py, probe_template.py, cohort.py, harvest_readings.py, swap_guard.py, dryrun_check.py). `v6/g2_check.py` is still absent (inherited; prints "G2 WARN informational", does not hold).
- No expiry or review file was hand-edited; the kit builds them from the probe.

## Step A - fresh sources.json (on the box, within 6 h before the run; kit limit 24 h)
Plain curl gets HTTP 403 / an empty JS shell for these pages, so use the Grok Bot `webFetch` tool for all three URLs, save the markdown, then build:
1. TS cell: `webFetch` https://www.exness.com/standard-accounts/ , https://get.exness.help/hc/en-us/articles/360014709151-About-swap , https://get.exness.help/hc/en-us/articles/4405235684498-Instrument-trading-hours ; `writeFile` them to `/workspace/c22-renew-20261216/morning/{tariff,swap,calendar}.md`.
2. `python3 /workspace/c22-renew-20261216/build_sources.py /workspace/c22-renew-20261216/morning/sources.json /workspace/c22-renew-20261216/morning/tariff.md /workspace/c22-renew-20261216/morning/swap.md /workspace/c22-renew-20261216/morning/calendar.md`
   - must print `SOURCES_OK ...`; any `FETCH_FAIL`/`CLAIM_MISSING` => stop, do not run (fails closed).
   - Fallback if webFetch fails for the two help articles: pass only TARIFF.md; the script reads those articles from the help centre's public JSON with curl (HTTP 200 from the box on 15 Dec).
   - If 16.12.2026 shows as a listed holiday, stop and report (needs owner review).

## Step B - the single run command (box)
```
bash /workspace/c22-renew-20261216/run-renewal.sh --go /workspace/c22-renew-20261216/morning/sources.json
```
It uploads sources.json (refuses one older than 6 h), waits for the next allowed slot (max 20 min), runs `preflight.sh --window` on the VM, then starts the kit detached (setsid/nohup, so an SSH drop cannot strand a stopped sender) and follows the log. Equivalent kit command on the VM (what it runs):
```
cd ~/c22-demo/state/staging-5751-20261216 && bash renew-v6-5751/v6/go-renew-v6.sh renew 24f6df0a526759a5 $PWD/renew-v6-5751/expected-cohort.json $PWD/owner-renew-approval-20261216.txt
```
Read-only rehearsal any time: `bash /workspace/c22-renew-20261216/run-renewal.sh --check <sources.json>` (no window check, changes nothing live).

## Timing
- Allowed by approval + rules: 06:10-06:45 or 07:15-07:47 ICT. Kit hard aborts: 04:45-06:10 ICT (21:45-23:10 UTC), 06:50-07:10 ICT (23:50-00:10 UTC), and unless minute%15 is 1-4. run-renewal.sh slots: **06:16-06:18**, 06:31-06:33, 07:16-07:18, 07:31-07:33 ICT.
- Recommendation: start Step A ~06:05, Step B so it fires at **06:16 ICT**. Evidence: on 10 and 14 Dec the journal showed quote_stale until 23:00 UTC (06:00 ICT), armed_trial_new_closed_m15_required 06:00-06:15, then WAIT from 06:15 ICT; the probe reads account/spec/history (not quotes) and the journal gate only needs flat + journal age < 120 s. 06:16 leaves the 06:31 and 07:16 slots for a retry after a transient abort, before the 07:47:50 expiry. 07:16 is not safer, only later, and leaves one retry (07:31).
- Caveat (ยังไม่ยืนยัน): Exness lists brief daily maintenance at 23:20 UTC (06:20 ICT) for Cent/Trial servers. Whether this demo server is affected is unverified; on 10 and 14 Dec the journal showed no block at 06:20. The probe finishes ~06:16:15 and the sender restarts ~06:17:50, so a pause would mainly show in the 90 s watch; if the run restores, retry at 06:31.

## Pre-checks (all done by preflight.sh; must all PASS)
flat (kv active None, last_result observed_positions 0) and journal age < 120 s; last_result not quote_stale; services active (c22-selected-execution, c22-selected-terminal, mt5-ap-lock, mt5-ap-watchdog.timer, c22-trade-notify) with NRestarts shown; sender WorkingDirectory = release 24f6; TCP to 52.221.81.217:443; kit MANIFEST; release.sha256; cohort == expected; owner file present; journal swap_long observation inside the band around -467.9 and swap_short 0.0; live pointers = 9 Dec renewal; live policy reviewed_utc/swap == kit constants; audited ids == 9 Dec provenance; sources.json hosts + fresh; offline dry build (9 Dec evidence replayed, see below). In --window mode also the time window and minute%15.

## Reading the result
- Success: log ends with `RENEWED /home/ubuntu/c22-demo/releases/selected-24f6df0a526759a5 review=/home/ubuntu/c22-demo/preparation/selected-review-renewal-v6-<T>`, preceded by `BUILT ... approved <now> expires <now+168h>`, `kv review sha == installed: True`, `execution_review: {'status': 'VALID', ...}`. run-renewal.sh prints `RESULT: RENEWED` (exit 0).
- `ABORT: ...` before "stopping sender": nothing was changed (exit 3). Fix the cause; retry at the next slot if transient.
- `RESTORE: <reason>` + `restored: ActiveState=active ...`: the old unit/review/policy pointers were put back and the sender restarted (exit 4). Old review still expires 07:47:50 ICT. "decision build failed" right after PROBE_SWAP outside -477.9...-442.9 or swap_short != 0 => do NOT retry; needs a new owner approval. "renewal build failed" => spec other than swap changed, audit or freshness failed => do not retry without diagnosis.
- No final line within ~10 min => `RESULT: UNKNOWN`: check the VM immediately (systemctl status c22-selected-execution, readlink of the two pointers).

## Post-checks (read-only, after RENEWED)
- New expiry = approved + 168 h, e.g. a 23:16:xx UTC 15 Dec run => expires ~2026-12-22T23:16Z = ~06:16 ICT 23 Dec (state both UTC and ICT).
- `execution_review.status VALID`, code review_valid, policy_due CURRENT.
- `systemctl show c22-selected-execution -p ActiveState,NRestarts` = active / 0; terminal active.
- last_result back to WAIT or an expected gate (armed_trial_new_closed_m15_required until the next M15 close, macro_latest_h4_incomplete 06:00-11:10 ICT).
- `ss -tnp | grep 52.221.81.217:443` present; mt5-ap-lock active; mt5-ap-watchdog.timer active.
- policy swap_long = the probe value; review pointer = new preparation dir.
Then append changelog rows (box mirror + PENDING_MAC_SYNC or Mac) and report to Jacopo.

## Abort / restore behaviour (go-renew-v6.sh)
Every failure after "stopping sender" calls restore(): stop sender, swap the review/policy symlinks back to the previous targets (saved in pointers.before-<T>; unit copy in unit.before-<T>), start the sender, wait 30 s, print state. The unit file itself is never modified by a renew. The 9 Dec kit and live files are untouched by this preparation.

## Tonight's verification (15 Dec 19:20-19:22 ICT)
- `preflight.sh`: PREFLIGHT_OK (all PASS); flat, review VALID (DUE_24H), journal swap_long observed -476.0 (WITHIN_BAND, -8.1 points, 1.9 points from the adverse edge), swap_short 0.0.
- Offline dry build: mkdecision + build_candidate_v6 with the 9 Dec broker evidence and 9 Dec sources replayed at NOW 2026-12-09T00:50:00Z against the current live policy/review => `BUILT ... audit PASS_NATIVE_POSITIONS_AUDITED_UNDER_PREVIOUS_POLICY` (20 ids). Output only in staging-5751-20261216/preflight-*/build, never installed.
- Band guard: a fake -480.0 reading made mkdecision fail (no decision written) => restore path.
- NOT run: dryrun_check.py (live ExecutionReview needs numpy, present only in the sender's Wine Windows Python; not started next to the live terminal). The probe itself has no dry mode (needs the sender stopped). record-only mode stops the sender, so it was not run.
- Draft sources.json (15 Dec 12:19 UTC) built and parsed: tariff no commission, min lot 0.01, max 200/60, XAUUSD night 200 lots; swap page updated 30 Nov 2026 03:18, 22:00 GMT+0 winter, metals triple Wednesday; calendar page updated 14 Dec 2026 12:57, December holidays 25/28/31 Dec, 16 Dec not listed. Numeric swap and contract specs are not on these pages; they come from the probe.
