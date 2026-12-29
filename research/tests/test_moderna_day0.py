"""Public aggregate regressions, without participant files."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "trial-integrity"
REPORT = json.loads((ROOT / "moderna_day0.json").read_text())
ROWS = {(r["group"], r["window"]): r for r in REPORT["rows"] + REPORT["sensitivities"]}


def add(*pairs):
    return [sum(col) for col in zip(*pairs, strict=True)]


class ModernaAudit(unittest.TestCase):
    def test_population(self):
        flow = REPORT["flow"]
        self.assertEqual(add(flow["dosed"], flow["no_dose_date"]), flow["valid"])
        self.assertEqual(
            add(flow["valid"], flow["enrollment_issues"]),
            flow["all_randomized_records"],
        )
        self.assertEqual(
            add(flow["per_protocol"], *flow["reasons"].values()), flow["dosed"]
        )
        self.assertEqual(flow["per_protocol"], [14287, 14164])
        self.assertEqual(ROWS["multi", "blind"]["n"], [15181, 15170])
        self.assertIsNone(ROWS["itt", "blind"]["cases"])

    def test_partition(self):
        for window in ["d0", "d6", "d13", "d27", "blind", "all"]:
            a, b, c = (ROWS[g, window] for g in ("all", "in", "out"))
            for k in (
                "n",
                "cases",
                "severe",
                "deaths",
                "ae",
                "sae",
                "case_days",
                "days",
                "ae_upper",
                "sae_upper",
            ):
                self.assertEqual(a[k], add(b[k], c[k]))
            for k in ("ae", "sae"):
                for lower, upper in zip(a[k], a[k + "_upper"], strict=True):
                    self.assertLessEqual(lower, upper)
        self.assertEqual(ROWS["all", "d0"]["days"], ROWS["all", "d0"]["n"])

    def test_case_dates(self):
        row = ROWS["all", "blind"]
        trial = REPORT["replication"]
        self.assertEqual(row["cases"], [75, 844])
        self.assertEqual(
            add(trial["TTCVDC4"]["events"], trial["TTCVDC4"]["prior_infection_censor"]),
            row["cases"],
        )
        self.assertEqual(trial["TTCVDC1"]["per_protocol"], [55, 744])
        self.assertEqual(row["deaths"], [16, 15])
        self.assertEqual(ROWS["all_recorded", "tail"]["deaths"], [24, 20])
        self.assertEqual(
            add(
                ROWS["all", "all"]["deaths"], REPORT["followup"]["deaths_after_cutoff"]
            ),
            [24, 20],
        )

    def test_deviations(self):
        d = REPORT["deviations"]
        self.assertEqual(d["analysis"] + d["screen_failure_rows"], d["raw"])
        self.assertEqual(d["categories"]["Accidental Unblinding"]["people"], [3, 2])
        self.assertEqual(
            add(*(v["rows"] for v in d["categories"].values())),
            d["significant"]["rows"],
        )
