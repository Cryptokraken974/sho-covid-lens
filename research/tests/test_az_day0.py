"""Aggregate controls for D8110C00001. No raw downloads are needed."""

import json
import unittest

from scripts.az_day0 import OUT, efficacy, pair_diff, row


class DayZeroAstraZeneca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_text())
        cls.rows = {r["label"]: r for r in cls.data["rows"]}

    def test_followup(self):
        day0 = self.rows["All dosed · blinded"]
        continued = self.rows["Keep unblinded follow-up"]
        self.assertEqual(day0["n"], continued["n"])
        self.assertEqual(day0["n"], [21583, 10797])
        for r, crude, time in [(day0, 49.434, 53.828), (continued, 29.989, 60.546)]:
            k = r["recalculated"]["cases"]
            self.assertAlmostEqual(k["crude_reduction_pct"], crude, places=2)
            self.assertAlmostEqual(
                k["reduction_from_rounded_rates_pct"], time, places=2
            )
            self.assertIsNone(r["years"])
        self.assertAlmostEqual(efficacy([96 / 21583, 45 / 10797]), -6.721)

    def test_dosed_and_undosed(self):
        f = self.data["flow"]
        self.assertEqual(pair_diff(f["randomized"], f["first"]), [51, 19])
        self.assertEqual(pair_diff(f["dosed_by_receipt"], f["first"]), [4, -4])
        self.assertEqual(
            pair_diff(f["expected_excluded"], f["reported_excluded"]), [0, 3]
        )
        self.assertEqual(
            pair_diff(f["no_second"], f["reported_no_second_final"]), [1, 0]
        )

    def test_fatal_event_onsets_are_separate(self):
        self.assertIsNone(self.rows["After the first injection"]["deaths"])
        self.assertEqual(self.data["table3_fatal_ae_people"]["first_dose"], [2, 5])
        self.assertEqual(self.rows["Full study follow-up"]["deaths"], [62, 33])
        self.assertEqual(self.rows["Full study follow-up"]["years"], [37311, 17297])

    def test_printed_header(self):
        t = self.data["table5"]
        self.assertEqual(t["printed_person_years"], [12190, 1470])
        self.assertEqual(t["rates"]["Any AE"]["calculated_per_year"], [0.99, 2.84])
        self.assertEqual(t["rates"]["Any AE"]["printed_per_year"], [0.99, 1.19])
        for record in t["rates"].values():
            self.assertEqual(record["compatible_with_rounding"], [True, False])

    def test_reject_more_people_than_arm(self):
        with self.assertRaises(ValueError):
            row("", "", "", [50, 50], "", "", ae=[51, 12])
