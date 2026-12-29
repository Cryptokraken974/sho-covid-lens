"""Reconcile weekly source rows and the two monthly measures shown on the site."""

import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


script = module(ROOT / "research/scripts/fauci_mortality.py")
site = module(ROOT / "website/fauci_deaths.py")
data = json.loads(script.OUT.read_text(encoding="utf-8"))


class TestFauciMortality(unittest.TestCase):
    def test_complete_replay(self):
        rows = data["rows"]
        self.assertEqual(len(rows), 63)
        self.assertEqual(data["months"], script.compute(rows))
        for row in rows:
            self.assertEqual((row[0], row[4]), ("death", "all_types"))
            for count, population, rate in ((5, 6, 9), (7, 8, 10)):
                self.assertAlmostEqual(
                    int(row[count]) * 100000 / float(row[population]),
                    float(row[rate]), delta=0.000001,
                )
        for invalid in [rows[:-1], rows + [rows[0]]]:
            with self.assertRaises(ValueError):
                script.compute(invalid)

    def test_death_shares_and_ratios(self):
        for month, v, u, pct, vr, ur, ratio in [
            ("MAY 2021", 552, 4700, 89.49, 0.097, 2.009, 20.81),
            ("JUN 2021", 630, 3711, 85.49, 0.080, 1.376, 17.19),
        ]:
            group = data["months"][month]["all_ages_adj"]
            self.assertEqual((group["v_deaths"], group["u_deaths"]), (v, u))
            self.assertEqual(round(100 * u / (u + v), 2), pct)
            self.assertEqual(round(group["v_weekly"], 3), vr)
            self.assertEqual(round(group["u_weekly"], 3), ur)
            self.assertEqual(round(group["u_to_v"], 2), ratio)

    def test_zeroes_and_absent_ratios(self):
        for age, u in [("12-17", 1), ("18-29", 58)]:
            group = data["months"]["JUN 2021"][age]
            self.assertEqual((group["v_deaths"], group["u_deaths"]), (0, u))
            self.assertEqual(group["v_weekly"], 0)
            self.assertIsNone(group["u_to_v"])

    def test_public_download_and_display(self):
        with tempfile.TemporaryDirectory() as folder:
            site.export(Path(folder))
            path = Path(folder) / "cdc-deaths.csv"
            self.assertEqual(script.build(path, path), data)
            with path.open(encoding="utf-8") as src:
                self.assertEqual(next(csv.reader(src)), data["columns"])
        html = site.render()
        for marker in ["85.5%", "14.5%", "17.19×", "20.81×", "0.080", "1.376", "4,341"]:
            self.assertIn(marker, html)
        self.assertNotIn("style=", html)
        self.assertEqual(html.count('<th scope="row">'), 12)
