"""Public aggregate checks for the day-zero trial explorer, standard library only."""

import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/dayzero"


class ExplorerTrialsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        grid = json.loads((DATA / "explorer_trials.json").read_text(encoding="utf-8"))
        cls.columns = grid["columns"]
        cls.rows = grid["rows"]
        cls.index = {tuple(r[:8]): r[8:] for r in cls.rows}

    def test_schema_and_risk_sets(self):
        self.assertEqual(
            self.columns,
            [
                "product",
                "age",
                "sex",
                "period",
                "window",
                "dose",
                "health",
                "prior",
                "vDeaths",
                "vTime",
                "cDeaths",
                "cTime",
                "vN",
                "cN",
            ],
        )
        self.assertEqual(len(self.rows), len(self.index))
        dimensions = [
            {"Pfizer", "Moderna"},
            {"All", "12–17", "18–39", "40–59", "60–74", "75+"},
            {"All", "Female", "Male"},
            {"All", "2020", "2021"},
            {"0+", "0", "1–6", "0–6", "7–13", "0–13", "14–27", "28+"},
            {"First", "Dose 1", "Dose 2"},
            {"All", "None recorded", "Risk recorded"},
            {"All", "Baseline negative", "Baseline positive", "Unknown"},
        ]
        for i, labels in enumerate(dimensions):
            self.assertEqual({r[i] for r in self.rows}, labels)
        lengths = {"0": 1, "1–6": 6, "0–6": 7, "7–13": 7, "0–13": 14, "14–27": 14}
        for key, values in self.index.items():
            self.assertEqual(len(values), 6)
            self.assertTrue(all(type(v) is int for v in values))
            for i in [0, 2]:
                d, t, n = values[i], values[i + 1], values[4 + i // 2]
                self.assertGreaterEqual(n, 100)
                self.assertTrue(0 <= d <= n <= t)
                if key[4] in lengths:
                    self.assertLessEqual(t, lengths[key[4]] * n)

    def test_matches_frozen_main_rows(self):
        ref = json.loads((DATA / "trials.json").read_text(encoding="utf-8"))
        for cohort in ref["cohorts"]:
            for row in cohort["rows"]:
                window = row["window"]
                if row["group"] != "Main" or window == "0–27":
                    continue
                period = window if window in ("2020", "2021") else "All"
                if period != "All" or window == "Blinded":
                    window = "0+"
                key = (
                    cohort["product"],
                    row["age"],
                    row["sex"],
                    period,
                    window,
                    "First",
                    row["health"],
                    row["prior"],
                )
                self.assertEqual(
                    self.index[key],
                    [
                        row[k]
                        for k in ("vDeaths", "vDays", "cDeaths", "cDays", "vN", "cN")
                    ],
                )

    def test_non_overlapping_intervals(self):
        for key, values in self.index.items():
            checks = [
                (4, "0+", ["0–13", "14–27", "28+"]),
                (4, "0–13", ["0–6", "7–13"]),
                (4, "0–6", ["0", "1–6"]),
                (3, "All", ["2020", "2021"]),
                (2, "All", ["Female", "Male"]),
            ]
            if key[4] == "0+":
                checks.append((5, "First", ["Dose 1", "Dose 2"]))
            for dimension, whole, parts in checks:
                if key[dimension] != whole:
                    continue
                children = [
                    key[:dimension] + (v,) + key[dimension + 1 :] for v in parts
                ]
                if all(k in self.index for k in children):
                    # People can contribute to multiple time intervals. Only deaths and time add up.
                    self.assertEqual(
                        values[:4],
                        [sum(self.index[k][i] for k in children) for i in range(4)],
                    )

    def test_second_injection_and_joint_filters(self):
        for product, vn, cn, d1, d2, joint in [
            (
                "Pfizer",
                22798,
                22768,
                [2, 2],
                [14, 13],
                [0, 23345, 0, 25519, 1670, 1825],
            ),
            (
                "Moderna",
                14727,
                14635,
                [4, 3],
                [12, 12],
                [0, 14756, 0, 14952, 1054, 1068],
            ),
        ]:
            for dose, counts in [("Dose 1", d1), ("Dose 2", d2)]:
                self.assertEqual(
                    self.index[product, "All", "All", "All", "0+", dose, "All", "All"][
                        :4:2
                    ],
                    counts,
                )
            self.assertEqual(
                self.index[product, "All", "All", "All", "0", "Dose 2", "All", "All"],
                [0, vn, 0, cn, vn, cn],
            )
            self.assertEqual(
                self.index[
                    product,
                    "18–39",
                    "Female",
                    "2020",
                    "0–13",
                    "Dose 2",
                    "None recorded",
                    "Baseline negative",
                ],
                joint,
            )


if __name__ == "__main__":
    unittest.main()
