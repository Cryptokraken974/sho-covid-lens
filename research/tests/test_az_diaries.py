"""Offline checks for trial diary and English myocarditis panels."""

import json
import unittest

from scripts.az_diaries import OUT, bounds


class DiaryPanels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(OUT.read_text())
        cls.rows = {(r["domain"], r["dose"]): r for r in data["rows"]}
        cls.strata = data["hospital"]["strata"]

    def test_denominators(self):
        self.assertEqual(len(self.rows), 6)
        for (_, dose), r in self.rows.items():
            n = [1962, 968] if dose == "second" else [2037, 1013]
            self.assertEqual(r["people"], n)
            for key, expected in bounds(n, r["analyzed"], r["events"]).items():
                self.assertEqual(r[key], expected)
        self.assertEqual(self.rows["local", "second"]["gap"], [133, 60])
        self.assertEqual(self.rows["systemic", "second"]["gap"], [141, 63])
        self.assertEqual(self.rows["local", "any"]["observed_pct"], [74.07, 24.41])
        self.assertEqual(self.rows["systemic", "any"]["observed_pct"], [71.65, 52.96])

    def test_scenarios(self):
        for r in self.rows.values():
            for lo, obs, hi in zip(
                r["lower_pct"], r["observed_pct"], r["upper_pct"], strict=True
            ):
                self.assertLessEqual(lo, obs)
                self.assertLessEqual(obs, hi)
            self.assertGreater(r["difference_bounds_pp"][0], 0)
        self.assertEqual(
            self.rows["systemic", "second"]["difference_bounds_pp"], [4.99, 18.68]
        )
        self.assertEqual(
            bounds([10, 10], [10, 10], [2, 1])["difference_bounds_pp"], [10, 10]
        )
        with self.assertRaises(ValueError):
            bounds([20, 20], [12, 20], [15, 9])

    def test_table_alignment_and_missingness(self):
        self.assertEqual(len(self.strata), 9)
        for s in self.strata:
            self.assertEqual(len(s["rows"]), 9)
            for cell in s["rows"] + [s["before"], s["after"]]:
                if cell["irr"] is None:
                    self.assertIsNone(cell["irr_low"])
                    self.assertIsNone(cell["irr_high"])
                else:
                    self.assertLessEqual(cell["irr_low"], cell["irr"])
                    self.assertLessEqual(cell["irr"], cell["irr_high"])
                # Table 4 shows significant increases only.
                self.assertEqual(
                    cell["estimate"] is not None, (cell["irr_low"] or 0) > 1
                )
                if cell["estimate"] is None:
                    self.assertIsNone(cell["low"])
                    self.assertIsNone(cell["high"])
                else:
                    self.assertLessEqual(cell["low"], cell["estimate"])
                    self.assertLessEqual(cell["estimate"], cell["high"])
                if cell["events"] is not None:
                    self.assertGreaterEqual(cell["events"], 5)

    def test_published_results(self):
        by_label = {s["label"]: s for s in self.strata}
        for label, estimates in [
            ("All ages 13+", [2, 34, None]),
            ("Men 13–39", [11, 97, 14]),
            ("Women 13–39", [None, 7, None]),
        ]:
            self.assertEqual(
                [r["estimate"] for r in by_label[label]["rows"] if r["dose"] == 2],
                estimates,
            )
        self.assertEqual(by_label["Men 13–39"]["before"]["estimate"], 16)
        self.assertIsNone(by_label["Men 13–39"]["after"]["estimate"])
        self.assertEqual(by_label["All ages 13+"]["rows"][7]["events"], 90)
        self.assertEqual(by_label["All ages 13+"]["rows"][7]["irr"], 0.93)
