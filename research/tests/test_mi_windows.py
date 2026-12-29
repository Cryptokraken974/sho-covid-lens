"""Synthetic edge cases for blinded MI clocks and the two case checks."""

import json
from unittest import TestCase

import pandas as pd

from scripts.mi_windows import summarize
from scripts.pfizer_day0 import KEY, ROOT
from scripts.pfizer_mi_cases import FALL, MI, relative_minutes, validate_reasons


class InfarctionWindows(TestCase):
    def setUp(self):
        self.p = pd.DataFrame(
            {
                "vac": [True, True, False, False],
                "dose2": [21, 28, 21, None],
                "stop": [44, 27, 40, 1],
            },
            index=list("abcd"),
        )
        self.e = pd.DataFrame(
            {
                "id": list("aabccdd"),
                "day": [0, 22, 27, 21, 41, -1, 2],
                "term": ["A", "B", "A", "B", "B", "A", "A"],
                "serious": [True, False, True, True, False, True, True],
                "fatal": [False, False, False, True, False, False, False],
            }
        )

    def test_right_censor_and_calendar_boundaries(self):
        d = summarize(self.p, self.e)
        self.assertEqual(d["windows"]["d0"]["people"], [1, 0])
        self.assertEqual(d["windows"]["d6"]["through"], [2, 1])
        self.assertEqual(d["windows"]["d6"]["person_days"], [8, 9])
        self.assertEqual(d["windows"]["d27"]["events"], [3, 1])
        self.assertEqual(d["windows"]["blind"]["people"], [2, 1])
        self.assertEqual(d["windows"]["blind"]["serious"], [2, 1])
        self.assertEqual(d["windows"]["blind"]["fatal"], [0, 1])
        self.assertEqual(d["windows"]["blind"]["person_days"], [29, 24])
        self.assertEqual(d["second_doses"], [1, 1])
        self.assertEqual(d["by_dose"]["2"]["d0"]["events"], [0, 1])
        self.assertEqual(d["by_dose"]["2"]["d1_6"]["events"], [1, 0])
        self.assertEqual(d["by_dose"]["1"]["d7_27"]["events"], [1, 0])
        self.assertEqual(d["terms"]["A"]["events"], [2, 0])

    def test_reject_ambiguous_inputs(self):
        for bad in (
            self.e.assign(id="x"),
            self.e.assign(day=None),
            self.e.assign(fatal=1),
        ):
            with self.assertRaises(ValueError):
                summarize(self.p, bad)
        with self.assertRaises(ValueError):
            summarize(self.p.assign(stop=-1), self.e)

    def test_no_events(self):
        d = summarize(self.p, self.e.iloc[:0])
        self.assertEqual(d["windows"]["blind"]["people"], [0, 0])
        self.assertEqual(d["windows"]["blind"]["person_days"], [73, 43])

    def test_minutes_cross_midnight(self):
        minutes = relative_minutes(
            pd.Series(["2025-01-02T00:15", "2025-01-02T14:00"]),
            pd.Series([85500, 36000]),
            pd.Series([1, 1]),
        )
        self.assertEqual(minutes.to_list(), [30, 1680])

    def test_do_not_transfer_attribution_from_an_injury(self):
        z = pd.DataFrame(
            {
                KEY: ["one", "two"],
                "AERELTXT": ["three vessel disease", "fall"],
                "AESTDTC": ["date A", "date B"],
            },
            index=[MI, FALL],
        )
        injury = pd.Series(
            {KEY: "two", "AESER": "N", "AESTDTC": "date B", "AERELTXT": "hypotension"}
        )
        validate_reasons(z, injury)
        z.at[FALL, "AERELTXT"] = "hypotension"
        with self.assertRaises(ValueError):
            validate_reasons(z, injury)

    def test_wording_sensitivity(self):
        for brand, counts, serious in [
            ("moderna", [12, 15], [11, 15]),
            ("pfizer", [10, 11], [10, 10]),
        ]:
            d = json.loads((ROOT / f"{brand}_mi.json").read_text())
            w = d["sensitivity"]["wording"]["windows"]
            self.assertEqual(w["blind"]["people"], counts)
            self.assertEqual(w["blind"]["serious"], serious)
            self.assertEqual(w["d27"]["people"], d["windows"]["d27"]["people"])
            self.assertEqual(w["blind"]["fatal"], d["windows"]["blind"]["fatal"])

    def test_public_case_summary(self):
        raw = (ROOT / "pfizer_mi_cases.json").read_text()
        d = json.loads(raw)
        self.assertEqual(d["checked"], 2)
        self.assertEqual(d["heart_attack"]["rough_hours"], 25)
        self.assertEqual(d["fall"]["rough_hours"], 21)
        for key in [
            "USUBJID",
            "SUBJID",
            "SITEID",
            "AESEQ",
            "AESTDTC",
            "VAX102TM",
            "age_at_enrollment",
        ]:
            self.assertNotIn(key, raw)
