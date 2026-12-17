# Deviations and limitations

The signal definitions and date boundaries were applied as preregistered. The missing-implementation test failed first, and four synthetic regression checks passed after implementation. An independent prefix replay confirmed identical decision-time fields on all 878 setups before 2018; the later IFVG diagnostic was excluded from this equality check because its observation window may cross a prefix boundary.

This is a Bid-bar signal coverage audit. Its strict Breaker proxy uses a single internal pivot candle, and its DOL diagnostic measures geometric distance to a prior UTC day's extreme. Its filter counts involve overlapping subsets of one starting set. The originating setup, a later inversion close, an executed trade and a profitable trade are different observations. The audit did not model fills, executable quotes, P&L or cost qualification.
