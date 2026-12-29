"""Public aggregate regressions for P301 Part A solicited reactions."""

import json
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "data/trial-integrity"
REPORT = json.loads((BASE / "moderna_diaries.json").read_text())
ROWS = REPORT["rows"]


class ModernaDiaries(unittest.TestCase):
    def test_safety_doses(self):
        self.assertEqual(
            [(r["arm"], r["dose"]) for r in ROWS],
            [(a, k) for k in (1, 2) for a in REPORT["order"]],
        )
        self.assertEqual([r["n"] for r in ROWS], [15184, 15162, 14731, 14631])
        self.assertEqual([r["evaluable"] for r in ROWS], [15166, 15151, 14691, 14578])
        self.assertEqual([r["positive"] for r in ROWS], [13317, 7285, 13556, 6255])
        for key, total in REPORT["totals"].items():
            self.assertEqual(sum(r[key] for r in ROWS), total)
        self.assertEqual(REPORT["checks"]["safety_people"], 30346)

    def test_missing_partitions(self):
        for row in ROWS:
            self.assertEqual(row["n"], row["empty"] + row["partial"] + row["complete"])
            self.assertEqual(
                row["n"] * 77,
                sum(row["home_items_" + k] for k in ["absent", "recorded", "not_done"]),
            )
            self.assertEqual(row["empty"], row["clinic_only"] + row["fully_empty"])
            self.assertEqual(
                row["empty"],
                sum(row["empty_" + k] for k in ["positive", "negative", "no_summary"]),
            )
            self.assertEqual(
                row["empty_negative"],
                row["clinic_only_negative"] + row["fully_empty_negative"],
            )
            self.assertEqual(
                row["fully_empty"],
                sum(
                    row["fully_empty_" + k]
                    for k in ["positive", "negative", "no_summary"]
                ),
            )
            self.assertLessEqual(row["all_home_items_not_done"], row["empty"])
            self.assertLessEqual(row["complete_including_clinic"], row["complete"])
            self.assertLessEqual(row["complete"], row["all_home_days_represented"])
            self.assertEqual(row["evaluable"] + row["no_summary"], row["n"])

    def test_zero_and_absent_grades(self):
        t = REPORT["totals"]
        self.assertEqual([t["empty"], t["partial"], t["complete"]], [240, 14936, 44532])
        self.assertEqual([t["clinic_only"], t["clinic_only_negative"]], [117, 111])
        self.assertEqual(
            [
                t["fully_empty_negative"],
                t["fully_empty_positive"],
                t["fully_empty_no_summary"],
            ],
            [0, 1, 122],
        )
        self.assertEqual(t["all_home_items_not_done_negative"], 103)
        for r in ROWS:
            self.assertEqual(sum(r["grade_counts"]), r["evaluable"])
            self.assertEqual(sum(r["grade_counts"][1:]), r["positive"])
            self.assertEqual(
                sum(r["grade_counts"][3:]), r["grade_3_or_higher"]["positive"]
            )

    def test_denominators(self):
        for r in ROWS:
            for series in (r, r["local"], r["systemic"], r["grade_3_or_higher"]):
                complete = series.get("complete", r["complete"])
                self.assertEqual(
                    series["observed_pct"],
                    round(100 * series["positive"] / r["evaluable"], 3),
                )
                self.assertEqual(
                    series["complete_pct"],
                    round(100 * series["complete_positive"] / complete, 3),
                )
                self.assertEqual(
                    series["lower_pct"], round(100 * series["positive"] / r["n"], 3)
                )
                self.assertEqual(
                    series["upper_pct"],
                    round(
                        100 * (series["positive"] + series["unresolved"]) / r["n"], 3
                    ),
                )
                self.assertLessEqual(series["upper_pct"], 100)
            self.assertEqual(
                r["with_home_positive"], r["positive"] - r["empty_positive"]
            )
            self.assertEqual(
                r["with_home_evaluable"],
                r["evaluable"] - r["empty_positive"] - r["empty_negative"],
            )
            self.assertEqual(r["home_only_evaluable"], r["n"] - r["empty"])
            self.assertLessEqual(r["home_only_positive"], r["with_home_positive"])
            self.assertEqual(
                r["without_empty_zero_pct"],
                round(100 * r["positive"] / (r["evaluable"] - r["empty_negative"]), 3),
            )

    def test_linkage(self):
        c = REPORT["checks"]
        self.assertEqual(
            c["summary_any_records"],
            c["solicited_windows"] + c["summary_outside_safety_doses"],
        )
        self.assertEqual(c["source_items"], 4983047)
        for key in [
            "empty_with_unlinked_response",
            "summary_membership_disagreements",
            "source_vs_adar_presence_mismatches",
            "adar_vs_summary_grade_mismatches",
            "any_grade_mismatches",
        ]:
            self.assertEqual(c[key], 0)
        self.assertEqual(REPORT["totals"]["investigator_changes_grade"], 118)
        self.assertEqual(REPORT["totals"]["investigator_changes_zero_to_positive"], 21)

    def test_distinct_people(self):
        flag = REPORT["deviation_check"]
        self.assertEqual(flag["flag_records"], 238)
        self.assertEqual(flag["flagged_people"], 237)
        self.assertEqual(
            flag["empty"], {"people": 227, "with_flag": 201, "without_flag": 26}
        )
        self.assertEqual(flag["flagged_without_empty_home"], 36)
        self.assertEqual(flag["empty_negative"]["people"], 109)
        self.assertEqual(flag["fully_empty"]["people"], 118)
        for key in ["empty", "fully_empty", "empty_negative"]:
            counts = flag[key]
            self.assertEqual(
                counts["with_flag"] + counts["without_flag"], counts["people"]
            )
            self.assertLessEqual(counts["people"], REPORT["totals"][key])

    def test_sources(self):
        self.assertEqual(set(REPORT["source_rows"]), {"face", "vs", "adar", "adarsum"})
        for name, digest in REPORT["sha256"].items():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            self.assertTrue(
                any(
                    v["title"].endswith(name.upper())
                    and v["url"].startswith("https://")
                    for v in REPORT["sources"]
                )
            )


if __name__ == "__main__":
    unittest.main()
