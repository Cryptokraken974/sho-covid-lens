"""Reconcile aggregate tables without downloading any trial files."""

import json
import unittest

from scripts.pfizer_youth_safety import OUT


class PfizerAdolescents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUT.read_text())

    def test_denominators(self):
        self.assertEqual(self.data["people"], [1131, 1129])
        self.assertEqual(self.data["dose2"], [1124, 1117])
        self.assertEqual(self.data["cutoff"], "2021-03-13")
        self.assertEqual(self.data["deaths"], [0, 0])
        mismatch = []
        for row in self.data["rows"]:
            expected = (
                self.data["dose2"]
                if row["label"] == "Within 30 minutes · dose 2"
                else self.data["people"]
            )
            self.assertEqual(row["denominator"], expected)
            for n, count, records in zip(
                expected, row["people"], row["events"], strict=True
            ):
                self.assertTrue(0 <= count <= min(n, records))
            if row["reported"] != row["people"]:
                mismatch.append(row)
        self.assertEqual(len(mismatch), 1)
        self.assertEqual(mismatch[0]["people"], [66, 66])
        self.assertEqual(mismatch[0]["reported"], [64, 66])

    def test_persons_and_records(self):
        m = self.data["month"]
        b = self.data["blinded"]
        self.assertEqual(m["any"], [68, 67])
        self.assertEqual(m["serious"], [4, 1])
        self.assertEqual(m["serious_events"], [5, 2])
        self.assertEqual(m["serious_onsets"], [4, 1])
        self.assertEqual(m["both"], [2, 0])
        self.assertEqual(m["nonserious_only"], [64, 66])
        self.assertEqual(b["serious"], [5, 2])
        self.assertEqual(b["hospital"], [5, 2])
        self.assertEqual(b["hospital_events"], [8, 2])
        self.assertEqual(b["serious_events"], [8, 3])
        for i in [0, 1]:
            self.assertEqual(
                b["serious_events"][i],
                m["serious_events"][i] + self.data["later"]["serious_events"][i],
            )
        for key in ["month", "blinded", "later"]:
            w = self.data[key]
            for i in [0, 1]:
                self.assertEqual(
                    w["any"][i], w["nonserious"][i] + w["serious"][i] - w["both"][i]
                )

    def test_cohorts_remain_separate(self):
        c = self.data["crossover"]
        self.assertEqual(c["unblinded"], [46, 63])
        self.assertEqual(c["dose3"], [0, 49])
        self.assertEqual(c["dose4"], [0, 19])
        self.assertEqual(c["post_crossover_serious"], [0, 0])
        self.assertEqual(c["older_term_day_matches"], 2)
        self.assertEqual(c["older_elapsed_matches"], 0)
