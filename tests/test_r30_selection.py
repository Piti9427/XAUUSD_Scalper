import unittest

import pandas as pd

from scripts.research.loop_tune import r30_selection as selection


class RankTests(unittest.TestCase):
    def rows(self):
        return pd.DataFrame(
            [
                dict(
                    arm=arm,
                    book="FX",
                    setting_id=i,
                    config_id=c,
                    tier=2,
                    eligible=True,
                    gate_fx_centers=True,
                    gate_fx_stability=True,
                    gate_safety=True,
                    min_wins=w,
                    max_dd=12.0,
                    max_losses=10,
                    dd_pct=13,
                    group="13-15",
                    pass_is=False,
                )
                for i, c, arm, w in [
                    (4, 2, "priority", 50),
                    (3, 4, "reserve", 50),
                    (4, 2, "reserve", 50),
                    (7, 0, "reserve", 60),
                ]
            ]
        )

    def test_final_tie_only(self):
        df = selection.ordered(self.rows())
        self.assertEqual(
            list(zip(df.setting_id, df.config_id, df.arm)),
            [(7, 0, "reserve"), (3, 4, "reserve"), (4, 2, "priority"), (4, 2, "reserve")],
        )
        with self.assertRaises(ValueError):
            selection.check_order(df.iloc[::-1])

    def test_duplicate_or_unknown_arm_blocked(self):
        df = self.rows()
        for changed in [pd.concat([df, df]), df.assign(arm="unknown")]:
            with self.assertRaises(ValueError):
                selection.ordered(changed)

    def test_paired_fx_shares_its_filter(self):
        for c in (162, 191, 485):
            f = selection.pair(27, c)
            x, y = [selection.ev.labels(27, idx) for idx in (c, f)]
            self.assertEqual(y["book"], "FX")
            for name in ("scorer", "filter", "dd_pct", "profile", "pace"):
                self.assertEqual(x[name], y[name])
