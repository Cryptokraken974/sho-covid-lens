"""Reconcile study estimates, denominators and published corrections using aggregates only."""

import json
import unittest
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[1] / "data/authors"


def data(key):
    return json.loads((DATA / (key + ".json")).read_text())


def totals(rows):
    return [sum(col) for col in zip(*rows, strict=True)]


ihu = data("ihu")
cases = data("breakthrough")
marseille = data("marseille")
ioannidis = data("ioannidis")
cells = {tuple(r[:6]): r[6:] for r in cases["rows"]}


class AuthorsTests(unittest.TestCase):
    def test_austrian_correction(self):
        rows = data("austria")["rows"]
        self.assertEqual([r["dose"] for r in rows], ["1", "2", "3", "4+"])
        self.assertEqual([r["corrected"][0] for r in rows], [0.33, 0.24, 0.30, 0.44])
        self.assertEqual(rows[0]["originalCovid"], [1.11, 0.59, 2.06])
        self.assertEqual(rows[0]["correctedCovid"], [0.46, 0.27, 0.76])
        self.assertIsNone(rows[-1]["correctedCovid"])
        for r, card in zip(rows, ioannidis[0]["counts"], strict=True):
            self.assertEqual(r["covidDeaths"] + r["nonCovidDeaths"], r["deaths"])
            self.assertEqual(
                (r["covidDeaths"], r["deaths"]), (card["events"], card["total"])
            )

    def test_admission_clock(self):
        all_cases = ihu["rows"][0]["total"]
        self.assertEqual(all_cases, [30423, 535, 487, 544])
        for day, expected in [(27, all_cases[2]), (42, all_cases[1])]:
            self.assertEqual(
                sum(n for _, end, n in ihu["deaths"] if end <= day), expected
            )
        self.assertEqual(sum(n for _, _, n in ihu["deaths"]), 734)

    def test_record_availability(self):
        cohort, late = ihu["rows"][:2]
        self.assertEqual(cohort["values"][2][:2], [14360, 462])
        self.assertEqual(late["values"][2][:2], [933, 116])
        self.assertEqual(late["total"][:2], [12794, 162])
        for r in ihu["rows"]:
            for v in r["values"]:
                if v is not None:
                    self.assertGreaterEqual(v[0], 10)
                    self.assertTrue(0 <= v[2] <= v[1] <= v[0])
            if all(r["values"]):
                self.assertEqual(totals(r["values"]), r["total"])
        for group in ("Age", "Sex", "Care at entry", "Period"):
            parts = [r for r in ihu["rows"] if r["group"] == group]
            self.assertEqual(totals(r["total"] for r in parts), cohort["total"])
        for axis in ("Care", "Age", "Sex"):
            split = [
                r for r in ihu["rows"] if r["group"] == axis + " · 22 Mar – Dec 2021"
            ]
            self.assertEqual(totals(r["total"] for r in split), late["total"])
            if axis == "Care":
                outpatient, direct = split
                self.assertEqual(direct["values"][2][:2], [848, 116])
                self.assertEqual(outpatient["values"][2][:2], [85, 0])
                self.assertEqual(direct["total"][:2], [1392, 141])
        periods = [r for r in ihu["rows"] if r["group"] == "Period"]
        self.assertEqual(len(periods), 7)
        for i in range(3):
            self.assertEqual(
                totals(r["values"][i] for r in periods[4:]), late["values"][i]
            )
        conditions = [r for r in ihu["rows"] if r["group"] == "Recorded conditions"]
        known = totals(cohort["values"][:2])
        self.assertEqual(totals(r["total"] for r in conditions), known)
        self.assertEqual(conditions[0]["total"][:2], [9179, 12])
        for group in ("No recorded condition · age", "No recorded condition · sex"):
            self.assertEqual(
                totals(r["total"] for r in ihu["rows"] if r["group"] == group),
                conditions[0]["total"],
            )

    def test_treatment_denominators(self):
        treatments = ihu["treatments"]
        for r in treatments:
            self.assertEqual(totals([r["out"], r["direct"]]), r["all"])
        self.assertEqual(totals(r["all"] for r in treatments), ihu["rows"][0]["total"])
        complete = totals(r["complete"] for r in treatments)
        self.assertEqual(complete, totals(ihu["rows"][0]["values"][:2]))
        self.assertIn(
            ["Table 3 · combination", 12945, treatments[0]["complete"][0]],
            ihu["checks"],
        )
        fit = next(
            r for r in ihu["models"] if r["term"] == "VACCINATION" and r["published"]
        )
        self.assertEqual([fit["n"], fit["deaths"]], complete[:2])
        self.assertEqual(
            [round(fit[k][0], 3) for k in ("published", "estimate", "firth")],
            [0.29, 0.262, 0.285],
        )

    def test_breakthrough_cells(self):
        self.assertEqual(len(cells), len(cases["rows"]))
        for key, outcomes in cells.items():
            for idx, labels in zip(key, cases["labels"], strict=True):
                self.assertIn(idx, range(len(labels)))
            self.assertGreaterEqual(outcomes[0], 10)
            self.assertTrue(all(0 <= n <= outcomes[0] for n in outcomes[1:]))
        self.assertEqual(cells[(0,) * 6], [14960, 284, 238, 1050])
        vaccinated = cells[0, 0, 0, 2, 0, 0]
        self.assertEqual(vaccinated, [1156, 15, 9, 70])
        self.assertEqual(totals([vaccinated, cells[0, 0, 0, 1, 0, 0]]), cells[(0,) * 6])
        # Each dimension partitions all recipients, including unknown dates and products.
        for axis, parts in [
            (3, [3, 4]),
            (3, range(5, 10)),
            (4, [1, 2]),
            (5, range(1, 6)),
        ]:
            key = [0, 0, 0, 2, 0, 0]
            self.assertEqual(
                totals(cells[tuple(key[:axis] + [i] + key[axis + 1 :])] for i in parts),
                vaccinated,
            )
        self.assertEqual(cells[0, 0, 0, 2, 0, 1][:2], [155, 1])
        self.assertEqual(cells[0, 0, 0, 2, 0, 5][:2], [330, 4])

    def test_death_odds(self):
        for cohort, products in enumerate(([1, 3, 4], [1, 2])):
            for p, count in zip(products, marseille[cohort]["counts"], strict=True):
                self.assertEqual(
                    cells[cohort, 0, 0, p, 0, 0][:2], [count["total"], count["events"]]
                )
        n, died = cells[1, 0, 0, 2, 0, 0][:2]
        m, controls = cells[1, 0, 0, 1, 0, 0][:2]
        self.assertEqual(n + m, 11624)
        crude = died / (n - died) / (controls / (m - controls))
        self.assertAlmostEqual(cases["models"][0]["ratio"], crude, places=6)
        self.assertEqual(round(cases["models"][-1]["ratio"], 2), 0.32)
        alpha = [cells[2, age, 0, 2, 0, 0][1] for age in (1, 2)]
        self.assertEqual(alpha, [1, 6])
        self.assertEqual(sum(alpha), sum(c["published"] for c in cases["checks"][1:3]))

    def test_survey_denominators(self):
        rows = data("ifr")["rows"]
        self.assertEqual(len(rows), 88)
        for r in rows:
            ratio = 100 * r["deaths"] / r["estimatedInfections"]
            # The export rounds estimated infections to three decimal places.
            self.assertAlmostEqual(r["raw"], ratio, delta=1e-6)
            factor = 1 if r["group"].startswith("Older") else 0.95 ** r["months"]
            self.assertAlmostEqual(r["fromCounts"], ratio * factor, delta=1e-6)
        france = next(
            r
            for r in rows
            if r["group"] == "0–59" and r["location"] == "France (Carrat)"
        )
        self.assertEqual(france["reported"], 0.029)
        self.assertEqual(round(france["fromCounts"], 5), 0.03370)

    def test_country_medians(self):
        d = data("ifr")
        self.assertEqual(
            [r["published"] for r in d["summary"]], [0.034, 0.095, 2.9, 4.5]
        )
        for summary in d["summary"]:
            group = summary["group"]
            surveys = [r for r in d["rows"] if r["group"] == group]
            countries = [c for c in d["countries"] if c["group"] == group]
            self.assertEqual(len(surveys), summary["surveys"])
            self.assertEqual(len(countries), summary["countries"])
            for c in countries:
                sub = [r for r in surveys if r["country"] == c["country"]]
                self.assertEqual(len(sub), c["surveys"])
                weights = [r["sampleSize"] for r in sub] if len(sub) > 1 else [1]
                estimate = sum(
                    r["reported"] * w for r, w in zip(sub, weights, strict=True)
                ) / sum(weights)
                self.assertAlmostEqual(c["ifr"], estimate, places=7)
            self.assertEqual(median(c["ifr"] for c in countries), summary["recomputed"])
            for k in ("fromCounts", "withoutWaning", "withFive"):
                self.assertEqual(median(c[k] for c in countries), summary[k])
            self.assertEqual(
                round(summary["recomputed"], 1 if group.startswith("Older") else 3),
                summary["published"],
            )
            self.assertEqual(summary["perMillion"], round(10000 * summary["published"]))

    def test_provenance(self):
        for article in marseille + ioannidis:
            self.assertTrue(
                article["sources"] and article["limits"] and article["answer"]
            )
            self.assertTrue(
                all(s["url"].startswith("https://") for s in article["sources"])
            )
            self.assertTrue(
                all(0 <= c["events"] <= c["total"] for c in article["counts"])
            )
        for source in [cases["source"], *ihu["inputs"], *data("ifr")["sources"]]:
            self.assertRegex(source["sha256"], "^[a-f0-9]{64}$")
