"""Offline regression checks for the aggregate mortality investigation."""

import json
import unittest
from copy import deepcopy

from scripts import fatality


class MortalityEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = fatality.validate(fatality.load())
        cls.series = cls.index["series"]

    def rows(self, key):
        return self.series[key]["rows"]

    def test_inventory_and_links(self):
        manifest = json.loads(fatality.MANIFEST.read_text(encoding="utf-8"))
        fatality.verify_manifest(manifest, self.index["sources"])
        self.assertEqual(len(manifest), 31)
        self.assertEqual(len(self.rows("age-global")), 100)
        self.assertEqual(len(self.rows("age-ward")), 267)
        self.assertEqual(len(self.rows("certificates-single-2023h1")), 107)

    def test_german_children(self):
        rows = self.rows("germany-children")
        self.assertEqual(len(rows), 8)
        self.assertEqual(
            [(r["deaths"], r["base"]) for r in rows if r["age"] == "0–17"],
            [(14, 1484346), (3, 1056276)],
        )
        self.assertTrue(all(r["high"] is None for r in rows if r["deaths"] == 0))

    def test_hospital_status_denominators(self):
        rows = self.rows("hospital-presence")
        unknown = [r for r in rows if r["condition"] == "Unknown status"]
        self.assertTrue(all(r["deaths"] == 0 for r in unknown))
        for age in {r["age"] for r in rows}:
            by_age = [r for r in rows if r["age"] == age]
            self.assertEqual(sum(r["deaths"] for r in by_age), by_age[0]["base"])
        total = next(
            r
            for r in rows
            if r["condition"] == "None recorded" and r["age"] == "All ages"
        )
        self.assertEqual((total["deaths"], total["base"]), (6194, 140145))
        self.assertEqual(
            [
                (r["deaths"], r["base"])
                for r in [
                    self.rows("hospital-named")[0],
                    self.rows("hospital-known")[0],
                ]
            ],
            [(2889, 140145), (2889, 110677)],
        )

    def test_child_denominators(self):
        for suffix, expected in [
            ("cases", 2941166),
            ("ifr", 11629407),
            ("population", 13330355),
        ]:
            rows = self.rows("age-child-" + suffix)
            self.assertEqual((rows[-1]["deaths"], rows[-1]["base"]), (81, expected))
            for field in ("deaths", "base"):
                self.assertEqual(rows[-1][field], sum(r[field] for r in rows[:-1]))
        self.assertEqual(
            [r["deaths"] for r in self.rows("age-child-health")], [61, 20, 12, 27, 22]
        )

    def test_unknowns_stay_distinct_from_observed_zero(self):
        # A rounded 0% on an unlabelled denominator, an explicit zero and
        # a suppressed point with a one-sided upper bound are different.
        matrix = self.rows("age-matrix")
        self.assertEqual(len(matrix), 50)
        self.assertEqual(sum(r["value"] is None for r in matrix), 27)
        for r in matrix:
            self.assertIsNone(r["base"])
            if r["reported"] == 0:
                self.assertIsNone(r["value"])
        cases = self.rows("denmark-cases")
        young = next(r for r in cases if r["age"] == "0–9")
        self.assertEqual((young["deaths"], young["base"], young["value"]), (0, 251, 0))
        first = self.rows("denmark-wave1-30")[0]
        self.assertEqual(
            (first["deaths"], first["value"], first["high"]), (None, None, 0.0132)
        )
        inconsistent = next(
            r for r in self.rows("denmark-wave1-30-raw") if r["value"] == 0.322
        )
        self.assertIsNone(inconsistent["low"])
        self.assertIsNone(inconsistent["high"])
        self.assertIn("0.273", inconsistent["note"])

    def test_adjustment_and_incomplete_kidney_categories(self):
        for key, expected in [
            ("conditions-open-age", 1.09),
            ("conditions-open-full", 0.89),
        ]:
            self.assertEqual(self.series[key]["unit"], "ratio")
            row = next(
                r
                for r in self.rows(key)
                if r["condition"] == "High blood pressure or hypertension"
            )
            self.assertEqual(row["value"], expected)
        cohort = self.rows("conditions-q-risk")
        total = next(
            r
            for r in cohort
            if r["condition"] == "All" and r["sex"] == "Both" and r["age"] == "18–100"
        )
        kidney = [
            r for r in cohort if "chronic kidney disease" in r["condition"].lower()
        ]
        self.assertEqual(len(kidney), 4)
        self.assertEqual(total["base"] - sum(r["base"] for r in kidney), 27163)
        self.assertEqual(total["deaths"] - sum(r["deaths"] for r in kidney), 1218)

    def test_certificate_eligibility_and_release_differences(self):
        for year, none, eligible, due, mentioned in [
            ("2020", 9409, 73743, 73766, 81795),
            ("2021", 9545, 67346, 67350, 77727),
        ]:
            r = self.rows("certificates-burden-" + year)[0]
            self.assertEqual(
                (r["condition"], r["deaths"], r["base"]),
                ("None recorded", none, eligible),
            )
            r = self.rows("certificates-underlying-" + year)[0]
            self.assertEqual((r["deaths"], r["base"]), (due, mentioned))
        for year, period, quarters, difference in [
            ("2022", "2022", 4, 309),
            ("2023", "2023h1", 2, 100),
        ]:
            combined = sum(
                self.rows(f"certificates-named-{year}q{i}")[0]["base"]
                for i in range(1, quarters + 1)
            )
            self.assertEqual(
                combined - self.rows("certificates-single-" + period)[0]["deaths"],
                difference,
            )
        rates = self.rows("certificates-rates-2020") + self.rows(
            "certificates-rates-2021"
        )
        self.assertEqual(sum(r["value"] is None for r in rates), 21)
        # ONS 2020 sheet 2a, rows 74–75 retains four low-count [u] rates.
        retained = [r for r in rates if r["deaths"] < 10 and r["value"] is not None]
        self.assertEqual(len(retained), 4)
        self.assertTrue(all("unreliable" in r["note"] for r in retained))

    def test_validator_detects_corruption(self):
        for change in (
            {"value": float("nan")},
            {"value": 100},
            {"base": 0},
            {"high": 1},
            {"low": 99},
        ):
            table = deepcopy(self.series["age-child-ifr"])
            table["rows"][0].update(change)
            with self.assertRaises(ValueError):
                fatality.check_rows(table)
        table = deepcopy(self.series["age-ward"])
        table["rows"].append(table["rows"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate observation"):
            fatality.check_rows(table)
