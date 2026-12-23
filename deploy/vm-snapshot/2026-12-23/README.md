# VM snapshot 2026-12-23: live release 5751

Read-only copy of the live sender release on the Oracle VM, taken 2026-12-23 04:56:24 UTC (11:56 ICT). Nothing here is deployed from the repo, and no file was edited.

- `release/selected-24f6df0a526759a5/`: the exact live release (strategy `c22-5751`, contract `98d2a6ae846ae160`), live since 2026-12-02 07:33 ICT.
  - `release.sha256` checks out: 89/89 OK on the VM and again on this copy.
  - The 24 `source_hashes` in `config/c22-selected-demo.json` match these files.
  - sha256 of `release.sha256`: `d83eec5365bdc87b836ddcf0bf036e94890ee1fbb0762af88344d9634b914baa`.
  - Strategy source: `scripts/c22_selected/s5751.py`.
  - Excluded: the `data` symlink and `__pycache__`.
- `SNAPSHOT.sha256`: sha256 of every file in `release/`.
- No secrets. No env file was copied. The units carry only empty `DEMO_TELEGRAM_*=` placeholders.
- Not captured: VM tooling and systemd drop-ins (see `../2026-11-17/vm-tooling/` for the older copy).

The working tree under `scripts/` still holds the earlier ff17 source. It is **not** the live strategy.

**Open question:** `docs/research/daytrade-5751-20261215/REPORT.md` cites a live module with sha256 `e1ce5a39...`. The live file is `d3027523...`. The difference has not been explained.

**Verify this copy**

```bash
cd deploy/vm-snapshot/2026-12-23/release/selected-24f6df0a526759a5 && sha256sum -c release.sha256
```
