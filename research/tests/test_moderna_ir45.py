"""Regression and synthetic boundary checks. No participant-level source required."""

import json
import unittest
from pathlib import Path

import pandas as pd

from scripts import moderna_ir45 as ir

REPORT = json.loads(
    (
        Path(__file__).resolve().parents[1] / "data/trial-integrity/moderna_ir45.json"
    ).read_text()
)


class ModernaIR45(unittest.TestCase):
    def test_clock_restarts_on_dose_two(self):
        dates = pd.Series(
            pd.Timestamp("2020-03-01")
            + pd.to_timedelta([-1, 0, 27, 28, 29, 56, 57, 58], unit="D")
        )
        people = pd.DataFrame(
            {
                "TRT01P": ["Placebo"],
                "TRT01A": ["Placebo"],
                "TR01SDT": [dates[1]],
                "DOSE2DT": [dates[4]],
                "stop": [dates[6]],
            },
            index=["example"],
        )
        events = pd.DataFrame(
            {
                ir.ID: "example",
                "AESTDTC": dates.dt.strftime("%Y-%m-%d"),
                "AEDECOD": ir.PAIN,
            }
        )
        result = ir.subset(events, people)
        self.assertEqual(result.dose.tolist(), [1, 1, 1, 1, 2, 2, 2, 2])
        self.assertEqual(
            result.within.tolist(), [False, True, True, False, True, True, False, False]
        )
        self.assertEqual(
            result.blind.tolist(), [False, True, True, True, True, True, True, False]
        )

    def test_repeated_rows_require_distinct_matches(self):
        two = pd.DataFrame({"term": [ir.PAIN, ir.PAIN], "day": [0, 0]})
        self.assertEqual(ir.matched(two, two.head(1), ["term", "day"]), 1)
        self.assertEqual(ir.matched(two, two, ["term", "day"]), 2)

    def test_people_and_event_margins(self):
        for key, n, p in (
            ("dose1", [11, 8], [11, 7]),
            ("dose2", [14, 15], [13, 13]),
            ("any", [25, 23], [24, 20]),
        ):
            item = REPORT[key]
            self.assertEqual((item["rows"], item["people"]), (n, p))
            for field in ("onset", "grade", "age", "sex"):
                totals = [sum(pair) for pair in zip(*item[field].values())]
                self.assertEqual(totals, p if field in {"sex", "age"} else n)
            self.assertEqual(
                [
                    sum(pair)
                    for pair in zip(*(v["rows"] for v in item["term"].values()))
                ],
                n,
            )
        missing = REPORT["dose2"]
        self.assertEqual(missing["term"][ir.MI]["rows"], [2, 0])
        self.assertEqual(missing["term"][ir.PAIN]["rows"], [4, 3])
        self.assertEqual(missing["term"][ir.DISCOMFORT]["rows"], [8, 12])
        self.assertEqual(missing["serious"], [2, 0])
        self.assertEqual(missing["fatal"], [0, 0])
        self.assertEqual(missing["unresolved"], [1, 1])
        self.assertEqual(REPORT["related_after_dose2"]["people"], [3, 0])
        self.assertEqual(REPORT["related_after_dose2"]["resolved"], 4)

    def test_table_and_filters(self):
        reply, rules = REPORT["reply"], REPORT["filters"]
        self.assertEqual(reply["distinct_keys"], 19)
        self.assertEqual(reply["grade_blank"], [1, 2])
        self.assertEqual(reply["grade_blank"], reply["blank_grade_serious"])
        self.assertEqual(reply["grade_blank"], reply["grade4"])
        self.assertEqual(reply["onset_order_reversals"], [4, 3])
        self.assertTrue(reply["order_matches_participant_sort"])
        self.assertEqual(len(rules), 12)
        self.assertEqual(
            {k for k, v in rules.items() if v["matches_reply"]}, {"study", "initial"}
        )
        self.assertEqual(rules["late"]["dose2"], 23)
        self.assertEqual(REPORT["checks"]["s27"], 48)
        self.assertEqual(REPORT["checks"]["day_zero_clock_known"], 3)
        self.assertEqual(REPORT["checks"]["first_study_day_by_dose"], [2, 29])

    def test_same_terms_and_broader_review(self):
        review = REPORT["clinical_review"]
        for term, values in REPORT["any"]["term"].items():
            self.assertEqual(review["sponsor_people"][term], values["people"])
        self.assertEqual(review["fda_chest_pain"], [10, 5])
        self.assertEqual(review["sponsor_people"][ir.MI], [3, 1])
        self.assertEqual(review["fda_mi_broader"], [5, 2])
        self.assertEqual(review["dose2_week_one_related_chest_pain"], 1)
        self.assertFalse(review["fda_lists_discomfort_count_on_p76"])

    def test_public_output(self):
        public = json.dumps(REPORT)
        for t in (ir.ID, "AESEQ", "AESTDTC", "SITEID", "file://", "TR01SDT"):
            self.assertNotIn(t, public)
        self.assertNotRegex(public, r"\d{4}-\d{2}-\d{2}T\d{2}:|mRNA-1273-P301-US")
