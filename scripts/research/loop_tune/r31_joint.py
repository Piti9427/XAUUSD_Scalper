"""R31 common and Joint accounts. Extend frozen R30 admission with per-sleeve realized locks."""

from pathlib import Path
from time import perf_counter
import numpy as np
import pandas as pd
from numba import njit
from . import harvest_r29_fast as prior, r31_gates as gates, r31_account as scalar
from .harvest_r29_replay import DAY, HOUR, YEAR, merge
from .harvest_r29_scoring import adjustment, minimum, quality
from .r30_engine import room
from .r31_screen import OUT, ROOT, digest, dump, read, old, en, grid
from . import r31_screen as sc

POLICIES = ("shared_lock", "shared_continue", "separate_lock", "separate_continue")
KEY = ["setting_id", "arm_id", "regime_id", "fx_id"]
WIDTH = len(en.FIELDS)


@njit(cache=True)
def decide(stack, shifts, mode, filt, policy, D, weekly, adaptive, why, tiers, picks):
    cash = peak = fx = high = 400.0
    profits = np.zeros(prior.N)
    weekly_net = np.zeros((2, prior.N))
    losses = np.zeros(prior.N, np.int32)
    sums = np.zeros(4)
    counts = np.zeros(4, np.int64)
    fitted = cursor = 0
    pending = used = halted = busy = last_loss = -1
    i = n = cross = down = metals = cap = contests = 0
    size = stack.shape[1]
    events = stack.reshape(-1)
    span = min(D, 15) / 100.0
    while i < size:
        t = stack[0, i].t
        if pending >= 0 and events[pending].known < t:
            pos = events[pending]
            cash += pos.net
            peak = max(peak, cash)
            if pos.sym != 2:
                fx += pos.net
                high = max(high, fx)
            wk = (pos.ex // DAY + 3) // 7 - prior.FIRST
            profits[wk] += pos.net
            weekly_net[int(pos.sym == 2), wk] += pos.net
            if pos.net < 0:
                losses[wk] += 1
                last_loss = pos.ex
                halted = pos.ex // DAY
            busy = pos.ex + HOUR // 2
            pending = -1
        day = t // DAY
        wk = (day + 3) // 7 - prior.FIRST
        slot = wk if weekly else day
        while fitted < 5 and t >= YEAR[fitted + 1]:
            fitted += 1
            if mode == 2 and fitted >= 2:
                while cursor < n:
                    prev = events[picks[cursor]]
                    if prev.known >= YEAR[fitted] or prev.ex >= YEAR[fitted]:
                        break
                    counts[prev.bucket] += 1
                    sums[prev.bucket] += prev.net / prev.risk
                    cursor += 1
        dd = 1.0 - cash / peak
        level = max(dd, 1.0 - fx / high)
        step = (int(level >= span / 3) + int(level >= 2 * span / 3)) if adaptive else 0
        j = i
        leader = -1
        top = -1.0
        fraction = 0.0
        tie = 0
        eligible_fx = False
        while j < size and stack[0, j].t == t:
            metal = stack[0, j].sym == 2
            rank = 0 if metal else step
            tiers[j] = rank
            r = stack[rank, j]
            if pending >= 0 or t < busy or r.decision < busy:
                code = 6
            elif day == halted or losses[wk] >= 2 or profits[wk] >= 15:
                code = 7
            elif (not metal and slot == used) or (
                (weekly_net[int(metal), wk] if policy >= 2 else profits[wk]) > 0.005
                and (not metal or policy % 2 == 0)
            ):
                code = 8
            elif metal and (
                r.decision // DAY == halted or (r.guard and r.decision - last_loss < 8 * HOUR)
            ):
                code = 9
            elif r.invalid:
                code = r.invalid
            else:
                limit = room(
                    cash,
                    peak,
                    cash if metal else fx,
                    peak if metal else high,
                    D,
                    adaptive and not metal,
                )
                if limit <= 0 or r.risk > limit:
                    code = 5
                    cap += int(not metal)
                else:
                    shift = 0.0
                    if mode == 1:
                        shift = shifts[rank, fitted, r.bucket]
                    if mode == 2:
                        shift = adjustment(counts[r.bucket], sums[r.bucket])
                    q = 101.0 if metal else quality(r.stretch, r.load, r.est, limit, shift)
                    if not metal and q < minimum(filt, r.stretch, dd, profits[wk]):
                        code = 10
                    else:
                        eligible_fx = eligible_fx or not metal
                        code = 11
                        cross += int(leader >= 0)
                        ratio = r.risk / limit
                        if q > top or (
                            q == top and (ratio < fraction or (ratio == fraction and r.tie < tie))
                        ):
                            top = q
                            fraction = ratio
                            tie = r.tie
                            leader = j
            why[j] = code
            j += 1
        if leader >= 0:
            why[leader] = 0
            pending = leader + size * tiers[leader]
            picks[n] = pending
            n += 1
            if events[pending].sym == 2:
                metals += 1
                contests += int(eligible_fx)
            else:
                used = slot
                down += int(events[pending].risk < stack[0, leader].risk)
        i = j
    return n, cross, down, metals, cap, contests


def fast(stack, p, adaptive):
    n = stack.shape[1]
    codes = np.empty(n, np.int8)
    tiers = np.empty(n, np.int8)
    picks = np.empty(n, np.int32)
    count, *_ = decide(stack, en.fitted(stack), *p, adaptive, codes, tiers, picks)
    return picks[:count] % n if n else picks, codes, tiers


@njit(cache=True)
def cell_metrics(stack, shifts, anchor, params, adaptive, policies, width):
    n = stack.shape[1]
    codes = np.empty(n, np.int8)
    tiers = np.empty(n, np.int8)
    picks = np.empty(n, np.int32)
    out = np.zeros((len(params), policies, width))
    for row in range(len(params)):
        mode, filt, limit, weekly = params[row]
        for k in range(policies):
            policy = 2 if policies == 1 else k
            count, cross, down, metals, cap, contests = decide(
                stack, shifts, mode, filt, policy, limit, weekly != 0, adaptive, codes, tiers, picks
            )
            prior.metrics(stack.reshape(-1), picks, count, codes, anchor, cross, out[row, k])
            out[row, k, -4] = down
            out[row, k, -3] = metals
            out[row, k, -2] = cap
            out[row, k, -1] = contests
    return out


def allowed(df):
    if df.empty or not df.centers.all() or df.duplicated(KEY).any():
        raise ValueError("missing isolated profit or duplicate rule")
    return df.sort_values(KEY, ignore_index=True)


def qualify(metrics):
    if not np.isfinite(metrics).all() or metrics.shape[1:] != (10, WIDTH):
        raise ValueError("common ledger incomplete")
    return (metrics[:, 4:6, 0] > 0).all(axis=1)


def common_params(i, c, policy):
    mode, filt, _, d, weekly = sc.prior.params(i, c)
    return mode, filt, policy, d, weekly


def with_gold(fx, gold):
    return en.align(*(merge(tier, gold) for tier in fx))


def replay(df, include_gold):
    n = 4 if include_gold else 1
    result = np.full((len(df), n, 10, WIDTH), np.nan)
    for i, frame in df.groupby("setting_id", sort=False):
        configs = grid.configs(int(i), True)
        streams = list(sc.streams(int(i)))
        for (arm, m), part in frame.groupby(["arm_id", "regime_id"]):
            params = np.array(
                [
                    (
                        grid.SCORERS.index(configs[c].scorer),
                        grid.FILTERS.index(configs[c].filter),
                        configs[c].dd_pct,
                        int(grid.GRID[i][-1] == "weekly"),
                    )
                    for c in part.fx_id
                ],
                np.int64,
            )
            for j, (x, g, b) in enumerate(streams):
                stack = sc.subset(x, sc.REGIMES[m])
                if include_gold:
                    stack = with_gold(stack, g)
                result[part.index, :, j] = cell_metrics(
                    stack, en.fitted(stack), b, params, bool(arm), n, WIDTH
                )
    if (
        not np.isfinite(result).all()
        or not np.allclose(result[..., 7] + result[..., 8], result[..., 9], atol=1e-8, rtol=0)
        or not np.allclose(result[..., 9] + result[..., 19], result[..., 0], atol=1e-8, rtol=0)
    ):
        raise ValueError("incomplete or conflicting common results")
    return result


def proof():
    fp = sc.registration()
    gates.coverage(OUT, fp)
    check = read(OUT / "pairs_verified.json")
    if check["fp"] != fp or check["table"] != digest(OUT / "pairs.parquet"):
        raise ValueError("screen proof mismatch")
    sources = [
        Path(gates.__file__),
        ROOT / "tests/test_r31_gates.py",
        OUT / "sweep.json",
        OUT / "pilot.json",
    ]
    if check["source"] != {p.name: digest(p) for p in sources}:
        raise ValueError("screen drift")
    files = [
        Path(__file__),
        Path(scalar.__file__),
        Path(sc.old.en.__file__),
        Path(sc.old.__file__),
        ROOT / "tests/test_r31_joint.py",
        ROOT / "tests/test_r31_account.py",
        OUT / "pairs_verified.json",
    ]
    return dict(
        source={p.name: digest(p) for p in files}, fields=list(en.FIELDS), policies=list(POLICIES)
    )


def main():
    old.ensure_open(OUT)
    dump(OUT / "joint_registration.json", proof())
    folder = OUT / "selection"
    folder.mkdir(exist_ok=True)
    pairs = pd.read_parquet(OUT / "pairs.parquet")
    df = allowed(pairs[pairs.centers])
    if len(df) != read(OUT / "pairs_verified.json")["centers"]:
        raise ValueError("missing common candidates")
    start = perf_counter()
    common = replay(df, False)[:, 0]
    df["common_ok"] = qualify(common)
    df.to_parquet(folder / "common.parquet", index=False)
    np.save(folder / "common.npy", common, allow_pickle=False)
    passed = df[df.common_ok].reset_index().rename(columns={"index": "common_index"})
    print(
        "Common", len(df), "qualified", len(passed), "eligible", passed.eligible.sum(), flush=True
    )
    joint = replay(passed, True)
    np.save(folder / "joint.npy", joint, allow_pickle=False)
    passed.to_parquet(folder / "joined.parquet", index=False)
    files = ["common.parquet", "common.npy", "joint.npy", "joined.parquet"]
    dump(
        folder / "paths.json",
        dict(
            common=len(df) * 10,
            joint=len(passed) * 40,
            seconds=perf_counter() - start,
            registration=digest(OUT / "joint_registration.json"),
            files={p: digest(folder / p) for p in files},
        ),
    )
    print("Joint", joint.shape, flush=True)


if __name__ == "__main__":
    main()
