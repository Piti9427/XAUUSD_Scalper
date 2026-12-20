# fix-red-tests

| Time (ICT) | Change | Verification and scope |
| --- | --- | --- |
| 2026-12-20 14:37 | Updated offline tests for the existing Demo review, swap-warning and midnight reconstruction contracts. Replaced local-only inputs with synthetic fixtures and pinned synthetic outputs. Added Numba and PyArrow to development requirements with owner approval. Made historical R32/R33 integrations opt-in. | Python 3.10 and 3.11 passed compilation, dependency checks, Ruff lint and formatting, 248 focused compatibility tests and all five Scrutinize cases. Full discovery and CI results belong on the PR. No runtime, strategy, risk, release, VM or box changes. No historical price access or campaign runs. |

See [lessons](LESSONS-codex.md) and the separate [boolean swap input proposal](PROPOSAL-codex.md).
