"""R29 ranking and diagnostic fallback using synthetic setting summaries only."""

import unittest

import numpy as np
import pandas as pd

from scripts.research.loop_tune import harvest_r29_grid as g
from scripts.research.loop_tune import harvest_r29_report as r


NATIVE = {case: dict(net=10.0, dd_pct=16.0, wins=30) for case in g.COSTS}
MULTI = next(i for i in range(len(g.GRID)) if g.active(i) == 2)
SINGLE = next(i for i in range(len(g.GRID)) if g.active(i) == 1)


def columns():
    scores = dict(
        net=12,
        dd_pct=15,
        wins=314,
        losses=0,
        trades=400,
        late=0,
        charged=0,
        early=2,
        recent=10,
        fx_net=1,
        fx_late=0,
        fx_charged=0,
        add_net=11,
        add_dd=22,
        add_wins=32,
    )
    return {k: np.full(g.FULL_ROWS, v, dtype=float) for k, v in scores.items()}


def index(cfg, scale=100, cost="base"):
    return g.cell_id(g.Cell(g.configs(MULTI)[cfg], scale, cost))


class RankTests(unittest.TestCase):
    def test_threshold_equality_and_missing_weeks(self):
        data = columns()
        data["wins"][index(162, cost="stress")] = 313
        data["dd_pct"][index(163)] = 15.0000001
        data["add_dd"][index(164)] = 22.0000001
        data["net"][index(165)] = NATIVE["base"]["net"]
        data["add_wins"][index(166)] = NATIVE["base"]["wins"]
        data["fx_net"][index(167, 120)] = 0.0
        data["fx_charged"][index(168, cost="stress")] = 1
        data["fx_late"][index(169)] = 1
        table = r.rank_part(MULTI, data, NATIVE).set_index("config_id")
        self.assertEqual(len(table), 324)
        self.assertEqual(table.loc[162:170, "tier"].tolist(), [1, 2, 2, 2, 2, 2, 2, 2, 0])
        self.assertEqual(table.pass_is.sum(), 316)
        self.assertFalse(table.at[162, "gate_weekly"])
        self.assertTrue(table.at[170, "gate_joint_dd"])
        self.assertTrue(table.at[170, "gate_add_legacy_dd"])
        native = {"base": dict(NATIVE["base"], dd_pct=15), "stress": NATIVE["stress"]}
        self.assertFalse(r.rank_part(MULTI, data, native).gate_lower_dd.any())

    def test_joint_uses_exact_standalone_and_both_weekly_policies(self):
        data = columns()
        data["net"][index(0, 90)] = -0.1
        early = index(1, cost="stress")
        data["early"][early] = 0
        data["recent"][early] = data["net"][early]
        data["charged"][index(2)] = 1
        data["late"][index(3, cost="stress")] = 1
        data["dd_pct"][index(4)] = 15.00001
        data["net"][index(5, 80, "stress")] = -0.1
        table = r.rank_part(MULTI, data, NATIVE)
        self.assertEqual(
            set(table.loc[~table.pass_is, "config_id"]), {*range(162, 167), *range(180, 185)}
        )
        self.assertEqual(set(table.loc[table.tier.eq(3), "config_id"]), {163, 181})
        self.assertTrue(table.gate_weekly.all())
        data["wins"][index(5)] = 10
        self.assertTrue(r.rank_part(MULTI, data, NATIVE).iloc[5].pass_is)
        fx = r.rank_part_fx(MULTI, {k: v[: g.FX_ROWS] for k, v in data.items()})
        self.assertEqual(len(fx), 162)
        self.assertEqual(fx.tier.iloc[:7].tolist(), [2, 3, 2, 2, 2, 1, 0])
        self.assertEqual(r.rank_part_fx(MULTI, data, NATIVE).tier.iloc[5], 2)

    def test_group_winners_survive_shuffle_and_ineligible_control(self):
        data = columns()
        data["wins"][:] = 305
        data["net"][index(162)] = 999999
        data["wins"][index(162, cost="stress")] = 304
        data["dd_pct"][index(164)] = 14
        data["dd_pct"][index(164, cost="stress")] = 14
        data["dd_pct"][index(165)] = 14
        data["dd_pct"][index(165, cost="stress")] = 14
        data["losses"][index(164)] = 3
        table = pd.concat(
            [r.rank_part(SINGLE, columns(), NATIVE), r.rank_part(MULTI, data, NATIVE)]
        )
        leaders = r.leaders(table)
        self.assertEqual(len(leaders), 5)
        self.assertTrue((leaders.setting_id == MULTI).all())
        self.assertEqual(leaders.iloc[0].config_id, 165)
        self.assertTrue(leaders.tier.eq(1).all())
        self.assertFalse(leaders.group_passes.any())
        pd.testing.assert_frame_equal(r.rank(table), r.rank(table.sample(frac=1, random_state=2)))
        self.assertEqual(r.leaders(r.rank_part(MULTI, columns(), NATIVE)).group_passes.sum(), 324)

    def test_fallback_gates_precede_weekly_tiebreaker(self):
        data = columns()
        data["net"][g.FX_ROWS :] = 0
        data["wins"][index(163)] = 220
        data["net"][index(0)] = 0
        data["late"][index(2)] = 1
        data["fx_net"][index(165)] = -1
        ordered = r.rank(r.rank_part(MULTI, data, NATIVE))
        self.assertTrue(ordered.tier.eq(2).all())
        # Safety and actual FX gates outrank perfect weeks for otherwise failing paths.
        pos = {v: i for i, v in enumerate(ordered.config_id)}
        self.assertLess(pos[163], pos[165])
        self.assertLess(pos[165], pos[164])
        self.assertLess(pos[164], pos[162])

    def test_missing_nonfinite_or_duplicate_evidence_fails_closed(self):
        data = columns()
        with self.assertRaises(ValueError):
            r.rank_part(MULTI, {**data, "wins": data["wins"][:-1]}, NATIVE)
        with self.assertRaises(ValueError):
            r.rank_part(MULTI, data, {})
        part = r.rank_part(MULTI, data, NATIVE)
        with self.assertRaises(ValueError):
            r.rank(pd.concat([part, part]))
        with self.assertRaises(ValueError):
            r.leaders(r.rank_part(SINGLE, data, NATIVE))
        data["early"][index(0, cost="stress")] = -1
        with self.assertRaises(ValueError):
            r.rank_part_fx(MULTI, data)
        data["net"][0] = np.nan
        with self.assertRaises(ValueError):
            r.rank_part(MULTI, data, NATIVE)
