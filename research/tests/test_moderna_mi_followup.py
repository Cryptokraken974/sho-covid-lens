"""Public aggregate regressions, without requiring the restricted P301 records."""

import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/trial-integrity"
REPORT = json.loads((DATA / "moderna_mi_followup.json").read_text())
MI = json.loads((DATA / "moderna_mi.json").read_text())
SECOND = REPORT["groups"]["dose2"]
CROSS = REPORT["groups"]["crossover"]
ALL = REPORT["all"]


class FollowupTests(unittest.TestCase):
    def test_selected_windows(self):
        self.assertEqual(SECOND["n"], MI["by_dose"]["2"]["d7_27"]["events"][0])
        self.assertEqual(CROSS["n"], MI["post_unblinding"]["after_crossover"][1])
        self.assertEqual(SECOND["dose"], {"1": 0, "2": 4})
        self.assertEqual(CROSS["dose"], {"1": 1, "2": 6})
        self.assertEqual(CROSS["injection"], {"1": 0, "2": 0, "3": 1, "4": 6})
        self.assertEqual(CROSS["later_active_doses"], 1)
        self.assertEqual(list(SECOND["day_band"].values()), [0, 1, 3, 0, 0])
        self.assertEqual(list(CROSS["day_band"].values()), [1, 1, 1, 2, 2])
        self.assertEqual(
            sum(list(CROSS["day_band"].values())[:3]),
            MI["post_unblinding"]["within_0_27_of_crossover_dose"][1],
        )
        self.assertEqual(
            REPORT["checks"]["injection_rows"], 2 * SECOND["n"] + 4 * CROSS["n"]
        )

    def test_outcomes_and_margins(self):
        for row in [ALL, SECOND, CROSS]:
            for key in [
                "sex",
                "age_band",
                "day_band",
                "grade",
                "term",
                "related",
                "dose",
                "injection",
            ]:
                self.assertEqual(sum(row[key].values()), row["n"])
            for key in ["serious", "hospitalized", "recovered"]:
                self.assertEqual(row[key], row["n"])
            self.assertEqual(row["fatal"], 0)
            self.assertEqual(row["related"]["NOT RELATED"], row["n"])
            for count in row["conditions"].values():
                self.assertLessEqual(count, row["n"])
        self.assertEqual(ALL["icu"], 6)
        self.assertEqual(ALL["life_threatening"], 5)
        self.assertEqual(ALL["conditions"]["Prior MI"], 4)
        self.assertEqual(ALL["conditions"]["High blood lipids"], 9)
        self.assertEqual(ALL["conditions"]["Hypertension"], 7)
        self.assertEqual(ALL["conditions"]["BMI ≥30"], 6)
        for key in ALL["conditions"]:
            self.assertEqual(
                ALL["conditions"][key],
                SECOND["conditions"][key] + CROSS["conditions"][key],
            )

    def test_reconciled_records(self):
        checks = REPORT["checks"]
        self.assertEqual(checks["dm_age_sex"], 11)
        self.assertEqual(checks["history_rows"], 168)
        self.assertEqual(checks["verified_history_rows"], 158)
        self.assertEqual(checks["hospital_records"], ALL["hospitalized"])
        self.assertEqual(checks["icu_records"], ALL["icu"])
        for group in [SECOND, CROSS]:
            narrative = group["narratives"]
            self.assertEqual(narrative["matched"], group["n"])
            self.assertEqual(narrative["not_related"], group["related"]["NOT RELATED"])
            self.assertEqual(
                narrative["explicit_reason"], group["n"] - group["no_reason_recorded"]
            )
        for key, value in REPORT["narratives"].items():
            self.assertEqual(
                value, SECOND["narratives"][key] + CROSS["narratives"][key]
            )

    def test_procedure_links(self):
        for field in ["coronary_procedure", "echo", "ecg"]:
            self.assertEqual(
                REPORT["checks"]["pr_" + field], REPORT["narratives"][field]
            )
        self.assertEqual(REPORT["checks"]["pr_coronary_or_heart_catheterization"], 5)
        self.assertEqual(ALL["prior_27d_serious"], 3)
        self.assertEqual(ALL["other_treatment_related"], 0)

    def test_safety_reports(self):
        for key, count in {
            "matched": 11,
            "explicit_reason": 0,
            "cioms_linked": 11,
            "sender_unrelated": 10,
            "sender_context": 8,
            "ecrf": 11,
            "ecrf_troponin": 4,
            "cioms_troponin": 7,
        }.items():
            self.assertEqual(REPORT["narratives"][key], count)
        self.assertEqual(ALL["no_reason_recorded"], 11)

    def test_sponsor_window(self):
        sensitivity = REPORT["response45_checks"]
        reply = REPORT["response45"]
        self.assertEqual(sensitivity["d28fl"], reply["all"])
        self.assertEqual(sensitivity["dose1"]["events"], reply["in_reply"])
        self.assertEqual(sensitivity["dose2"]["events"], reply["after_second"])
        self.assertEqual(sensitivity["dose2"]["people"], [13, 13])
        self.assertEqual(sensitivity["dose2"]["related"], [4, 0])
        self.assertEqual(sensitivity["dose2"]["related_mi"], [0, 0])
        self.assertEqual(sensitivity["dose2"]["serious"], [2, 0])
        self.assertEqual(sensitivity["unique_people"], [24, 20])
        self.assertEqual(sensitivity["blinded_rows"], 95)

    def test_public_fields(self):
        raw = json.dumps(REPORT)
        self.assertNotRegex(
            raw, r'US\d{3}[- ]?\d{4}|\b\d{4}-\d{2}-\d{2}\b|USUBJID|/Users/|/private/|@"'
        )
        for field in [
            "reason",
            "notes",
            "admission_offset",
            "from_first",
            "age",
            "day",
            "pages",
        ]:
            self.assertNotIn(f'"{field}":', raw)
        self.assertTrue(
            all(source["url"].startswith("https://") for source in REPORT["sources"])
        )
