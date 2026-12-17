# Multi-regime loop tune (iteration 0)

Research harness only. It does not place orders, read the live Oracle host, or modify the live 5751 deployment.

The live C22 5751 identifiers (`selected-24f6df0a526759a5`, candidate `98d2a6ae846ae160`, `research_key 57511fc5eecd32d5`) are stored as external context. This code does not recompute them and does not emit them as a results row. `trend_h4_donchian55` is a new research benchmark, not that live strategy.

## Pins

- Source: `scripts/research/data.py` revision `922f83a60cc574e7395fb27397077288055a1ef6`. Every cached CSV needs a matching `.source.json` whose URL contains that revision and whose SHA-256 matches the bytes. A hash miss is `SOURCE_PIN_FAIL` and writes no metrics.
- Prices are the pinned bid/ask midpoint. The Exness spread below replaces the source spread. Incomplete M1 hours and H4 blocks are dropped, not forward-filled. H4 and D1 files are not a substitute for M1, because stops are simulated on M1.
- Spread 0.24, stress 0.36. Slippage 0.10 on entries, stops, daily-stop flats, and end-of-window exits. Take-profit is a limit with slippage 0. Same-bar stop and target collisions resolve to the stop. A gap through the target fills at the target.
- Commission 0. Buy swap points -467.9 and -476.0 are both required. Drift -602.4 is stress. Sell swap is 0. No Wednesday triple swap is applied; that clock is not in the pinned policy. Rollover is the UTC date change, not a verified Exness server midnight.
- Point size 0.001, contract 100 oz, lot minimum and step 0.01. These broker fields are assumptions. Execution review stays `INCONCLUSIVE` and live promotion stays `BLOCKED` until a terminal snapshot confirms them.
- Account: 400 USD at the start of every window, 10% risk cap sized through stop distance plus stop slippage, lot step floored, 10% daily stop on marked equity, F3 (one losing close per UTC day), 30-minute cooldown, 480-minute post-loss wait, one position. A daily-stop liquidation halts new entries for the rest of that UTC day even when the closed trade's net versus entry is positive.

Selection uses only `base_4760` (spread 0.24, buy swap -476.0) on the 2015–2019 train. 2010 is indicator warmup and is not scored. Walk-forward test years are 2018, 2019, and 2020, each reset to 400 USD. They do not change the winner. OOS is 2021 through the last pinned bar (the source ends August 2026; the manifest records that end and does not invent September–December). Holdout is 2011–2014, scored once after the winner exists.

## Iteration 0 grid

Selectable trend specs: `trend_h4_donchian55` (no regime filter), `trend_h4_donchian55_eff35`, `trend_h4_donchian20_eff35`, `trend_h1_ema20_50_eff35`.

Selectable range specs: `range_h1_sma20_ext15`, `range_h1_rsi14`. They trade only when H1 efficiency is below 0.25.

Selectable compression specs: `squeeze_h1_r07_n20`, `squeeze_h1_r07_n12`. The break is armed only after the previous bar was compressed.

Non-selectable names are the preregistered neighbors. A neighbor ring passes only when more than half of them have train net above 0 and profit factor above 1. The winner is not replaced by a neighbor.

`router_v1` uses the three family winners. At an H1 close it reads the last closed H4 efficiency. Efficiency at or above 0.35 takes only an H4 trend signal that closes on that timestamp. An H1 trend winner is scored in the trend family and does not feed the router trend leg. Otherwise an active H1 squeeze break is next. Otherwise efficiency below 0.25 can take the range signal. A trend regime does not fall through into range.

Rank on the train window: median calendar-year net, total net, profit factor, trade count, lower max drawdown, then name. Null profit factor sorts last, not as infinity.

## Research gate

A family passes only when all of the following are true on measured rows:

- OOS `base_4760`: at least 100 trades, profit factor at least 1.25, net above 0, max drawdown at most 100 USD, and no calendar year contributes more than 70% of positive OOS net.
- OOS `base_4679`, spread stress 0.36, swap drift -602.4, and the joint stress each have net above 0 and profit factor at least 1.0.
- The same cost scenarios pass on the 2011–2014 holdout.
- At least two of the three walk-forward years have net above 0.
- The neighbor rule above passes. The router passes that clause only when every component ring passes.

Missing scenarios fail. They are not treated as zero and they are not skipped. `live_promotion` remains `BLOCKED` on a research pass.

## Commands

From the repository root, with the pinned cache directory (this path is gitignored):

```bash
python3 -m scripts.research.loop_tune.run \
  --cache data/research/market-data-lab-xauusd-m1 \
  --output data/research/loop-tune-iter0 \
  --download
```

`--download` calls `scripts.research.data.acquire` for 2010–2026 and writes `xauusd_{bid|ask}_m1_{year}_{month:02}.csv` plus `.source.json`. 2026 has eight months. Omit `--download` when those files and metadata are already present.

Exit 0 writes `COMPLETE` last, plus `comparison.csv`, `manifest.json`, `preregistration.json`, `iteration-log.jsonl`, and `trades/`. Exit 2 writes `DATA_ABSENT.json` and no performance columns. Exit 3 writes `SOURCE_PIN_FAIL.json`. The output directory must not already exist.

Unit tests, without a cache:

```bash
python3 -m unittest tests.test_loop_tune
```

## Extending the loop

Add a new iteration id. Pin `GRID_HASH` and `COST_HASH` from iteration 0 via `assert_valid_extension`. Do not edit the iteration 0 grid, the cost allow-list, or the sample windows after any measured run. The next useful iteration is the first measured one: run the command above, then read `comparison.csv`. Do not add parameters from an unmeasured hypothesis about win rate.
