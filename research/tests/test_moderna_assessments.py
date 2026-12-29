"""Consistency tests using only the disclosure-limited reports."""

import json
import unittest
from pathlib import Path

from lens.trial_comparison import rate_ratio

ROOT = Path(__file__).resolve().parents[1] / "data" / "trial-integrity"


def read(key):
    return json.loads((ROOT / (key + ".json")).read_text())


def add(*parts):
    return [sum(col) for col in zip(*parts, strict=True)]


A = read("moderna_assessments")
T = A["follow_up"]
D = A["profiles"]
REASONS = read("assessment_reasons")
PREVIOUS = read("reporting")["missing"]


class Assessments(unittest.TestCase):
    def test_population(self):
        day0 = next(
            row
            for row in read("moderna_day0")["rows"]
            if row["window"] == "blind" and row["group"] == "all"
        )
        for key in ["days", "deaths", "n"]:
            self.assertEqual(T["all"][key], day0[key])
            self.assertEqual(add(T["ever"][key], T["never"][key]), day0[key])
        self.assertEqual(T["ever"]["n"], REASONS["people"])
        self.assertEqual(T["ever"]["deaths"], REASONS["deaths"])
        self.assertEqual(T["ever"]["deaths"], PREVIOUS["deaths_with_flag"])
        self.assertEqual(T["never"]["deaths"], PREVIOUS["deaths_without_flag"])
        self.assertEqual(T["consecutive"]["n"], REASONS["codes"]["P07.03"]["people"])
        self.assertEqual(
            sum(T["consecutive"]["deaths"]), REASONS["codes"]["P07.03"]["deaths"]
        )
        self.assertEqual(T["within_28_latest"], [2, 2])
        self.assertEqual(T["in_window"]["deaths"], [8, 1])
        self.assertEqual(
            T["known_deaths"]["before_disclosure"], {"ever": [8, 1], "all": [16, 16]}
        )
        self.assertEqual(
            sum(T["per_protocol"]["deaths"]), REASONS["review"]["per_protocol"]
        )

    def test_time_splits(self):
        for split in T["time"].values():
            for metric in ("days", "deaths"):
                self.assertEqual(
                    add(split["after"][metric], split["other"][metric]),
                    T["all"][metric],
                )
        for gap, label in [
            ("1", "deaths_with_earlier_flag_date"),
            ("28", "deaths_with_earlier_flag_by_28_days"),
        ]:
            self.assertEqual(T["time"][gap]["after"]["deaths"], PREVIOUS[label])
        self.assertEqual(T["time"]["1"]["after"]["days"], [241787, 252601])
        ratio, low, high = rate_ratio([8, 1], [241787, 252601])
        self.assertAlmostEqual(ratio, 8.35780, places=5)
        self.assertLess(low, ratio)
        self.assertGreater(high, 300)
        self.assertEqual(T["time"]["56"]["after"]["deaths"], [5, 0])

    def test_landmark_followup(self):
        prev = T["all"]
        for day, data in T["landmarks"].items():
            total = {key: add(data["prior"][key], data["other"][key]) for key in prev}
            if day == "0":
                self.assertEqual(total, T["all"])
            for key, vals in total.items():
                for x, y in zip(vals, prev[key], strict=True):
                    self.assertLessEqual(x, y)
            prev = total

    def test_deduplication(self):
        checks = A["checks"]
        self.assertEqual(checks["n"], 9)
        self.assertEqual(checks["fatal_rows"], 12)
        self.assertEqual(checks["review_matches"], sum(T["all"]["deaths"]))
        self.assertEqual(checks["prior_to_fatal_onset"], 9)
        self.assertEqual(sum(checks["autopsy"].values()), 9)
        self.assertEqual(D["causes"]["Death"], 2)
        self.assertEqual(D["review_causes"]["Death"], 1)
        self.assertEqual(D["review_causes"]["Toxicity to various agents"], 1)
        self.assertEqual(sum(D["review_causes"].values()), 9)
        for label in [
            "causes",
            "since_first",
            "since_latest",
            "since_flag",
            "to_fatal_onset",
            "first_flag",
        ]:
            self.assertEqual(sum(D[label].values()), 9)
        self.assertEqual(sum(D["since_second"].values()), 8)
        self.assertEqual(list(D["since_first"].values())[:5], [0] * 5)
        self.assertEqual(list(D["since_latest"].values())[:4], [0] * 4)

    def test_pooled_profiles(self):
        for label in ["age", "sex", "screen"]:
            cells = list(D[label].values())
            self.assertEqual(add(*(v["at_entry"] for v in cells)), T["ever"]["n"])
            self.assertEqual(sum(v["deaths"] for v in cells), 9)
            self.assertEqual(sum(v["other_deaths"] for v in cells), 22)
        for dim in ("age", "sex", "risk", "screen", "history"):
            for cell in D[dim].values():
                self.assertIsInstance(cell["deaths"], int)
                self.assertEqual(cell["people"], sum(cell["at_entry"]))
                self.assertLessEqual(cell["deaths"], cell["people"])
        self.assertEqual(
            D["history"]["Ongoing history without trial risk flag"]["deaths"], 3
        )
