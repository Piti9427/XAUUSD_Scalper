"""Check the registered keys independently of checkpoint serialization."""

from collections import Counter
from itertools import product
import unittest

from scripts.research.loop_tune import harvest_r28_grid as frozen
from scripts.research.loop_tune import harvest_r29_grid as g


class GridTests(unittest.TestCase):
    def test_setting_counts_and_controls(self):
        self.assertEqual(g.settings(), frozen.GRID)
        self.assertEqual(len(set(g.GRID)), 2052)
        self.assertEqual(len({x[:3] for x in g.GRID}), 342)
        counts = Counter(g.active(i) for i in range(len(g.GRID)))
        self.assertEqual(counts, {1: 108, 2: 648, 3: 1296})
        self.assertEqual(counts[1] * 324, 34992)
        self.assertEqual(2052 * len(g.configs(0, True)), 332424)
        self.assertEqual(2052 * (len(g.configs(0)) - len(g.configs(0, True))), 664848)
        self.assertEqual(2052 * len(tuple(g.cells(0))), 9972720)

    def test_setting_major_keys_fx_first_and_join(self):
        rows = list(g.cells(2051))
        self.assertEqual(len(set(rows)), 4860)
        fx = list(g.cells(2051, fx_only=True))
        self.assertEqual(len(fx), 1620)
        self.assertEqual(rows[:1620], fx)
        self.assertEqual(fx[0], ((2051, "FX", "fixed", "adaptive", "shared", 5), 80, "base"))
        self.assertEqual(
            rows[-1],
            (
                (2051, "Joint", "executed_only", "best_available", "continuation", 22),
                120,
                "stress",
            ),
        )
        self.assertEqual(
            [(x.scale_key, x.cost_case) for x in fx[:10]],
            list(product((80, 90, 100, 110, 120), ("base", "stress"))),
        )
        self.assertEqual(Counter(g.standalone_key(x) for x in rows[1620:]), {x: 2 for x in fx})
        for i, row in enumerate(rows):
            self.assertEqual(g.cell_id(row), i)

    def test_all_risk_groups_and_pilot_first_in_frozen_order(self):
        self.assertEqual(g.GROUPS, ((5, 8), (9, 12), (13, 15), (16, 18), (19, 22)))
        counts = Counter(g.dd_group(c.dd_pct) for c in g.configs(0) if c.book == "Joint")
        self.assertEqual(
            [1944 * counts[k] for k in g.GROUPS], [139968, 139968, 104976, 104976, 139968]
        )
        first = {}
        for i, cfg in enumerate(frozen.GRID):
            first.setdefault((3 - cfg[:3].count("off"), *cfg[3:]), i)
        self.assertEqual(g.PILOT_IDS, tuple(first.values()))
        self.assertEqual(len(g.PILOT_IDS) * 4860, 87480)

    def test_invalid_aliases_never_wrap_to_valid_keys(self):
        for value in (-1, True, 2052, 0.0):
            with self.assertRaises(ValueError):
                list(g.cells(value))
        for value in (4, 23, 15.0, False):
            with self.assertRaises(ValueError):
                g.dd_group(value)
        fx = next(g.cells(0))
        joint = next(x for x in g.cells(0) if x.config.book == "Joint")
        for row in (
            fx,
            joint._replace(scale_key=99),
            joint._replace(cost_case="free"),
            joint._replace(config=joint.config._replace(weekly_policy="shared")),
        ):
            with self.assertRaises(ValueError):
                g.standalone_key(row)
