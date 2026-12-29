"""Offline checks for AZD1222 aggregate identification bounds and reporting windows."""

import json
import unittest

from scripts.az_mi import MI, OUT, boundaries, pairsum, risk


class AzMI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_text())

    def test_explicit_mi_terms(self):
        for name in [
            "Acute myocardial infarction",
            "Myocardial infarction",
            "STEMI",
            "NSTEMI",
            "Non-ST elevation myocardial infarction",
            "Heart attack",
        ]:
            self.assertRegex(name, MI)
        for name in [
            "Acute coronary syndrome",
            "Cerebral infarction",
            "Pulmonary infarction",
            "Myocardial ischaemia",
            "Cardiac arrest",
            "Myocarditis",
        ]:
            self.assertNotRegex(name, MI)

    def test_registry(self):
        terms = self.data["terms"]
        self.assertEqual(len(terms), 2)
        self.assertEqual(pairsum(terms, "events"), [39, 17])
        self.assertEqual(pairsum(terms, "deaths"), [4, 3])
        self.assertEqual(pairsum(terms, "related"), [1, 0])
        self.assertEqual(pairsum(terms, "related_deaths"), [0, 0])
        self.assertEqual(boundaries(terms, "deaths"), [[3, 4], [2, 3]])
        self.assertEqual(self.data["people_bounds"], [[27, 39], [10, 17]])
        self.assertEqual(self.data["rr_bounds"], [0.794, 1.95])

    def test_assignment_sensitivity(self):
        self.assertEqual(self.data["n"], [21587, 10793])
        self.assertEqual(self.data["assigned"], [21583, 10797])
        self.assertEqual(
            self.data["assigned_sensitivity"]["people_bounds"], [[23, 39], [10, 21]]
        )
        self.assertEqual(risk([5, 10], [[2, 2], [0, 2]])["rr_bounds"], [2, None])
        with self.assertRaises(ValueError):
            risk([10, 10], [[2, 12], [0, 5]])

    def test_separate_windows(self):
        primary = self.data["primary"]
        self.assertEqual(primary["explicit_fatal_mi_terms"], [0, 0])
        self.assertIsNone(primary["all_serious_mi"])
        self.assertIsNone(self.data["timing"])
        self.assertEqual(primary["n"], [21587, 10792])
        f = self.data["followup"]
        total = [
            a + b
            for a, b in zip(
                f["before_outside_vaccine_sae_events"],
                f["after_outside_vaccine_sae_events"],
                strict=True,
            )
        ]
        self.assertEqual(f["all_sae"]["events"], total)
        self.assertEqual(f["all_sae"]["term_deaths"], [64, 35])
        self.assertEqual(f["all_sae"]["deaths"], [62, 33])
