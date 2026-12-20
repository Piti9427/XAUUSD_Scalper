"""R29's local cell IDs. The FX prefix is unchanged in diagnostic-only runs."""

from itertools import product
from typing import NamedTuple

from .harvest_r28_grid import GRID as GRID

SCORERS = ("fixed", "all_eligible", "executed_only")
FILTERS = ("adaptive", "fixed_minimum", "best_available")
POLICIES = ("lock", "continuation")
LIMITS = tuple(range(5, 23))
GROUPS = ((5, 8), (9, 12), (13, 15), (16, 18), (19, 22))
SCALES = (80, 90, 100, 110, 120)
COSTS = ("base", "stress")


class Config(NamedTuple):
    setting_id: int
    book: str
    scorer: str
    filter: str
    weekly_policy: str
    dd_pct: int


class Cell(NamedTuple):
    config: Config
    scale_key: int
    cost_case: str


def settings():
    return GRID


def active(setting_id):
    if type(setting_id) is not int or not 0 <= setting_id < len(GRID):
        raise ValueError("invalid R29 setting ID")
    return 3 - GRID[setting_id][:3].count("off")


def _pilot_ids():
    first = {}
    for i, setting in enumerate(GRID):
        first.setdefault((active(i), *setting[3:]), i)
    return tuple(first.values())


PILOT_IDS = _pilot_ids()


def dd_group(dd_pct):
    if type(dd_pct) is not int or dd_pct not in LIMITS:
        raise ValueError("invalid R29 drawdown limit")
    return next(pair for pair in GROUPS if pair[0] <= dd_pct <= pair[1])


def configs(setting_id, fx_only=False):
    active(setting_id)
    if type(fx_only) is not bool:
        raise ValueError("expected boolean diagnostic flag")
    return tuple(
        Config(setting_id, book, *keys)
        for book, policies in (("FX", ("shared",)), ("Joint", POLICIES))
        if book == "FX" or not fx_only
        for keys in product(SCORERS, FILTERS, policies, LIMITS)
    )


def cells(setting_id, fx_only=False):
    return (Cell(*args) for args in product(configs(setting_id, fx_only), SCALES, COSTS))


# Within a shard only the setting changes. Avoid building a 10-million-key map.
_LOCAL = {(*row.config[1:], row.scale_key, row.cost_case): i for i, row in enumerate(cells(0))}
FULL_ROWS = len(_LOCAL)
FX_ROWS = len(configs(0, True)) * len(SCALES) * len(COSTS)


def cell_id(row):
    active(row.config.setting_id)
    dd_group(row.config.dd_pct)
    if type(row.scale_key) is not int:
        raise ValueError("expected integer R29 scale key")
    try:
        return _LOCAL[(*row.config[1:], row.scale_key, row.cost_case)]
    except KeyError as exc:
        raise ValueError("unregistered R29 cell") from exc


def standalone_key(joint_cell):
    cell_id(joint_cell)
    if joint_cell.config.book != "Joint":
        raise ValueError("expected a Joint configuration")
    paired = joint_cell.config._replace(book="FX", weekly_policy="shared")
    return joint_cell._replace(config=paired)
