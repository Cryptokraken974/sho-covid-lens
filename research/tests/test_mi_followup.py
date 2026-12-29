"""Exposure allocation and public reconciliation for the selected MI reports."""

import json
import unittest
from pathlib import Path


def data(name):
    file = (
        Path(__file__).resolve().parents[1] / "data/trial-integrity" / (name + ".json")
    )
    return json.loads(file.read_text())


RESULT = data("mi_followup")


class ExposureTime(unittest.TestCase):
    def test_blind_dose_two(self):
        for label, n in (("assigned", [14727, 14635]), ("received", [14728, 14634])):
            z = RESULT["dose2"][label]
            rows = [z["vaccine"], z["placebo"]]
            self.assertEqual([r["all"]["enter"] for r in rows], n)
            for key, expected in [
                ("0", [0, 0]),
                ("1-6", [0, 0]),
                ("7-13", [1, 0]),
                ("14-20", [2, 0]),
                ("21-27", [1, 0]),
                ("7-27", [4, 0]),
                ("0-27", [4, 0]),
                ("all", [10, 11]),
            ]:
                self.assertEqual([r[key]["people"] for r in rows], expected)
            self.assertEqual(z["fisher_two_sided"], 0.12498)
            self.assertLess(z["per_100k"][1], 0)
        self.assertEqual(RESULT["dose2"]["mismatches"], [6, 7])
        self.assertEqual(RESULT["dose2"]["mismatch_cases"], 0)
        self.assertEqual(
            RESULT["dose2"]["assigned"]["vaccine"]["7-27"]["person_days"], 308925
        )
        self.assertEqual(
            RESULT["dose2"]["assigned"]["placebo"]["7-27"]["person_days"], 306974
        )

    def test_crossover(self):
        for brand, events, days, before in [
            ("moderna", [1, 6], 1287239, 39709),
            ("pfizer", [1, 1], 873628, 157711),
        ]:
            x = RESULT[brand]
            old = data(brand + "_mi")["post_unblinding"]
            self.assertEqual(x["before_days"], before)
            self.assertEqual(x["since_first"]["all"]["person_days"], days)
            self.assertEqual(x["since_first"]["all"]["enter"], old["n_crossover"][1])
            self.assertEqual(
                x["since_first"]["all"]["people"], old["after_crossover"][1]
            )
            self.assertEqual(x["since_first"]["0-27"]["people"], 1)
            phases = [x["dose1"], x["dose2"]]
            self.assertEqual([v["all"]["people"] for v in phases], events)
            self.assertEqual(sum(v["all"]["person_days"] for v in phases), days)
            self.assertEqual(
                sum(v["0-27"]["people"] for v in phases),
                old["within_0_27_of_crossover_dose"][1],
            )
            self.assertEqual(x["before_cases"], 0)
        self.assertEqual(RESULT["moderna"]["cases_with_check"], 0)
        self.assertEqual(RESULT["pfizer"]["safety_16_plus"], 19525)

    def test_margins_and_timing(self):
        baselines = RESULT["baseline"]
        for cohort, n in [
            ("moderna", 12649),
            ("pfizer", 19661),
            ("placebo", 14635),
            ("vaccine", 14727),
        ]:
            row = baselines[cohort]
            self.assertEqual(row["Male"] + row["Female"], n)
            ages = (
                ["Under 16", "16–55", ">55"]
                if cohort == "pfizer"
                else ["18–54", "55–64", "65–74", "75+"]
            )
            self.assertEqual(sum(row[k] for k in ages), n)
            self.assertTrue(all(0 <= v <= n for v in row.values()))
        self.assertEqual(RESULT["dose2"]["selected_days"], [12, 14, 20, 24])
        self.assertEqual(RESULT["moderna"]["elapsed_days"]["dose1"], [2])
        self.assertEqual(
            RESULT["moderna"]["elapsed_days"]["dose2"], [8, 14, 38, 50, 70, 71]
        )
        self.assertEqual(RESULT["pfizer"]["elapsed_days"]["since_first"], [15, 46])
        self.assertEqual(
            [baselines[b]["Prior MI"] for b in ("vaccine", "placebo")], [178, 169]
        )
        self.assertEqual(baselines["pfizer"]["Under 16"], 49)

    def test_day_zero_belongs_to_new_dose(self):
        try:
            import pandas as pd

            from scripts.mi_followup import crossover
        except ModuleNotFoundError as e:
            self.skipTest(str(e))
        # One onset at dose 2, one earlier, one single-dose recipient.
        out = crossover(
            *[
                pd.Series(v)
                for v in ([0, 0, 0], [6, 9, 10], [1, 1, 1], [4, 4, None], [4, 1, 10])
            ]
        )
        self.assertEqual(out["before_days"], 3)
        self.assertEqual(out["dose1"]["0"]["people"], 1)
        self.assertEqual(out["dose2"]["0"]["people"], 1)
        self.assertEqual(out["dose2"]["all"]["enter"], 1)
        self.assertEqual(out["since_first"]["all"]["person_days"], 15)
        self.assertEqual(out["dose1"]["all"]["person_days"], 14)
