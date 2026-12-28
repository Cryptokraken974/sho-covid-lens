"""Regression checks that need only the frozen, aggregate report files."""

import json
import unittest
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data/outcomes"


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


class OutcomeChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ons = load("ons")
        cls.index = load("index")
        groups = [load(k) for k in ("severe", "effectiveness", "pcr", "safety")]
        cls.estimates = [e for group in groups for e in group["estimates"]]
        cls.findings = [e for group in groups for e in group["findings"]]

    def test_links_and_intervals(self):
        sources = {s["id"]: s for s in self.index["sources"]}
        ids = {e["id"] for e in self.estimates}
        self.assertEqual(len(ids), len(self.estimates))
        self.assertEqual(len(ids), 170)
        self.assertEqual(len(sources), 30)
        self.assertEqual(len({f["id"] for f in self.findings}), 17)
        for source in sources.values():
            self.assertRegex(source["sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(source["url"].startswith("https://"))
        for e in self.estimates:
            for field in (
                "products",
                "population",
                "period",
                "variant",
                "prior",
                "window",
                "comparator",
                "unit",
                "design",
                "limitations",
                "adjustment",
                "dose",
            ):
                self.assertTrue(e[field])
            self.assertLessEqual(e["low"], e["value"])
            self.assertLessEqual(e["value"], e["high"])
        for item in self.findings + self.estimates + self.index["trials"]:
            self.assertTrue(item["refs"])
            for ref in item["refs"] + item.get("safetyRefs", []):
                self.assertIn(ref["id"], sources)
                self.assertTrue(ref["at"])
            for key in item.get("estimateIds", []):
                self.assertIn(key, ids)

    def test_trial_replay_and_subgroup_gap(self):
        for trial in self.index["trials"]:
            calc = trial["calc"]
            a, b = calc["cases"]
            n, m = calc["base"]
            self.assertAlmostEqual(
                100 * (1 - (a / n) / (b / m)), calc["reported"], delta=0.05
            )
        for p, arms in self.index["france"].items():
            gap = [a - b for a, b in zip(arms["admit"], arms["ageSum"])]
            self.assertEqual(gap, [6, 25, 29584] if p == "az" else [0] * 3)
            self.assertEqual(gap, arms["gap"])

    def test_correction_is_visible_without_count_revisions(self):
        def series(k):
            return self.ons["series"]["Both|All|covid|" + k]

        def old(x):
            return x[7] if len(x) > 7 else x

        exceptions = []
        removed = fourth = 0
        for i, m in enumerate(self.ons["months"]):
            a = series("3plus")[i]
            b = series("none")[i]
            if a[3] is not None:
                self.assertLess(old(a)[3], old(b)[3])
                if a[3] >= b[3]:
                    exceptions.append(m)
            delta = old(a)[2] - a[2]
            extra = series("4early")[i][2] + series("4plus")[i][2]
            removed += delta
            fourth += extra
            self.assertLessEqual(abs(delta - extra), 1)
        self.assertEqual(exceptions, ["2022-09", "2022-10", "2022-11"])
        self.assertEqual(self.ons["audit"]["booster"]["exceptions"], exceptions)
        self.assertEqual((removed, fourth), (12324740, 12324738))
        self.assertEqual(series("3plus")[19][1:6], [358, 1300249, 100, 88.7, 111.4])

    def test_suppression_and_coverage(self):
        series = self.ons["series"]
        self.assertEqual(len(series) * 26, 14040)
        exposure = rate = 0
        for values in series.values():
            self.assertEqual(len(values), 26)
            for x in values:
                if len(x) > 7:
                    self.assertEqual(x[1], x[7][1])
                    exposure += int(x[2] != x[7][2])
                    rate += int(x[3] != x[7][3])
                if x[1] == "<3" or not x[2]:
                    self.assertEqual(x[3:6], [None] * 3)
                elif x[3] is not None:
                    self.assertLessEqual(x[4], x[3])
                    self.assertLessEqual(x[3], x[5])
        self.assertEqual((exposure, rate), (1373, 1147))
        self.assertNotIn("Female|18-39|other|3plus", series)

    def test_same_window_different_exposures(self):
        rows = {e["id"]: e for e in self.estimates}
        matched = [rows["safety-en-m-" + k] for k in ("m2", "p2", "a2", "before")]
        for k in ("population", "study", "window", "unit", "outcome", "measure"):
            self.assertEqual(len({e[k] for e in matched}), 1)
        self.assertEqual([e["value"] for e in matched], [97, 11, 14, 16])
        for p in self.index["france"]:
            for v in ("omicron", "delta"):
                for t in (2, 5, 10, 15, 20, 25):
                    e = rows[f"effectiveness-eng-{p}-{v}-{t}"]
                    self.assertEqual(e["outcome"], "Symptomatic disease")
                    self.assertEqual(e["dose"], "Dose 2")
                    self.assertEqual(e["variant"].lower(), v)
                    self.assertEqual(e["products"], [p])
