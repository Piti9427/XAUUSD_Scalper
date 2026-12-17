# 2026-12-17 — Multi-regime loop tune, iteration 0

Research only. No live order path, Oracle deployment, or 5751 config change.

- Added `scripts/research/loop_tune/` for a preregistered trend, range, and compression grid plus a shared-guard router.
- In-sample selection is 2015–2019 train only. Walk-forward years 2018–2020 are a stability check. OOS is 2021–2026. Holdout is 2011–2014. The selector rejects any other year tuple.
- Costs are the pinned Exness XAUUSDm scenario set (spread 0.24 / stress 0.36, slippage 0.10 on entry and stop or time exit, TP limit slippage 0, commission 0, buy swap -467.9 and -476.0 plus drift -602.4, sell swap 0). A cheaper scenario cannot be constructed.
- Price bytes stay on Market-Data-Lab revision `922f83a60cc574e7395fb27397077288055a1ef6`. `scripts/research/data.py` and `scripts/research/strategies.py` were not edited.
- The cloud environment has no M1 cache. This change records no performance metrics.
- The router trend leg accepts only an H4 spec, and only when that signal's close is the decision timestamp. An H1 trend winner does not route.
- A `DAILY_STOP` exit halts the rest of that UTC day even when the trade net versus entry is positive.
- Operator commands and pass rules: `docs/research/LOOP_TUNE.md`.
