"""Research-only 5751 checkpoint exits. See PREREGISTRATION.md."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
SPEC = hashlib.sha256((HERE / 'PREREGISTRATION.md').read_bytes()).hexdigest()
assert SPEC == (HERE / 'PREREGISTRATION.sha256').read_text().split()[0]
assert os.environ.get('C22_DATA', 'main') == 'main'
RESEARCH = Path(os.environ['C22_RESEARCH'])
sys.path.insert(0, str(RESEARCH / 'enhance-round2-20261202/scripts'))
import ecore as engine

START_YEAR = 2018
MINUTE = 60_000
HOUR = 60 * MINUTE
EMBARGO = 15 * engine.DAY
SWAPS = ('base', 'x2')
BASELINE = '5751'


def checkpoint(base, hours):
    """Build observable features and matching exit-now counterfactuals."""
    time = engine.t1
    m15_end = np.flatnonzero(engine.last)
    wanted = base.ts + hours * HOUR
    end_pos = np.searchsorted(time[m15_end] + MINUTE, wanted)
    end = m15_end[end_pos.clip(max=len(m15_end) - 1)]
    decision = time[end] + MINUTE
    eligible = (decision >= wanted) & (decision < wanted + 15 * MINUTE)
    eligible &= (base.tx >= decision) & (end < len(time) - 1)
    force_at = np.full(len(base.ts), 2**62, dtype=np.int64)
    force_at[base.order[eligible]] = decision[eligible]
    short = engine.build(tf=force_at)
    for key in ('ts', 'en', 'RR', 'sg', 'i', 'd', 'order', 'mult'):
        np.testing.assert_array_equal(getattr(short, key), getattr(base, key))
    for key in ('tx', 'pnl', 'ng'):
        np.testing.assert_array_equal(getattr(short, key)[~eligible], getattr(base, key)[~eligible])
    assert np.all(short.tx[eligible] >= decision[eligible])
    assert np.all(short.tx <= base.tx)

    features = np.zeros((len(base.ts), 5))
    for k in np.flatnonzero(eligible):
        j = end[k]
        fill = np.searchsorted(time, base.ts[k])
        prior = np.searchsorted(time, time[j] - HOUR, side='right') - 1
        assert fill <= prior < j and time[j] < decision[k]
        side, entry, risk = base.d[k], base.en[k], base.RR[k]
        offset = engine.W.SP if side == -1 else 0.0
        high = engine.H[fill:j + 1].max() + offset
        low = engine.L[fill:j + 1].min() + offset
        close = engine.C[j] + offset
        favorable, adverse = (high, low) if side == 1 else (low, high)
        features[k] = (
            side, side * (close - entry) / risk,
            side * (favorable - entry) / risk,
            side * (adverse - entry) / risk,
            side * (engine.C[j] - engine.C[prior]) / risk,
        )
    assert np.isfinite(features[eligible]).all()

    buy, sell = engine.SW['base']
    swap_rate = np.where(base.d == 1, buy, sell)
    uplift = ((short.pnl - base.pnl) + (short.ng - base.ng) * swap_rate) / base.RR
    return decision, eligible, features, short, uplift


def set_exits(stream, alternate, mask):
    for key in ('tx', 'pnl', 'ng'):
        getattr(stream, key)[mask] = getattr(alternate, key)[mask]


def editable_stream(base):
    stream = copy.copy(base)
    for key in ('tx', 'pnl', 'ng'):
        setattr(stream, key, getattr(base, key).copy())
    return stream


def fit_policies(base, folds):
    policies = {}
    info = []
    decisions = {}
    for hours in (2, 8):
        decision, eligible, features, alternate, uplift = checkpoint(base, hours)
        for kind, width in (('rule', 0), ('ridge-state', 2), ('ridge-path', 5)):
            name = f'{kind}-{hours}h'
            actions = np.zeros(len(base.ts), dtype=bool)
            for year, (start, end) in folds.items():
                fold = (base.ts >= start) & (base.ts < end)
                test = eligible & fold
                train = eligible & (decision < start - EMBARGO)
                train &= (np.maximum(base.tx, alternate.tx) + MINUTE < start - EMBARGO)
                if kind == 'rule':
                    actions[test] = features[test, 1] < -0.25
                elif train.sum() >= 40 and test.any():
                    model = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
                    model.fit(features[train, :width], uplift[train].clip(-3, 3))
                    actions[test] = model.predict(features[test, :width]) > 0.10
                info.append(dict(policy=name, year=year, candidates=int(fold.sum()),
                                 eligible=int(test.sum()), train=int(train.sum()),
                                 candidate_actions=int((actions & test).sum())))
            stream = editable_stream(base)
            set_exits(stream, alternate, actions)
            policies[name] = stream
            decisions[name] = (actions, decision)
    return policies, decisions, info


def metrics(replay):
    return dict(net=float(replay['net'].sum()), mdd=float(replay['mdd']),
                mdd_pct=float(replay['mddp'] * 100), n=len(replay['net']))


def earlier_scores(policies, folds):
    scores = {}
    for year, (start, end) in folds.items():
        if year == max(folds):
            break
        for name, stream in policies.items():
            for swap in SWAPS:
                replay = engine.run(stream, start, end - EMBARGO, swap=swap)
                assert np.all(replay['tx'] + MINUTE < end), (name, year, 'label crosses fold')
                scores[year, name, swap] = metrics(replay)
    return scores


def choose(scores, names, past):
    if len(past) < 2:
        return BASELINE

    def score(name, swap):
        rows = [scores[year, name, swap] for year in past]
        return sum(row['net'] for row in rows), max(row['mdd'] for row in rows)

    incumbent = {swap: score(BASELINE, swap) for swap in SWAPS}
    ranked = []
    for name in names:
        candidate = {swap: score(name, swap) for swap in SWAPS}
        gains = [candidate[swap][0] - incumbent[swap][0] for swap in SWAPS]
        if min(gains) > 1e-9 and all(candidate[s][1] <= incumbent[s][1] + 1e-9 for s in SWAPS):
            ranked.append((-min(gains), name))
    return min(ranked)[1] if ranked else BASELINE


def compare_trades(baseline, policy, year, swap, name):
    left = dict(zip(baseline['k'], zip(baseline['tx'], baseline['net'], strict=True), strict=True))
    right = dict(zip(policy['k'], zip(policy['tx'], policy['net'], strict=True), strict=True))
    for k in sorted(left.keys() | right.keys()):
        bt, bn = left.get(k, (None, 0.0))
        pt, pn = right.get(k, (None, 0.0))
        if bt is None:
            outcome = 'new'
        elif pt is None:
            outcome = 'displaced'
        elif bt != pt or abs(bn - pn) > 1e-9:
            outcome = 'changed'
        else:
            continue
        yield dict(policy=name, period=year, swap=swap, candidate=int(k), outcome=outcome,
                   baseline_exit_ms=bt, policy_exit_ms=pt, baseline_net=bn, policy_net=pn, delta=pn - bn)


def main(out):
    base = engine.build()
    a, z = engine.CONT['2024-26']
    reference = metrics(engine.run(base, a, z))
    assert (round(reference['net'], 2), round(reference['mdd'], 2), reference['n']) == (3194.21, 125.30, 107)
    print('parity', reference, flush=True)
    folds = {year: dates for year, dates in engine.FOLDS.items() if year >= START_YEAR}
    policies, decisions, training = fit_policies(base, folds)
    policies[BASELINE] = base
    scores = earlier_scores(policies, folds)
    selected = editable_stream(base)
    selections = []
    for year, (start, end) in folds.items():
        name = choose(scores, policies, [past for past in folds if past < year])
        mask = (base.ts >= start) & (base.ts < end)
        set_exits(selected, policies[name], mask)
        selections.append(dict(year=year, policy=name))
    policies['adaptive'] = selected

    rows, differences = [], []
    for period, (start, end) in {**folds, 'continuous-2024-26': (a, z)}.items():
        for swap in SWAPS:
            incumbent = engine.run(base, start, end, swap=swap)
            for name, stream in policies.items():
                replay = incumbent if name == BASELINE else engine.run(stream, start, end, swap=swap)
                rows.append(dict(policy=name, period=period, swap=swap, **metrics(replay)))
                audit = list(compare_trades(incumbent, replay, period, swap, name))
                np.testing.assert_allclose(sum(row['delta'] for row in audit),
                                           replay['net'].sum() - incumbent['net'].sum(), atol=1e-8)
                differences.extend(audit)

    out.mkdir(parents=True, exist_ok=True)
    for name, data in (('metrics', rows), ('trade_deltas', differences),
                       ('selection', selections), ('fold_training', training)):
        pd.DataFrame(data).to_csv(out / f'{name}.csv', index=False)
    source_files = (HERE / 'replay.py', Path(engine.__file__), Path(engine.W.__file__),
                    RESEARCH / '5751-calendar-stats-20261202/_raw/main.json')
    provenance = dict(prereg_sha256=SPEC, parity=reference, status='COST_INCONCLUSIVE',
                      sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files})
    (out / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(pd.DataFrame(selections).to_string(index=False), flush=True)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python replay.py OUTPUT_DIR')
    main(Path(sys.argv[1]))
