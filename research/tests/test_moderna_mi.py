"""Public aggregate regressions for the COVE P301 MI audit."""

import json
import unittest
from pathlib import Path

R = json.loads(
    (
        Path(__file__).resolve().parents[1] / "data/trial-integrity/moderna_mi.json"
    ).read_text()
)
WINDOWS = R["windows"]
CHECKS = R["verification"]
MI = "Myocardial infarction"
ACUTE = "Acute myocardial infarction"


def total(*pairs):
    return [sum(col) for col in zip(*pairs, strict=True)]


class P301Infarctions(unittest.TestCase):
    def test_population_and_clocks(self):
        self.assertEqual(R["order"], ["mRNA-1273", "Placebo"])
        self.assertEqual(R["n"], [15180, 15166])
        self.assertEqual(R["second_doses"], [14727, 14635])
        self.assertEqual(CHECKS["safety_n_as_treated"], [15184, 15162])
        for k, expected in {
            "d0": [0, 0],
            "d6": [0, 0],
            "d13": [1, 1],
            "d27": [1, 2],
            "d55": [5, 4],
            "blind": [11, 15],
        }.items():
            self.assertEqual(WINDOWS[k]["people"], expected)
            self.assertEqual(WINDOWS[k]["events"], expected)
        self.assertEqual(R["either_dose_0_6"]["people"], [0, 0])
        self.assertEqual(R["either_dose_0_27"]["people"], [5, 2])
        self.assertEqual(CHECKS["any_dose_d28_flag"], R["either_dose_0_27"]["people"])
        self.assertEqual(CHECKS["any_dose_d28_related"], [0, 0])

    def test_time_and_rates(self):
        self.assertEqual(WINDOWS["d0"]["person_days"], R["n"])
        self.assertEqual(WINDOWS["blind"]["person_days"], [2209013, 2164832])
        for row in WINDOWS.values():
            self.assertEqual(
                row["per_100k_person_years"],
                [
                    round(n * 36525000 / d, 2)
                    for n, d in zip(row["people"], row["person_days"], strict=True)
                ],
            )
        for k in [
            "after_death",
            "after_discontinuation",
            "after_study_end",
            "on_or_after_unblinding",
        ]:
            self.assertEqual(R["followup_checks"][k], [0, 0])
        for k in ["missing_or_partial_onset", "before_first_dose", "dose_day"]:
            self.assertEqual(CHECKS[k], [0, 0])

    def test_dose_and_outcomes(self):
        masked = WINDOWS["blind"]
        for field in ["events", "serious_events", "fatal_events"]:
            for d in R["by_dose"].values():
                self.assertEqual(
                    total(*(d[k][field] for k in ["d0", "d1_6", "d7_27", "d28plus"])),
                    d["total"][field],
                )
            self.assertEqual(
                total(*(d["total"][field] for d in R["by_dose"].values())),
                masked[field],
            )
            self.assertEqual(
                total(*(d[field] for d in R["terms"].values())), masked[field]
            )
        self.assertEqual(total(*R["subtypes"].values()), masked["events"])
        self.assertEqual(masked["serious"], [10, 15])
        self.assertEqual(masked["fatal"], [2, 4])
        self.assertEqual(R["deaths"]["fatal_mi"], masked["fatal"])
        self.assertEqual(R["deaths"]["among_mi"], masked["fatal"])
        self.assertEqual(R["deaths"]["all"], [16, 15])

    def test_after_unblinding(self):
        post = R["post_unblinding"]
        self.assertEqual(post["people"], [5, 7])
        self.assertEqual(post["n_crossover"], [0, 12649])
        self.assertEqual(post["after_crossover"], [0, 7])
        self.assertEqual(post["within_0_27_of_crossover_dose"], [0, 3])
        self.assertEqual(
            total(post["before_or_on_march_cutoff"], post["after_march_cutoff"]),
            post["people"],
        )
        for k in ["events", "people", "serious", "fatal"]:
            self.assertEqual(
                R["through_release"][k], total(WINDOWS["blind"][k], post[k])
            )
        self.assertEqual(R["through_release"]["fatal"], [4, 4])

    def test_terms_and_releases(self):
        for name in ["all_mi_rows", "ae_adae_matches", "s27_matches"]:
            self.assertEqual(CHECKS[name], 38)
        self.assertEqual(CHECKS["s27_renumbered"], 23)
        hit = CHECKS["word_search"]
        self.assertEqual(hit["coded_without_raw_mention"], 0)
        self.assertEqual(hit["blinded_raw_people"], [12, 15])
        self.assertEqual(hit["extra_people_without_mi"], [1, 0])
        self.assertEqual(
            hit["extra_terms"], {"Nausea": 1, "Acute coronary syndrome": 1}
        )

    def test_published_comparisons(self):
        self.assertEqual(CHECKS["sponsor_serious"], {MI: [7, 9], ACUTE: [3, 6]})
        self.assertEqual(CHECKS["sponsor_any_dose_28"], {MI: [3, 1], ACUTE: [2, 1]})
        self.assertEqual(
            CHECKS["sponsor_open_label"], {MI: [0, 4, 2], ACUTE: [0, 3, 3]}
        )
        self.assertEqual(CHECKS["sponsor_related_acute"], [0, 1])
        self.assertEqual(CHECKS["registry_date"], "2024-03-21")
        self.assertEqual(CHECKS["registry"], {MI: [8, 10], ACUTE: [4, 6]})
        for term in (MI, ACUTE):
            self.assertEqual(
                R["terms"][term]["serious"], CHECKS["sponsor_serious"][term]
            )
            self.assertEqual(
                total(
                    CHECKS["sponsor_serious"][term], CHECKS["registry_difference"][term]
                ),
                CHECKS["registry"][term],
            )
        for item in R["sources"]:
            self.assertTrue(item["url"].startswith("https://"))
            self.assertTrue(item["title"])
        for digest in R["sha256"].values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
