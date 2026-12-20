"""R32 prefix-invariance harness, parametrized on the signal function under test.

For each cutoff T, every input frame (both priced pairs, both signal-only pairs and gold) is
modified on rows with open >= T: prices x1.35, prices x0.65, or rows deleted. Every order whose
signal bar opened before T (entry <= T) must be identical: entry time, side, stop and target.
A deliberately leaking fixture must be flagged, so the harness cannot pass vacuously.
"""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
import pandas as pd

from . import r32_signals as S
from .harvest_r29_data import ROOT, load_window
from .weekly_challengers import split_bounds

KIT = ROOT.parent / "c22-weekly-loop-tune"
CUTOFFS = tuple(
    pd.Timestamp(x, tz="UTC")
    for x in (
        "2018-06-15 12:00",
        "2018-06-14 13:00",
        "2015-07-01 06:00",
        "2016-01-01 00:00",
        "2017-01-01 00:00",
        "2019-01-01 00:00",
        "2020-01-01 00:00",
        "2020-06-30 21:00",
        "2018-10-29 00:00",
        "2017-03-15 03:00",
        "2017-03-15 07:00",
        "2016-11-09 23:00",
    )
)
MODES = ("x1.35", "x0.65", "delete", "one_bar", "insert", "spike")


def perturb(frames, cut, mode):
    out = {}
    for k, f in frames.items():
        g = f.copy()
        late = g.index >= cut
        if mode == "delete":
            g = g.loc[~late]
        elif mode == "one_bar":
            g.loc[g.index == cut, ["open", "high", "low", "close"]] *= 1.5
        elif mode == "spike":
            g.loc[late, "high"] *= 3.0
            g.loc[late, "low"] *= 0.3
        elif mode == "insert":
            # Fabricated bars in every missing hour of [cut, cut + 72h). Test input only.
            hours = pd.date_range(cut, cut + pd.Timedelta(hours=71), freq="h")
            new = hours.difference(g.index)
            if len(new):
                ref = g.loc[g.index < cut].close.iloc[-1] if (g.index < cut).any() else 1.0
                px = ref * 1.3
                add = pd.DataFrame({"open": px, "high": px * 1.001, "low": px * 0.999,
                                    "close": px}, index=new.as_unit("ns"))
                g = pd.concat([g, add]).sort_index()
        else:
            m = 1.35 if mode == "x1.35" else 0.65
            g.loc[late, ["open", "high", "low", "close"]] *= m
        out[k] = g
    return out


def prefix_orders(pair, feats, cfg, scale, lo, hi, cut, side_fn=None):
    """Orders whose signal bar opened strictly before the cutoff."""
    if side_fn is None:
        side = S.raw_side(pair, feats, cfg.family, cfg.params, scale)
    else:
        side = side_fn(pair, feats)
    s = S.gated(pair, feats, side, cfg.window, cfg.regime, lo, hi)
    s = s[s.index < cut]
    return S.orders_from(pair, feats, s, cfg, scale)


def same(a, b):
    if len(a) != len(b):
        return False
    return all(np.array_equal(a[k], b[k]) for k in ("t", "side", "sl", "tp"))


def check(frames, cfgs, scales=(1.0,), cutoffs=CUTOFFS, modes=MODES, pairs=S.FX4,
          side_fn=None):
    """Return a list of violations (empty means invariant) and the number of cases checked."""
    lo, hi = split_bounds("is")
    base = S.features(frames)
    violations, cases = [], 0
    for cut in cutoffs:
        for mode in modes:
            feats = S.features(perturb(frames, cut, mode))
            for cfg in cfgs:
                for scale in scales:
                    for pair in pairs:
                        a = prefix_orders(pair, base, cfg, scale, lo, hi, cut, side_fn)
                        b = prefix_orders(pair, feats, cfg, scale, lo, hi, cut, side_fn)
                        cases += 1
                        if not same(a, b):
                            violations.append((str(cut), mode, cfg.key, scale, pair))
    return violations, cases


def leaking_side(pair, feats):
    """Fixture with a classic leak: the UTC day's final close. The harness must flag it."""
    f = feats[pair]
    last = f.groupby("day").close.transform("last")
    return np.sign(last - f.close).fillna(0).astype(int)


def unique_signal_configs():
    seen, out = set(), []
    for c in S.configs():
        if c.signal_key() not in seen:
            seen.add(c.signal_key())
            out.append(c)
    return out


def _job(args):
    cut, mode, idx, scales = args
    frames, *_ = load_window(KIT)
    cfgs = unique_signal_configs()
    return check(frames, [cfgs[i] for i in idx], scales=scales, cutoffs=(cut,), modes=(mode,))


def run(out, workers=10):
    from concurrent.futures import ProcessPoolExecutor

    frames, *_ = load_window(KIT)
    cfgs = unique_signal_configs()
    allidx = list(range(len(cfgs)))
    rng = np.random.default_rng(32)
    sub = sorted(int(i) for i in rng.choice(len(cfgs), 60, replace=False))
    jobs = [(c, m, allidx, (1.0,)) for c in CUTOFFS for m in MODES]
    jobs += [(c, m, sub, (0.8, 1.2)) for c in CUTOFFS[:2] for m in MODES[:3]]
    violations, cases = [], 0
    with ProcessPoolExecutor(workers) as ex:
        for v, n in ex.map(_job, jobs):
            violations += v
            cases += n
    leak_cfg = S.Config("OXT", (("confirm", 0), ("k", 2.0)), "both", "all", 1.0, 1.0)
    lv, ln = check(frames, [leak_cfg], cutoffs=CUTOFFS[:2], modes=("x1.35", "x0.65"),
                   side_fn=leaking_side)
    result = {
        "cases": cases,
        "violations": violations,
        "leak_fixture_cases": ln,
        "leak_fixture_flagged": len(lv) > 0,
        "leak_fixture_violations": len(lv),
        "cutoffs": [str(c) for c in CUTOFFS],
        "modes": list(MODES),
        "signal_variants": len(cfgs),
        "scale_subset": sub,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "causality.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    ap = ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "runs/weekly-harvest-r32-20261219/preflight")
    r = run(ap.parse_args().out)
    print({k: (len(v) if k in ("violations", "scale_subset") else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
