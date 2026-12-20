"""R29 IS selection on verified setting shards. No audit data or trading imports."""

from math import isfinite
from numbers import Real

import numpy as np
import pandas as pd

from . import harvest_r29_grid as grid

IS_WEEKS = 314
_CELLS = tuple(grid.cells(0))
_CONFIGS = grid.configs(0)
_WIDTH = len(grid.SCALES) * len(grid.COSTS)
_BASE = grid.SCALES.index(100) * len(grid.COSTS) + grid.COSTS.index("base")
_STRESS = grid.SCALES.index(100) * len(grid.COSTS) + grid.COSTS.index("stress")
_BASES = np.array([i for i, c in enumerate(_CELLS[:_WIDTH]) if c.cost_case == "base"])
_CENTER = [_BASE, _STRESS]
_FX = np.arange(grid.FX_ROWS // _WIDTH)
_JOINT = np.arange(len(_FX), len(_CONFIGS))
_PAIRED = np.array(
    [grid.cell_id(grid.standalone_key(_CELLS[i * _WIDTH])) // _WIDTH for i in _JOINT]
)
_GROUP = {d: "%d-%d" % grid.dd_group(d) for d in grid.LIMITS}
_COMMON = ("net", "dd_pct", "wins", "losses", "trades", "late", "charged", "early", "recent")
_EXTRA = ("fx_net", "fx_late", "fx_charged", "add_net", "add_dd", "add_wins")


def _matrices(columns, joint):
    """Rows must already be in local cell order, as checked by the shard verifier."""
    required = (*_COMMON, *_EXTRA) if joint else _COMMON
    if set(required).difference(columns):
        raise ValueError("missing R29 performance columns")
    length = len(columns["net"])
    if length != grid.FULL_ROWS and (joint or length != grid.FX_ROWS):
        raise ValueError("incomplete R29 setting")
    if "cell_id" in columns and not np.array_equal(columns["cell_id"], np.arange(length)):
        raise ValueError("unexpected R29 cell order")
    result = {}
    for name in required:
        data = np.asarray(columns[name])
        if data.shape != (length,) or data.dtype.kind not in "iufb" or not np.isfinite(data).all():
            raise ValueError(f"invalid IS column {name}")
        if (
            name
            in (
                "dd_pct",
                "add_dd",
                "wins",
                "add_wins",
                "losses",
                "trades",
                "late",
                "charged",
                "fx_late",
                "fx_charged",
            )
            and (data < 0).any()
        ):
            raise ValueError(f"negative IS measure {name}")
        if name in ("wins", "losses", "add_wins") and (
            (data > IS_WEEKS).any() or (data != np.floor(data)).any()
        ):
            raise ValueError(f"invalid IS week count {name}")
        result[name] = data.reshape(-1, _WIDTH)
    if (result["wins"].astype(np.int32) + result["losses"] > IS_WEEKS).any():
        raise ValueError("inconsistent IS weeks")
    early = result["early"][_FX, _STRESS]
    recent = result["recent"][_FX, _STRESS]
    if not np.allclose(early + recent, result["net"][_FX, _STRESS], atol=1e-8, rtol=0):
        raise ValueError("inconsistent FX center Stress blocks")
    return result


def _anchor(native):
    for cost in grid.COSTS:
        control = native.get(cost, {})
        for key in ("net", "wins", "dd_pct"):
            value = control.get(key)
            if not isinstance(value, Real) or isinstance(value, bool) or not isfinite(value):
                raise ValueError(f"missing native {cost} {key}")
        wins = control["wins"]
        if not 0 <= wins <= IS_WEEKS or wins != int(wins) or control["dd_pct"] < 0:
            raise ValueError(f"invalid native {cost} summary")
    return native["base"]


def _part(setting_id, columns, native, joint):
    active = grid.active(setting_id)
    matrix = _matrices(columns, joint)
    ids, paired = (_JOINT, _PAIRED) if joint else (_FX, _FX)
    fx = {key: matrix[key][paired] for key in _COMMON}
    chosen = {key: column[ids] for key, column in matrix.items()}
    limits = [int(_CONFIGS[i].dd_pct) for i in ids]
    early = fx["early"][:, _STRESS]
    recent = fx["recent"][:, _STRESS]
    out = dict(
        setting_id=setting_id,
        config_id=ids.astype(np.int16),
        book="Joint" if joint else "FX",
        dd_pct=np.array(limits, dtype=np.int8),
        group=[_GROUP[d] for d in limits],
        active=active,
        eligible=active >= 2,
        early=early,
        recent=recent,
        min_wins=chosen["wins"][:, _CENTER].min(axis=1).astype(np.int16),
        max_dd=chosen["dd_pct"][:, _CENTER].max(axis=1),
        max_losses=chosen["losses"][:, _CENTER].max(axis=1).astype(np.int16),
    )
    for case, j in zip(grid.COSTS, _CENTER, strict=True):
        out[case + "_net"] = chosen["net"][:, j]
        out[case + "_dd"] = chosen["dd_pct"][:, j]
        out[case + "_wins"] = chosen["wins"][:, j].astype(np.int16)
    gates = dict(
        fx_early=early > 0,
        fx_recent=recent > 0,
        fx_centers=(fx["net"][:, _CENTER] > 0).all(axis=1),
        fx_stability=(fx["net"][:, _BASES] > 0).all(axis=1),
        fx_flat=(fx["late"][:, _CENTER] == 0).all(axis=1)
        & (fx["charged"][:, _CENTER] == 0).all(axis=1),
        fx_dd=(fx["dd_pct"][:, _CENTER] <= 15).all(axis=1),
    )
    gates["blocks"] = gates["fx_early"] & gates["fx_recent"]
    gates["safety"] = gates["fx_flat"] & gates["fx_dd"]
    if joint:
        gates["joint_dd"] = out["max_dd"] <= 15
        gates["safety"] &= gates["joint_dd"]
        gates["actual_centers"] = (chosen["fx_net"][:, _CENTER] > 0).all(axis=1)
        gates["actual_stability"] = (chosen["fx_net"][:, _BASES] > 0).all(axis=1)
        gates["actual_flat"] = (chosen["fx_late"][:, _CENTER] == 0).all(axis=1) & (
            chosen["fx_charged"][:, _CENTER] == 0
        ).all(axis=1)
        gates["actual_fx"] = (
            gates["actual_centers"] & gates["actual_stability"] & gates["actual_flat"]
        )
    if joint or native is not None:
        anchor = _anchor(native)
        gates["higher_net"] = out["base_net"] > anchor["net"]
        gates["higher_wins"] = out["base_wins"] > anchor["wins"]
        gates["lower_dd"] = out["base_dd"] < anchor["dd_pct"]
        gates["legacy_dd"] = out["base_dd"] <= 22
        gates["native"] = (
            gates["higher_net"] & gates["higher_wins"] & gates["lower_dd"] & gates["legacy_dd"]
        )
        if joint:
            gates["add_higher_net"] = chosen["add_net"][:, _BASE] > anchor["net"]
            gates["add_higher_wins"] = chosen["add_wins"][:, _BASE] > anchor["wins"]
            gates["add_legacy_dd"] = chosen["add_dd"][:, _BASE] <= 22
            gates["native"] &= (
                gates["add_higher_net"] & gates["add_higher_wins"] & gates["add_legacy_dd"]
            )
    economic = np.logical_and.reduce(list(gates.values()))
    gates["weekly"] = out["min_wins"] == IS_WEEKS
    passed = economic & gates["weekly"]
    out["tier"] = np.select([passed, economic, gates["blocks"]], [0, 1, 2], default=3).astype(
        np.int8
    )
    out["pass_is"] = passed & out["eligible"]
    out.update(("gate_" + key, values) for key, values in gates.items())
    return pd.DataFrame(out)


def rank_part(setting_id, columns, native):
    """324 local Joint summaries paired to their exact FX histories."""
    return _part(setting_id, columns, native, True)


def rank_part_fx(setting_id, columns, native=None):
    """162 local standalone summaries. An FX result alone cannot authorize Joint."""
    return _part(setting_id, columns, native, False)


def rank(frame):
    """Order an IS table deterministically. Counts have a common 314-week denominator."""
    if (
        frame.empty
        or frame.book.nunique() != 1
        or frame.duplicated(["setting_id", "config_id"]).any()
    ):
        raise ValueError("expected one book with unique R29 configuration IDs")
    keys = {"eligible": False, "tier": True}
    for name in (
        "gate_fx_centers",
        "gate_fx_stability",
        "gate_safety",
        "gate_actual_fx",
        "gate_native",
    ):
        if name in frame:
            keys[name] = False
    keys.update(
        min_wins=False, max_dd=True, max_losses=True, dd_pct=True, setting_id=True, config_id=True
    )
    if frame[list(keys)].isna().any().any():
        raise ValueError("incomplete R29 rank evidence")
    table = frame.sort_values(list(keys), ascending=list(keys.values()), ignore_index=True)
    table["group_passes"] = table.groupby("group")["pass_is"].transform("sum")
    return table


def leaders(frame):
    """Globally ordered representatives. Failed groups keep diagnostic leaders."""
    table = rank(frame)
    best = table.loc[table.eligible].drop_duplicates("group")
    if len(best) != len(grid.GROUPS):
        raise ValueError("missing eligible R29 group")
    return best.reset_index(drop=True)
