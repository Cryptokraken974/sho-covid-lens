"""Synthetic and fixed-release checks for the Pfizer S1 denominator trace."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_derivation as pf


class DerivationTests(TestCase):
    def test_dose_and_cutoff(self):
        frame = pd.DataFrame(
            {
                "scope": [True, True, True, False, True],
                "TRTA": [*pf.ARMS, *pf.ARMS, ""],
                "ATPTREF": [
                    "VACCINATION 1",
                    "VACCINATION 2",
                    "VACCINATION 1",
                    "VACCINATION 1",
                    "VACCINATION 1",
                ],
                "changed": [True, True, False, False, False],
                "CUTUNBFL": ["", "", "Y", "", ""],
            }
        )
        self.assertEqual(
            pf.eligibility(frame).tolist(), [True, False, False, False, False]
        )

    def test_no_borrowing_from_another_dose(self):
        weeks = pd.DataFrame(
            {
                pf.KEY: ["a"],
                "ATPTREF": ["VACCINATION 1"],
                "AGEGR1N": [2],
                "HIVFL": ["N"],
                "scope": [True],
                "negative": [0],
            }
        )
        af = pd.DataFrame(
            {
                pf.KEY: ["a", "a"],
                "ATPTREF": ["VACCINATION 1", "VACCINATION 2"],
                "scope": [True, True],
                "changed": [False, False],
                "TRTA": pf.ARMS[:1] * 2,
                "CUTUNBFL": ["", ""],
                "KNOWVFL": ["N", "Y"],
                "FATESTCD": ["OCCUR", "OCCUR"],
                "FAOBJ": ["CHILLS", "CHILLS"],
                "AVALC": ["", "N"],
            }
        )
        ac = pd.DataFrame(columns=[*pf.DOSE, "CEOCCUR", "KNOWVFL", "CETERM"])
        trace = pf.follow(weeks, af, ac, af[af.KNOWVFL.eq("Y")])
        self.assertEqual(trace["adfacevd_known_doses"], 0)
        self.assertEqual(trace["in_fda_tables"], 0)
        self.assertEqual(trace["participants_with_other_dose_counted"], 1)

    def test_release(self):
        raw = (pf.ROOT / "pfizer_derivation.json").read_text()
        for value in ["USUBJID", "/Users/", "/private/", "file://", "/home/"]:
            self.assertNotIn(value, raw)
        result = json.loads(raw)
        crosscheck = json.loads((pf.ROOT / "pfizer_assessments.json").read_text())[
            "diary"
        ]["crosscheck"]
        neg = result["negative"]
        self.assertEqual(neg["doses"], crosscheck["seven_with_all_ce_negative"])
        self.assertEqual(
            result["not_done"]["doses"], crosscheck["seven_with_all_ce_not_done"]
        )
        self.assertEqual(neg["participants"], 649)
        self.assertEqual(neg["participant_scope"], 578)
        self.assertEqual(neg["arm_dose_scope"], 577)
        self.assertEqual(neg["adcevd_rows"], 11 * 686)
        self.assertEqual(neg["adcevd_unknown_rows"], 11 * 686)
        self.assertEqual(neg["participants_with_other_dose_counted"], 511)
        self.assertEqual(neg["adfacevd_medication_no"], 685)
        self.assertEqual(result["not_done"]["adfacevd_medication_no"], 3)
        for group in [neg, result["not_done"]]:
            self.assertEqual(group["adfacevd_known_doses"], 0)
            self.assertEqual(group["in_fda_tables"], 0)
        rep = result["reproduction"]
        self.assertEqual(rep["denominators_checked"], 8)
        self.assertEqual(rep["denominators_matched"], 8)
        self.assertEqual(rep["numerators_checked"], 96)
        self.assertEqual(rep["numerators_matched"], 96)
        for row in rep["rows"]:
            self.assertEqual(row["min_n"], row["published_n"])
            self.assertEqual(row["max_n"], row["published_n"])
            self.assertEqual(row["published_events"], row["reconstructed_events"])
