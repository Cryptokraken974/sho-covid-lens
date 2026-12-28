"""Regression tests for the public evidence tables. Raw downloads are optional."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import comparison


class ComparisonEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = comparison.load()
        cls.index = comparison.validate(cls.data)
        cls.series = cls.index["series"]

    def rows(self, key):
        return self.series[key]["rows"]

    def test_inventory_and_links(self):
        manifest = json.loads(comparison.MANIFEST.read_text(encoding="utf-8"))
        sources = self.index["sources"]
        comparison.verify_manifest(manifest, sources)
        self.assertEqual(
            {e["id"] for e in manifest} - sources.keys(),
            {"review-denmark-input", "review-germany-input"},
        )
        with self.assertRaisesRegex(ValueError, "inventory"):
            comparison.verify_manifest(manifest[1:], sources)
        broken = deepcopy(self.data)
        broken["early"]["series"][0]["refs"][0]["id"] = "missing-source"
        with self.assertRaisesRegex(ValueError, "Unresolved reference"):
            comparison.validate(broken)
        broken = deepcopy(self.data)
        broken["named"]["findings"][0]["seriesIds"].append("missing-series")
        with self.assertRaisesRegex(ValueError, "Unknown series"):
            comparison.validate(broken)

    def test_fingerprint_detects_same_size_changes(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / "test.txt"
            source = {"test": {"file": path.name, "url": "https://example.org"}}
            path.write_bytes(b"abc")
            original = comparison.manifest(source, folder)
            path.write_bytes(b"abd")
            updated = comparison.manifest(source, folder)
            self.assertNotEqual(original[0]["sha256"], updated[0]["sha256"])

    def test_invalid_cells(self):
        for mutation in [
            {"value": float("nan")},
            {"low": -1},
            {"high": 0.1},
            {"events": True},
            {"events": 22},
            {"base": 0},
            {"base": 20},
            {"value": None, "low": None, "high": None, "note": ""},
            {"window": ""},
            {"sex": "unlabelled"},
        ]:
            with self.subTest(mutation=mutation):
                series = deepcopy(self.series["korea-deaths"])
                series["rows"][0].update(mutation)
                with self.assertRaises(ValueError):
                    comparison.check_rows(series)
        series = deepcopy(self.series["review-fr-death"])
        series["rows"][0]["controlEvents"] = series["rows"][0]["controlBase"] + 1
        with self.assertRaisesRegex(ValueError, "exceed"):
            comparison.check_rows(series)
        series = deepcopy(self.series["named-ioannidis"])
        series["rows"].append(series["rows"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            comparison.check_rows(series)
        series["unit"] = "per million"
        with self.assertRaisesRegex(ValueError, "scale"):
            comparison.check_rows(series)

    def test_health_restricted_infections_and_suppressed_cells(self):
        restricted = [
            r
            for key in self.series
            if key.startswith("review-ifr-")
            for r in self.rows(key)
        ]
        self.assertEqual(len(restricted), 50)
        self.assertEqual(
            {(r["health"], r["product"]) for r in restricted},
            {("None recorded", "Infection")},
        )
        upper = self.rows("review-ifr-wave1-30")[0]
        self.assertEqual(
            (upper["events"], upper["value"], upper["high"]), (None, None, 132)
        )
        children = self.rows("review-ifr-children")
        self.assertTrue(any(r["events"] == r["value"] == 0 for r in children))
        total = next(r for r in children if r["age"] == "0–17")
        self.assertEqual((total["events"], total["base"]), (3, 1056276))
        self.assertEqual(self.rows("review-ifr-omicron-30")[0]["value"], 62)
        self.assertEqual(self.rows("review-ifr-omicron-60")[0]["value"], 102)

    def test_france_keeps_day_zero_and_matched_arms(self):
        for key, expected in [("review-fr-death", 7957), ("review-fr-admit", 43158)]:
            first = [r for r in self.rows(key) if r["dose"] == "1"]
            self.assertTrue(all(r["base"] == r["controlBase"] for r in first))
            self.assertEqual(
                sum(
                    r["events"] + r["controlEvents"]
                    for r in first
                    if r["window"] == "0+"
                ),
                expected,
            )
            for week in ("0–6", "7–13"):
                self.assertEqual(
                    {r["product"] for r in first if r["window"] == week},
                    {"Pfizer", "Moderna", "AstraZeneca"},
                )
        self.assertEqual(
            {r["window"] for r in self.rows("review-long")}, {"From month 6"}
        )
        self.assertEqual(min(r["low"] for r in self.rows("review-hybrid")), -80.2)

    def test_early_intervals_and_prior_infection(self):
        for key in ("early-myocarditis", "early-prior"):
            rows = self.rows(key)
            self.assertEqual({r["window"] for r in rows}, {"0–6", "7–13"})
            self.assertTrue(any(r["value"] is None for r in rows))
        self.assertEqual(
            {r["prior"] for r in self.rows("early-prior")},
            {"No known infection", "Previous infection"},
        )
        self.assertEqual(
            {r["window"] for r in self.rows("early-allcause")}, {"0–13", "0–27"}
        )
        self.assertEqual(
            {r["window"] for r in self.rows("early-infection")}, {"0", "1–27"}
        )
        self.assertEqual(self.series["early-excess"]["measure"], "Excess risk")
        self.assertEqual(self.series["early-vsd"]["measure"], "Observed rate")

    def test_open_safely_keeps_signed_estimates_and_missing_contrasts(self):
        rows = self.rows("review-open")
        self.assertEqual(self.series["review-open"]["unit"], "per million")
        self.assertEqual({r["window"] for r in rows}, {"0–20 weeks"})
        self.assertEqual({r["health"] for r in rows}, {"Not clinically vulnerable"})
        self.assertEqual(rows[0]["value"], -114)
        deaths = [r for r in rows if r["group"] == "COVID-19 death"]
        self.assertEqual(len(deaths), 4)
        self.assertEqual(
            {(r["events"], r["controlEvents"], r["value"]) for r in deaths},
            {(0, 0, None)},
        )
        self.assertEqual(
            {r["prior"]: r["value"] for r in self.rows("review-open-prior")},
            {"Previous infection": 2, "No known infection": 142},
        )

    def test_severity_study_is_conditional_on_admission(self):
        severe = self.rows("review-vaed")[0]
        self.assertEqual((severe["events"], severe["base"]), (28, 92))
        self.assertEqual((severe["controlEvents"], severe["controlBase"]), (59, 123))
        self.assertEqual((severe["window"], severe["value"]), ("14+", 0.46))
        self.assertEqual(self.series["review-vaed"]["measure"], "Adjusted RR")

    def test_published_age_discrepancy_is_preserved(self):
        rows = self.rows("review-long")
        total = next(r for r in rows if r["group"] == "All")
        ages = [r for r in rows if r["group"] == r["age"]]
        self.assertEqual(sum(r["controlBase"] for r in ages), total["controlBase"])
        self.assertEqual(
            sum(r["controlEvents"] for r in ages), total["controlEvents"] + 8
        )
        self.assertEqual(sum(r["events"] for r in ages), total["events"])

    def test_korean_fatal_myocarditis(self):
        rows = self.rows("korea-deaths")
        self.assertEqual({r["window"] for r in rows}, {"0–42"})
        self.assertEqual((rows[0]["events"], rows[0]["base"]), (21, 44276704))
        self.assertEqual(sum(r["events"] for r in rows if r["product"] != "Pooled"), 21)
        self.assertEqual(len(self.rows("korea-sudden")), 8)
        self.assertEqual(len(self.rows("korea-fulminant")), 36)
        self.assertEqual(self.series["korea-reports"]["measure"], "Reporting rate")

    def test_named_papers_use_distinct_scales_and_clocks(self):
        self.assertEqual(self.series["named-ioannidis"]["unit"], "%")
        self.assertEqual(
            [r["value"] for r in self.rows("named-ioannidis")[:6]],
            [0.0003, 0.002, 0.011, 0.035, 0.123, 0.506],
        )
        self.assertEqual(
            [r["value"] for r in self.rows("named-cleveland-dose")],
            [2.07, 2.50, 3.10, 3.53],
        )
        self.assertEqual(
            {r["window"] for r in self.rows("named-cleveland-boost")}, {"≥7"}
        )
        self.assertEqual(
            [
                r["value"]
                for r in self.rows("named-cleveland-omicron")
                if r["dose"] == "3" and r["window"] == "14–179"
            ],
            [0.28],
        )
