import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.research.loop_tune import harvest_r29_data as data


class DataTests(unittest.TestCase):
    def test_reserved_denied_before_access(self):
        with patch.object(data, "load_costs") as fetch:
            for name in ("oos", "holdout", "other"):
                with self.assertRaises(PermissionError):
                    data.load_window(Path("unreachable"), name)
            fetch.assert_not_called()

    def test_date_only_filter_and_hard_boundary(self):
        with TemporaryDirectory() as root:
            p = Path(root) / "anchor.csv"
            h = b"entry_time,exit_time,net_usd,direction,swap,mult,why\n"
            record = b"2016-01-01 01:00:00+00:00,2016-01-01 02:00:00+00:00,1,BUY,0,1,TP\n"
            p.write_bytes(h + b"2014-05-05,\xff\n" + record + b"2021-01-01,\xff\n")
            self.assertEqual(len(data.bounded_anchor(p)), 1)
            for bad in (
                record + record,
                record.replace(b"2016-01-01 02", b"2021-01-01 02"),
                record.replace(b"+00:00", b""),
                record.replace(b",1,BUY", b",nan,BUY"),
            ):
                p.write_bytes(h + bad)
                with self.assertRaises(ValueError):
                    data.bounded_anchor(p)
