"""Public aggregate checks for the Moderna missing assessment audit."""

import json
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "data/trial-integrity"
REPORT = json.loads((BASE / "assessment_reasons.json").read_text())


class AssessmentReasons(unittest.TestCase):
    def test_population(self):
        old = json.loads((BASE / "reporting.json").read_text())["missing"]
        self.assertEqual(REPORT["people"], old["people"])
        self.assertEqual(REPORT["deaths"], old["deaths_with_flag"])
        self.assertEqual(REPORT["deaths"], [8, 1])
        self.assertEqual(
            {k: v["people"] for k, v in REPORT["codes"].items()}, old["codes"]
        )
        for key in ["flags", "flags_in_deaths"]:
            self.assertEqual(sum(v[key] for v in REPORT["codes"].values()), REPORT[key])
        counts = REPORT["people_by_flag_count"]
        self.assertEqual(sum(counts.values()), sum(REPORT["deaths"]))
        self.assertEqual(
            sum(int(k) * v for k, v in counts.items()), REPORT["flags_in_deaths"]
        )

    def test_review(self):
        r = REPORT["review"]
        for key in ["dv_matches", "suppdv_matches", "minor_include_all"]:
            self.assertEqual(r[key], 5215)
        for key in ["dated_before_death", "severity_agreements"]:
            self.assertEqual(r[key], 12)
        self.assertEqual(r["duplicates_person_code_day"], 0)
        self.assertEqual(r["decision_dates_after_death"], 5)
        self.assertEqual(r["decision_dates_after_cutoff"], 4)
        self.assertEqual(r["per_protocol"], 8)
        self.assertEqual(r["excluded_missing_dose_two"], 1)

    def test_decision_timing(self):
        timing = REPORT["review"]["timing"]
        self.assertEqual(timing["dated_flags"], REPORT["flags"])
        self.assertEqual(timing["undated_flags"], 0)
        self.assertEqual(timing["undated_people"], [0, 0])
        self.assertEqual(timing["review_before_deviation"], 5)
        for key in ["by_blind_end", "also_before_death"]:
            self.assertEqual(timing[key], {"people": [1390, 1424], "deaths": [6, 0]})
        self.assertEqual(
            timing["also_after_or_on_deviation_and_dose"],
            {"people": [1389, 1420], "deaths": [6, 0]},
        )

    def test_diary(self):
        d = REPORT["diary"]
        self.assertEqual(d["daily_by_dose"], [3, 3])
        self.assertEqual(d["confirmed_consecutive_gaps"], sum(d["daily_by_dose"]))
        self.assertEqual([d["empty_home_days"], d["expected_home_days"]], [18, 42])
        self.assertEqual(d["clinic_flags"], d["post_dose_vital_sets"])
        self.assertEqual(d["clinic_no_reaction_entries"], 1)
        self.assertEqual(d["clinic_partial_reaction_entries"], 1)
        self.assertEqual(d["people"], 7)
        self.assertEqual(d["empty_home_days"], d["source_confirmed_home_days"])
        self.assertEqual(d["source_clinic_items_not_done"], 17)

    def test_specimens(self):
        s = REPORT["samples"]
        self.assertEqual(s["flags"] + REPORT["diary"]["flags"], 12)
        self.assertEqual(s["people"], 3)
        self.assertEqual(s["same_day_result"], 4)
        self.assertEqual(s["same_day_result_and_not_done"], 1)
        self.assertEqual(
            [s["undated_saliva_negative_reason"], s["undated_saliva_not_done"]], [8, 16]
        )

    def test_provenance(self):
        for item in REPORT["sources"]:
            self.assertTrue(item["url"].startswith("https://"))
            self.assertTrue(item["title"])
        for name, digest in REPORT["sha256"].items():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertTrue(
                any(item["title"].endswith(name.upper()) for item in REPORT["sources"])
            )


if __name__ == "__main__":
    unittest.main()
