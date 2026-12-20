"""Read and verify every independent pair receipt before allocating any FX slots."""

from pathlib import Path
import pandas as pd
import numpy as np
from . import r31_screen as sc
from .r31_screen import OUT, ROOT, grid, read, dump, digest, shards, old


def measure(a):
    if any(v.shape != (2, 162, 10) or not np.isfinite(v).all() for v in a.values()):
        raise ValueError("unverified independent metrics")
    net = a["net"]
    center = sc.both(net)
    blocks = (np.minimum(a["early"], a["recent"])[:, :, 5] > 0).all(axis=0)
    stable = (net[:, :, ::2] > 0).all(axis=(0, 2))
    safe = (a["dd_pct"][:, :, 4:6] <= 15).all(axis=(0, 2))
    flat = ((a["late"][:, :, 4:6] == 0) & (a["charged"][:, :, 4:6] == 0)).all(axis=(0, 2))
    data = dict(
        centers=center,
        blocks=blocks,
        stable=stable,
        safe=safe,
        flat=flat,
        pair_ok=center & blocks & stable & safe & flat,
    )
    for j, s in enumerate(sc.PAIRS):
        data.update(
            {
                s + "_base": net[j, :, 4],
                s + "_stress": net[j, :, 5],
                s + "_early": a["early"][j, :, 5],
                s + "_recent": a["recent"][j, :, 5],
                s + "_max_dd": a["dd_pct"][j, :, 4:6].max(axis=1),
                s + "_scales": (net[j, :, ::2] > 0).sum(axis=1),
            }
        )
    return data


def raw_data(raw, arm, r):
    return {
        k: np.stack([raw[sc.name(r, arm, sym, k)].reshape(162, 10) for sym in range(2)])
        for k in sc.KEYS
    }


def coverage(out, fp):
    pilot = read(out / "pilot.json")
    proof = read(out / "sweep.json")
    values = proof["digests"]
    if (
        pilot["fp"] != fp
        or proof["fp"] != fp
        or proof["paths"] != sc.TOTAL
        or len(values) != len(grid.GRID)
        or len(set(values)) != len(values)
        or [values[i] for i in grid.PILOT_IDS] != pilot["digests"]
    ):
        raise ValueError("incomplete isolated sweep")
    return values


def verify(out=OUT):
    old.ensure_open(out)
    fp = sc.registration()
    pins = {
        p.name: digest(p)
        for p in (
            Path(__file__),
            ROOT / "tests/test_r31_gates.py",
            out / "sweep.json",
            out / "pilot.json",
        )
    }
    dump(out / "gates_registration.json", pins)
    pieces = []
    for i, h in enumerate(coverage(out, fp)):
        raw = shards.read_shard(out, i, fp, fx_only=True)
        if h != read(out / "shards" / f"{i:04}" / "complete.json")["digest"]:
            raise ValueError("isolated shard drift")
        blocks = []
        for arm in range(2):
            for m, r in enumerate(sc.REGIMES):
                a = raw_data(raw, arm, r)
                if not np.allclose(a["early"] + a["recent"], a["net"], rtol=0, atol=1e-8):
                    raise ValueError("independent split mismatch")
                blocks.append(
                    dict(
                        setting_id=np.full(162, i, dtype=np.int16),
                        fx_id=np.arange(162, dtype=np.int16),
                        arm_id=np.full(162, arm, dtype=np.int8),
                        regime_id=np.full(162, m, dtype=np.int8),
                        eligible=np.full(162, grid.active(i) >= 2),
                        **measure(a),
                    )
                )
        pieces.append({k: np.concatenate([b[k] for b in blocks]) for k in blocks[0]})
    df = pd.DataFrame({k: np.concatenate([d[k] for d in pieces]) for k in pieces[0]})
    if (
        len(df) * 20 != sc.TOTAL
        or df.duplicated(["setting_id", "fx_id", "arm_id", "regime_id"]).any()
    ):
        raise ValueError("wrong account count")
    path = out / "pairs.parquet"
    df.to_parquet(path, index=False, compression="zstd")
    summary = (
        df.groupby(["eligible", "arm_id", "regime_id"])
        .agg(accounts=("centers", "size"), centers=("centers", "sum"), pair_ok=("pair_ok", "sum"))
        .reset_index()
    )
    summary.to_csv(out / "pairs.csv", index=False)
    dump(
        out / "pairs_verified.json",
        dict(
            fp=fp,
            source=pins,
            table=digest(path),
            centers=int(df.centers.sum()),
            eligible=int((df.centers & df.eligible).sum()),
        ),
    )
    print(summary.to_string(index=False), flush=True)


if __name__ == "__main__":
    verify()
