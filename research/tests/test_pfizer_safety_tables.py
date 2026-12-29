"""Regression cases for the C4591001 S1 safety table reconstruction."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_safety_tables as s


class SafetyTables(TestCase):
    def setUp(self):
        people = pd.DataFrame(
            {
                s.KEY: list("abcdef"),
                "TRT01AN": [8, 9, 8, 8, 9, 8],
                "PHASEN": 3,
                "SAFFL": "Y",
                "AGEGR1N": [2, 5, 1, 2, 2, 2],
                "HIVFL": ["N", "N", "N", "Y", "N", "N"],
                "MULENRFL": ["N", "N", "N", "N", "Y", "N"],
                "VAX101DT": 10,
                "BDCSRDT": 50,
                "DS3KFL": ["Y", "N", "N", "N", "N", "N"],
            }
        ).set_index(s.KEY)
        self.p = s.populations(people)
        self.a = pd.DataFrame(
            {
                s.KEY: list("aaabbbcdef"),
                "AESEQ": [1, 2, 3, 1, 2, 3, 1, 1, 1, 1],
                "AECAT": "ADVERSE EVENT",
                "AETERM": "example",
                "SAFFL": "Y",
                "VPHASEN": [1, 2, 3, 1, 1, 0, 1, 1, 1, 2],
                "ASTDT": [10, 30, 51, 10, 20, 10, 10, 10, 10, 50],
                "VAX101DT": 10,
                "V01DT": 30,
                "V02OBDT": 200,
                "UNBLNDDT": 51,
                "BDCSRDT": 50,
                "ATOXGRN": [3, 4, 3, 1, 2, 1, 1, 1, 1, 3],
                "ATOXGR": ["GRADE 3", "GRADE 4"] + [""] * 8,
                "AESER": ["N", "Y"] + ["N"] * 8,
                "AREL": "NOT RELATED",
                "AEOUT": "RECOVERED",
                "AEACN": "",
                "AESUBJDC": "N",
                "ASTDTF": "",
            }
        )

    def test_population_and_boundaries(self):
        self.assertEqual(self.p.index[self.p.month1].tolist(), list("abf"))
        self.assertEqual(self.p.index[self.p.six_months].tolist(), ["a"])
        self.a.loc[3, "AECAT"] = "MEDICATION ERROR"
        self.a.loc[4, ["UNBLNDDT", "BDCSRDT"]] = [20, 19]
        f = s.classify(self.p, self.a)
        self.assertEqual(f.index[f.month1].tolist(), [0, 1])
        self.assertEqual(f.index[f.blind].tolist(), [0, 1, 9])
        self.assertEqual(f.index[f.six_months].tolist(), [0, 1, 2])
        self.assertEqual(f.index[f.month1_severe].tolist(), [0])
        self.assertEqual(f.index[f.month1_serious].tolist(), [1])
        self.assertEqual(f.index[f.month1_grade4].tolist(), [1])

    def test_related_and_serious_on_different_events(self):
        self.a.loc[0, "AREL"] = "RELATED"
        f = s.classify(self.p, self.a)
        row = s.summarize(self.p, self.a, f, "month1", "all")
        self.assertEqual(row["any"], [1, 1])
        self.assertEqual(row["serious"], [1, 0])
        self.assertEqual(row["related"], [1, 0])
        self.assertEqual(row["serious_related"], [0, 0])
        self.assertEqual(row["serious_severe"], [0, 0])
        self.assertEqual(row["grade_3_or_4"], [1, 0])
        self.assertGreater(len(row["csr_comparison"]["differences"]), 0)

    def test_aggregate_export(self):
        raw = (s.ROOT / "pfizer_safety_tables.json").read_text()
        for item in ["USUBJID", "AESEQ", "/Users/", "/private/", "file://", "/home/"]:
            self.assertNotIn(item, raw)
        data = json.loads(raw)
        self.assertEqual(data["checks"]["csr"], {"matched": 195, "checked": 195})
        self.assertEqual(data["checks"]["fda"], {"matched": 72, "checked": 72})
        windows = data["windows"]
        self.assertEqual(windows["month1"]["all"]["n"], [21926, 21921])
        self.assertEqual(windows["month1"]["all"]["severe"], [262, 150])
        self.assertEqual(windows["blind"]["all"]["serious"], [268, 268])
        self.assertEqual(windows["blind"]["all"]["fatal"], [15, 14])
        self.assertEqual(windows["six_months"]["all"]["n"], [12006])
        self.assertEqual(data["age_12_15_outside_16plus"], [1131, 1129])
        for rows in windows.values():
            for metric in [
                "n",
                "event_records",
                "day_zero",
                "grade_3_or_4",
                *s.METRICS,
            ]:
                combined = [
                    a + b
                    for a, b in zip(
                        rows["16–55"][metric], rows[">55"][metric], strict=True
                    )
                ]
                self.assertEqual(rows["all"][metric], combined)
