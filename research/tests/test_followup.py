"""Aggregate follow-up audit tests. Run without restricted inputs."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data/dcci"


class FollowUpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((FOLDER / "followup.json").read_text())
        cls.prev = json.loads((FOLDER / "analysis.json").read_text())

    def test_strict_outcomes_are_unknown(self):
        strict = self.data["confirmed"]
        self.assertEqual(self.data["source"], self.prev["source"]["sha256"])
        self.assertEqual(len(strict["fieldsReviewed"]), 53)
        self.assertEqual(strict["status"], "Not estimable")
        self.assertEqual(len(strict["arms"]), 2)
        for key in ["ratio", "low", "high"]:
            self.assertIsNone(strict[key])
        for item in strict["arms"]:
            self.assertEqual(item["confirmedRecords"], 0)
            for k in ["deaths", "personWeeks", "rate"]:
                self.assertIsNone(item[k])
        self.assertEqual(
            self.data["chronology"]["eligible"], self.prev["signals"][0]["n"]
        )
        self.assertEqual(self.data["chronology"]["laterRecovery"], 1)
        for k in ["laterDose", "laterHospital", "laterLongClaim"]:
            self.assertEqual(self.data["chronology"][k], 0)

    def test_opening_groups(self):
        e = self.data["opening"]
        self.assertEqual((e["startU"], e["startV"]), (566, 466))
        self.assertEqual(e["startU"], e["stayedU"]["records"] + e["switch"]["records"])
        self.assertEqual(e["startV"], e["vaccinated"]["records"])
        for r in [e["stayedU"], e["switch"], e["vaccinated"]]:
            self.assertEqual(
                r["records"],
                sum(
                    r[k]
                    for k in (
                        "deaths",
                        "laterDeath",
                        "laterDoseOnly",
                        "noLaterDeathOrDose",
                    )
                ),
            )
            self.assertLessEqual(r["dateLimitedDeath"], r["laterDeath"])
            self.assertLessEqual(
                r["dateLimitedDeath"] + r["dateLimitedDoseOnly"],
                r["laterDeath"] + r["laterDoseOnly"],
            )
        self.assertEqual(
            [
                e["stayedU"][k]
                for k in (
                    "deaths",
                    "laterDeath",
                    "laterDoseOnly",
                    "noLaterDeathOrDose",
                    "dateLimitedDeath",
                )
            ],
            [69, 19, 0, 463, 18],
        )
        self.assertEqual(
            e["fixedBothYears"], e["stayedU"]["records"] - e["stayedU"]["deaths"]
        )
        self.assertTrue(
            e["fixedAllMatched"]
            <= e["fixedMatchedAtEnd"]
            <= e["fixedAnyMatched"]
            <= e["fixedBothYears"]
        )

    def test_year_end_reconciliation(self):
        closing = {(e["year"], e["matched"], e["arm"]): e for e in self.data["closing"]}
        self.assertEqual(len(closing), 8)
        for (year, matched, arm), r in closing.items():
            for key in [
                "atYearEnd",
                "laterDeath",
                "laterDoseOnly",
                "onlyClinicalField",
                "noLaterEvent",
            ]:
                self.assertTrue(0 <= r[key] <= closing[year, False, arm][key])
            self.assertEqual(
                r["atYearEnd"],
                sum(
                    r[k]
                    for k in (
                        "laterDeath",
                        "laterDoseOnly",
                        "onlyClinicalField",
                        "noLaterEvent",
                    )
                ),
            )
        for arm, expected in [
            ("Unvaccinated", (718, 30, 1, 687)),
            ("Vaccinated", (364, 43, 11, 310)),
        ]:
            r = closing[2023, False, arm]
            self.assertEqual(
                tuple(
                    r[k]
                    for k in [
                        "atYearEnd",
                        "laterDeath",
                        "laterDoseOnly",
                        "noLaterEvent",
                    ]
                ),
                expected,
            )
        u, v = self.data["allU"], self.data["allV"]
        self.assertEqual(
            u["contributed"],
            u["deaths"]
            + u["atYearEnd"]["records"]
            + self.data["participantsBoth"]
            + self.data["newlyDosedOther"],
        )
        self.assertEqual(v["contributed"], v["deaths"] + v["atYearEnd"]["records"])
        self.assertEqual(
            u["contributed"] - u["entryAfterStart"], self.data["opening"]["startU"]
        )
        self.assertEqual(
            v["contributed"] - v["entryAfterStart"], self.data["opening"]["startV"]
        )

    def test_denominator_by_period(self):
        weeks = {(e["period"], e["matched"], e["arm"]): e for e in self.data["weeks"]}
        self.assertEqual(len(weeks), 12)
        for (period, m, a), r in weeks.items():
            fields = ["deathWeek", "laterLPZ", "laterDoseOnly", "noLaterDeathOrDose"]
            self.assertEqual(sum(r[k] for k in fields), r["weeks"])
            for k in [*fields, "weeks"]:
                self.assertTrue(0 <= r[k] <= weeks[period, False, a][k])
                if period == "2022–23":
                    self.assertEqual(
                        r[k], weeks["2022", m, a][k] + weeks["2023", m, a][k]
                    )
        raw = json.loads((FOLDER / "score0.json").read_text())["rows"]
        for period, bands in [("2022", [3, 4]), ("2023", [5, 6])]:
            group = [
                r
                for r in raw
                if r[:3] == [0, 0, 0] and r[3] in bands and r[4:7] == [0, 0, 0]
            ]
            self.assertEqual(len(group), 2)
            for arm, idx in [("Vaccinated", 7), ("Unvaccinated", 9)]:
                self.assertEqual(
                    weeks[period, True, arm]["deathWeek"], sum(r[idx] for r in group)
                )
                self.assertEqual(
                    weeks[period, True, arm]["weeks"], sum(r[idx + 1] for r in group)
                )
        self.assertEqual(
            weeks["2022–23", True, "Unvaccinated"]["noLaterDeathOrDose"], 40755
        )


if __name__ == "__main__":
    unittest.main()
