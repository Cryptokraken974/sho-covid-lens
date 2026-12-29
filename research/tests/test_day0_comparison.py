import json
from unittest import TestCase

import pandas as pd
from lens.trial_comparison import estimate, rate_ratio
from scripts.trial_retention import DATA, curve


def load(key):
    return json.loads((DATA / "trial-integrity" / (key + ".json")).read_text())


class Comparisons(TestCase):
    def test_scales_and_intervals(self):
        a = estimate([10, 20], [100, 100])
        b = estimate([20, 10], [100, 100])
        self.assertAlmostEqual(a["efficacy"], 0.5)
        self.assertAlmostEqual(a["difference_low"], -b["difference_high"])
        self.assertAlmostEqual(a["rr_high"], 1 / b["rr_low"])
        self.assertIsNone(estimate([0, 0], [9000, 9000])["efficacy"])
        self.assertIsNone(estimate([0, 3], [40, 50])["rr_low"])
        with self.assertRaises(ValueError):
            estimate([10, 15], [9, 20])
        irr, lo, hi = rate_ratio([16, 15], [3154828, 3107128])
        self.assertAlmostEqual(irr, 1.050539, 5)
        self.assertAlmostEqual(lo, 0.486421, 5)
        self.assertAlmostEqual(hi, 2.281227, 5)
        rev = rate_ratio([15, 16], [3107128, 3154828])
        self.assertAlmostEqual(lo * rev[-1], 1)

    def test_calendar_and_censoring(self):
        out = curve(pd.Series([0, 0, 0]), pd.Series([0, 0, 6]), pd.Series([0, 2, None]))
        self.assertEqual(out["person_days"], 9)
        self.assertEqual(out["deaths"], 1)
        self.assertEqual(out["points"][0]["at_risk"], 3)
        self.assertEqual(out["points"][1]["at_risk"], 1)
        self.assertAlmostEqual(out["points"][1]["km_per_100k"], 33333.3333)
        self.assertIsNone(out["points"][2]["km_per_100k"])

    def test_independent_mortality_totals(self):
        for name, arms in load("retention").items():
            data = load(name.lower() + "_day0")
            for i, arm in enumerate(arms):
                self.assertEqual(sum(arm["ends"].values()), arm["n"])
                allrows = {
                    row["window"]: row for row in data["rows"] if row["group"] == "all"
                }
                self.assertEqual(arm["deaths"], allrows["blind"]["deaths"][i])
                self.assertEqual(arm["person_days"], allrows["blind"]["days"][i])
                self.assertEqual(arm["deaths_through_cut"], allrows["all"]["deaths"][i])
                for point in arm["points"][:4]:
                    rec = allrows["d" + str(point["day"])]
                    self.assertEqual(point["deaths"], rec["deaths"][i])
                    self.assertEqual(point["person_days"], rec["days"][i])

    def test_reporting(self):
        d = load("reporting")
        self.assertEqual(d["late"]["people"], [28, 229])
        self.assertEqual(d["late"]["with_covid_ae"], [20, 220])
        self.assertEqual(d["also_within_blind_dates"]["people"], [28, 219])
        missing = d["missing"]
        self.assertEqual(
            [
                sum(a)
                for a in zip(
                    missing["deaths_with_flag"], missing["deaths_without_flag"]
                )
            ],
            [16, 15],
        )
        self.assertEqual(
            missing["deaths_with_earlier_flag_date"], missing["deaths_with_flag"]
        )
