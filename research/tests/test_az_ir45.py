"""Regression checks for the public dose audit. No participant-level input."""

import json
import unittest
from pathlib import Path

from scripts.az_ir45 import dose_counts

DATA = Path(__file__).resolve().parents[1] / "data/trial-integrity"
REPORT = json.loads((DATA / "az_ir45.json").read_text())
MI = json.loads((DATA / "az_mi.json").read_text())


class AzDoseAuditTests(unittest.TestCase):
    def test_primary(self):
        p = REPORT["primary"]
        self.assertEqual(p["n1"], [21587, 10792])
        self.assertEqual(p["n2"], [20773, 9947])
        ae = p["any_ae"]
        self.assertEqual(ae["dose1"], [5736, 1926])
        self.assertEqual(ae["dose2"], [5074, 1797])
        self.assertEqual(ae["either"], REPORT["table_s2"]["all"]["people"])
        self.assertEqual(ae["second_only"], [3035, 1275])
        self.assertEqual(ae["both"], [2039, 522])
        self.assertEqual(
            p["pct_by_dose_then_either"], [[26.6, 17.8], [24.4, 18.1], [40.6, 29.7]]
        )

    def test_blinded_windows(self):
        later = REPORT["six_month"]
        self.assertEqual(later["n1"], [21587, 10793])
        self.assertEqual(later["n2"], [20774, 9950])
        self.assertEqual(later["serious"]["dose2"], [50, 18])
        self.assertEqual(later["serious"]["either"], [109, 57])
        self.assertEqual(later["related_serious"]["dose2"], [0, 0])
        self.assertEqual(later["fatal"]["dose2"], [1, 0])
        for kind in [
            "any_ae",
            "serious",
            "related_serious",
            "medically_attended",
            "special_interest",
            "fatal",
        ]:
            row = later[kind]
            self.assertEqual(
                row, dose_counts(row["dose1"], row["dose2"], row["either"])
            )
            for i in [0, 1]:
                self.assertEqual(
                    row["first_only"][i] + row["both"][i] + row["second_only"][i],
                    row["either"][i],
                )
        with self.assertRaises(ValueError):
            dose_counts([1, 0], [1, 1], [3, 1])
        with self.assertRaises(ValueError):
            dose_counts([3, 0], [2, 1], [1, 1])

    def test_serious_terms(self):
        self.assertEqual(REPORT["order"], MI["order"])
        self.assertEqual(REPORT["n_final"], MI["n"])
        self.assertEqual(
            REPORT["all_serious_people"], MI["followup"]["all_sae"]["people"]
        )
        self.assertEqual(REPORT["verified_serious_terms"], 732)
        self.assertEqual(REPORT["verified_nonserious_terms"], 8)
        self.assertEqual(
            [x["events"] for x in REPORT["terms"]], [[12, 10], [7, 2], [2, 0]]
        )
        self.assertEqual(REPORT["exact_events"], [21, 12])
        self.assertEqual(REPORT["separate_acute_mi"]["events"], [27, 7])
        for k in ["exact_dose1", "exact_dose2"]:
            self.assertIsNone(REPORT[k])

    def test_conditional_balance(self):
        s2 = REPORT["table_s2"]
        self.assertEqual(s2["unreconciled_events"], [0, 4])
        self.assertEqual(s2["all"]["events"], [17491, 6047])
        for i in [0, 1]:
            self.assertEqual(
                s2["all"]["events"][i],
                s2["nonserious"]["events"][i]
                + s2["serious"]["events"][i]
                + s2["unreconciled_events"][i],
            )

    def test_sources_and_limits(self):
        self.assertFalse(REPORT["matching_request_found"])
        self.assertEqual(REPORT["regulator"]["procedure"], "EMA PRAC PAM LEG 103")
        self.assertTrue(
            all(source["url"].startswith("https://") for source in REPORT["sources"])
        )
        self.assertNotRegex(json.dumps(REPORT), r"USUBJID|/Users/|/private/|file://")
