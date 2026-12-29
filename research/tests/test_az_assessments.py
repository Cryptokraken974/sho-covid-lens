"""Offline checks for the aggregate AstraZeneca comparison."""

import json
import unittest

from scripts.az_assessments import OUT, denominators


class AssessmentAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_text())

    def test_denominators_are_not_deaths(self):
        diary = self.data["diary"]
        self.assertEqual(diary["people"], [2037, 1013])
        self.assertEqual(len(diary["rows"]), 6)
        for row in diary["rows"]:
            for n, analyzed, gap, pct in zip(
                diary["people"],
                row["analyzed"],
                row["gap"],
                row["gap_pct"],
                strict=True,
            ):
                self.assertEqual(n - analyzed, gap)
                self.assertEqual(round(100 * gap / n, 2), pct)
        gaps = {(row["domain"], row["dose"]): row["gap"] for row in diary["rows"]}
        self.assertEqual(gaps[("local", "first")], [207, 93])
        self.assertEqual(gaps[("systemic", "first")], [195, 89])
        self.assertIsNone(self.data["deaths_after_missed_assessment"])
        self.assertEqual(self.data["safety"]["deaths"], [62, 33])

    def test_distinct_analyses(self):
        fig = self.data["mortality_figure"]
        self.assertEqual(
            [
                x - y
                for x, y in zip(fig["covid_start"], fig["all_cause_start"], strict=True)
            ],
            [1, 0],
        )
        self.assertEqual(self.data["japan"]["deaths"], [0, 0])
        self.assertEqual(sum(r["results"] for r in self.data["registry"]), 4)

    def test_labels_control_order(self):
        counts = [{"groupId": "b", "value": "1"}, {"groupId": "a", "value": "3"}]
        row = {"denoms": [{"units": "Participants", "counts": counts}]}
        groups = [{"id": "a"}, {"id": "b"}]
        self.assertEqual(denominators(row, groups), [3, 1])
        counts[0]["groupId"] = "a"
        with self.assertRaises(ValueError):
            denominators(row, groups)
