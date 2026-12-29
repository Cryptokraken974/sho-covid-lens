"""Regression and synthetic edge cases for blinded missing assessment analysis."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_assessments as pf


class AssessmentTests(TestCase):
    def test_calendar_split_and_repeated_flags(self):
        p = pd.DataFrame(
            {
                "vac": [True, False, True],
                "VAX101DT": [1, 1, 1],
                "BDCSRDT": [5, 7, 3],
                "DTHDT": [5, 7, None],
                "died": [True, True, False],
            },
            index=pd.Index(list("abc"), name=pf.KEY),
        )
        events = pd.DataFrame({pf.KEY: ["a", "a", "b"], "when": [4, 2, 7]})
        row = pf.summarize(p, events, clock=True)
        self.assertEqual(row["people"], [1, 1])
        self.assertEqual(row["same_day"], [0, 1])
        self.assertEqual(row["time"]["1"]["after_days"], [3, 0])
        self.assertEqual(row["time"]["1"]["remaining_days"], [5, 7])
        self.assertEqual(row["time"]["1"]["after_deaths"], [1, 0])
        self.assertEqual(row["time"]["7"]["after_deaths"], [0, 0])
        self.assertEqual(row["time"]["7"]["remaining_deaths"], [1, 1])
        with self.assertRaises(ValueError):
            pf.summarize(p, events.assign(when=9))

    def test_missing_does_not_span_doses(self):
        d = pd.DataFrame(
            {
                pf.KEY: list("aaabbb"),
                "ref": [1, 1, 23, 1, 1, 1],
                "FATPTNUM": [1, 7, 1, 1, 4, 3],
                "when": [1, 7, 23, 1, 4, 3],
                "missing": [True] * 6,
            }
        )
        self.assertEqual(pf.threshold(d, 2).when.tolist(), [7, 3])
        self.assertEqual(pf.threshold(d, 2, True).when.tolist(), [4])
        self.assertTrue(pf.threshold(d, 7).empty)

    def test_summary_source_review(self):
        audit = json.loads((pf.ROOT / "pfizer_assessments.json").read_text())
        reviewed = audit["diary"]["summary_sources"]
        self.assertEqual(
            reviewed["seven_temperatures_missing"],
            audit["diary"]["crosscheck"]["seven_missed_days"],
        )
        self.assertEqual(reviewed["unplanned_symptom_in_week"], 0)
        self.assertEqual(reviewed["unplanned_temperature_in_week"], 0)
        self.assertEqual(reviewed["ce_negative_with_later_medication_no"], 685)
        self.assertEqual(reviewed["ce_negative_with_medication_no_by_blind_end"], 678)
        self.assertEqual(reviewed["ce_not_done_with_later_medication_no"], 3)
        self.assertEqual(reviewed["ce_not_done_with_medication_no_by_blind_end"], 3)
        self.assertIn("vs", audit["sha256"])
        links = [record["url"] for record in audit["sources"]]
        for target in [
            "2199083603502",
            "2199084011502",
            "csdrg.pdf#page=21",
            "acrf.pdf#page=102",
        ]:
            self.assertTrue(any(link.endswith(target) for link in links))

    def test_release(self):
        export = (pf.ROOT / "pfizer_assessments.json").read_text()
        for value in ["USUBJID", "/Users/", "/private/", "file://", "/home/"]:
            self.assertNotIn(value, export)
        audit = json.loads(export)
        self.assertEqual(audit["people"], [23161, 23159])
        self.assertEqual(audit["deaths"], [16, 15])
        self.assertEqual(audit["direct"]["deaths"], [3, 1])
        self.assertEqual(audit["direct"]["earlier_28d"], [3, 0])
        self.assertEqual(audit["including_illness_visit"]["deaths"], [4, 2])
        diary = audit["diary"]
        self.assertEqual(diary["deaths"], [8, 3])
        self.assertEqual(diary["thresholds"]["consecutive_2"]["deaths"], [4, 0])
        self.assertEqual(diary["thresholds"]["7"]["deaths"], [3, 0])
        c = diary["crosscheck"]
        self.assertEqual(c["seven_missed_days"], 935)
        self.assertEqual(c["seven_with_all_ce_negative"], 686)
        self.assertEqual(
            sum(c["seven_ce_negative_by_arm"]), c["seven_with_all_ce_negative"]
        )
        self.assertEqual(sum(c["seven_by_arm"]), c["seven_missed_days"])
        self.assertEqual(
            c["seven_with_all_ce_negative"] + c["seven_with_all_ce_not_done"],
            c["seven_missed_days"],
        )
        self.assertEqual(c["both"] + c["daily_only"], c["seven_missed_days"])
        self.assertEqual(c["both"] + c["dv_only"], c["dv_distinct_dates"])
        for cohort, rows in [
            (
                audit,
                [
                    audit["direct"],
                    audit["including_illness_visit"],
                    *audit["by_type"].values(),
                ],
            ),
            (diary, diary["thresholds"].values()),
        ]:
            for row in rows:
                for i in [0, 1]:
                    self.assertEqual(
                        row["deaths"][i] + row["other_deaths"][i], cohort["deaths"][i]
                    )
                    self.assertEqual(
                        row["people"][i] + row["others"][i], cohort["people"][i]
                    )
                    self.assertEqual(
                        row["earlier"][i] + row["same_day"][i], row["deaths"][i]
                    )
                    for split in row.get("time", {}).values():
                        self.assertEqual(
                            split["after_days"][i] + split["remaining_days"][i],
                            cohort["person_days"][i],
                        )
                        self.assertEqual(
                            split["after_deaths"][i] + split["remaining_deaths"][i],
                            cohort["deaths"][i],
                        )
