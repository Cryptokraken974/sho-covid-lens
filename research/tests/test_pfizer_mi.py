"""Pfizer S1 myocardial infarction classification and fixed aggregate checks."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_mi as mi


class PfizerInfarction(TestCase):
    def test_terms_are_distinct_from_broader_screen(self):
        a = pd.DataFrame(
            {
                "AEDECOD": [
                    mi.ACUTE,
                    mi.GENERIC,
                    "Acute coronary syndrome",
                    "Myocardial ischaemia",
                    "Cerebral infarction",
                ],
                "AEPTCD": [10000891, 10028596, 10051592, 10028600, 10008118],
                "AETERM": [
                    "NSTEMI",
                    "Prior myocardial infarction",
                    "Suspected MI",
                    "Ischaemia",
                    "Brain infarct",
                ],
                "AELLT": [
                    "STEMI",
                    "Old myocardial infarction",
                    "Acute coronary syndrome",
                    "Ischaemia",
                    "Brain infarct",
                ],
            }
        )
        result = mi.check_words(a)
        self.assertEqual(result["AETERM"]["additional_rows"], 1)
        self.assertEqual(result["AELLT"]["hits"], 2)
        self.assertEqual(result["AEDECOD"]["hits"], 2)
        a.loc[0, "AEPTCD"] = 10028596
        with self.assertRaises(ValueError):
            mi.check_words(a)

    def test_pre_injection_and_unresolved_time(self):
        z = pd.DataFrame(
            {
                "vac": [True, False, True, False],
                "when": [1, 1, 1, 1],
                "VAX101DT": 1,
                "VAX102DT": 29,
                "VAX101TM": 36020,
                "VAX102TM": 36020,
                "AESTDTC": [
                    "1960-01-02T09:59",
                    "1960-01-02T10:00",
                    "1960-01-02",
                    "1960-01-02T10:01",
                ],
            }
        )
        report = mi.same_day(z)
        self.assertEqual(report["1"]["earlier"], [1, 0])
        self.assertEqual(report["1"]["unclear"], [1, 1])
        self.assertEqual(report["2"]["rows"], [0, 0])

    def test_followup_boundaries_and_repeat_events(self):
        p = pd.DataFrame(
            {
                mi.KEY: ["a", "b"],
                "vac": [True, False],
                "VAX101DT": 10,
                "BDCSRDT": [39, 39],
                "STCSRDT": [39, 70],
                "DTHDT": [float("nan"), float("nan")],
                "EOSDCDT": [39, 70],
                "UNBLNDDT": [None, 40],
                "VAX201": ["", "BNT162b2"],
                "VAX201DT": [None, 45],
                "VAX202": ["", "BNT162b2"],
                "VAX202DT": [None, 65],
            }
        ).set_index(mi.KEY)
        z = pd.DataFrame(
            {
                mi.KEY: list("aaabbb"),
                "when": [11, 31, 39, 40, 44, 65],
                "elapsed": [1, 0, 8, 9, 13, 34],
                "serious": True,
                "fatal": False,
                "AESDTH": "N",
            }
        ).join(p, on=mi.KEY)
        z["blind"] = z.when.le(z.BDCSRDT)
        report = mi.additional_windows(p, z)
        self.assertEqual(report["either_dose_0_27"]["events"], [3, 0])
        self.assertEqual(report["either_dose_0_27"]["people"], [1, 0])
        self.assertEqual(report["post_unblinding"]["events"], [0, 3])
        self.assertEqual(report["post_unblinding"]["after_crossover"], [0, 1])
        self.assertEqual(report["through_release"]["people"], [1, 1])
        with self.assertRaises(ValueError):
            mi.additional_windows(p.assign(EOSDCDT=37), z)

    def test_export(self):
        raw = (mi.ROOT / "pfizer_mi.json").read_text()
        for value in ["USUBJID", "AESEQ", "/Users/", "/private/", "file://", "/home/"]:
            self.assertNotIn(value, raw)
        data = json.loads(raw)
        self.assertEqual(data["n"], [23161, 23159])
        for key, expected in {
            "d0": [0, 0],
            "d6": [0, 0],
            "d13": [1, 2],
            "d27": [2, 3],
            "d55": [3, 7],
            "blind": [10, 12],
        }.items():
            self.assertEqual(data["windows"][key]["people"], expected)
        blind = data["windows"]["blind"]
        self.assertEqual(blind["serious"], [10, 10])
        self.assertEqual(blind["fatal"], [0, 2])
        self.assertEqual(data["deaths"]["among_mi"], [0, 3])
        self.assertEqual(data["sensitivity"]["exclude_old"], [10, 11])
        self.assertEqual(data["subtypes"]["STEMI"], [4, 2])
        self.assertEqual(data["subtypes"]["NSTEMI"], [2, 1])
        self.assertEqual(data["either_dose_0_27"]["people"], [3, 4])
        self.assertEqual(data["post_unblinding"]["people"], [4, 2])
        self.assertEqual(
            data["post_unblinding"]["within_0_27_of_crossover_dose"], [0, 2]
        )
        self.assertEqual(data["through_release"]["people"], [14, 14])
        self.assertEqual(data["through_release"]["fatal"], [1, 2])
        self.assertEqual(data["followup_checks"]["end_on_recorded_death"], [16, 15])
        checks = data["verification"]
        self.assertTrue(checks["table44_match"] and checks["sponsor_serious_match"])
        self.assertEqual(checks["unmatched_search_rows"], 0)
        self.assertTrue(
            all(x == 28 for x in checks["matching_s1_search_rows"].values())
        )
        self.assertTrue(
            all(
                x["hits"] == 28 and x["additional_rows"] == 0
                for x in checks["word_search"].values()
            )
        )
        broader = data["sponsor_search"]
        self.assertEqual(broader["events"], [11, 17])
        self.assertEqual(broader["people"], [11, 15])
        self.assertEqual(broader["resolving_without_end_date"], [1, 0])
        self.assertEqual(broader["outcomes"]["sequelae"], [0, 1])
