"""Public aggregate regressions and synthetic checks of event-level logic."""

import json
from unittest import TestCase

import pandas as pd

from scripts import pfizer_events as pf
from scripts.pfizer_day0 import ROOT


def load(name):
    return json.loads((ROOT / f"pfizer_{name}.json").read_text())


class SafetyEvents(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load("events")
        cls.b = cls.data["breakdowns"]
        cls.r = cls.data["reports"]

    def test_records_and_listing(self):
        support = load("serious_narratives")
        row = support["listing"]
        self.assertEqual(self.data["linked"], 84)
        self.assertEqual(len(self.data["matched_fields"]), 8)
        self.assertEqual(
            [
                row[k]
                for k in ["matched", "ambiguous", "serious", "nonserious", "s1", "s211"]
            ],
            [84, 0, 2, 82, 64, 20],
        )
        self.assertEqual(support["unique_support_matches"], 2)
        self.assertEqual(self.b["total"]["weeks"], [344, 342])
        self.assertEqual(self.b["total"]["eligible"], [328, 321])
        self.assertEqual(self.b["total"]["people"], [27, 11])
        self.assertEqual(self.b["total"]["events"], [65, 19])
        self.assertEqual(self.b["diary_terms"]["events"], [55, 9])
        self.assertEqual(self.b["serious_severe"], 1)
        self.assertEqual(self.b["serious"]["events"], [1, 1])
        self.assertEqual(sum(self.b["multiplicity"].values()), 38)
        self.assertEqual(sum(int(k) * v for k, v in self.b["multiplicity"].items()), 84)

    def test_margins_and_timing(self):
        for k in ("day", "hours", "sex", "age", "dose", "grade"):
            self.assertEqual(
                [sum(z["events"][i] for z in self.b[k]) for i in [0, 1]], [65, 19]
            )
        self.assertEqual([z["events"] for z in self.b["dose"]], [[3, 3], [62, 16]])
        self.assertEqual([z["events"] for z in self.b["sex"]], [[28, 14], [37, 5]])
        self.assertEqual(
            [z["events"] for z in self.b["age"]],
            [[17, 3], [17, 0], [17, 5], [8, 5], [6, 6]],
        )
        self.assertEqual(
            [z["events"] for z in self.b["grade"]], [[39, 16], [22, 2], [4, 1], [0, 0]]
        )
        self.assertEqual([sum(z["highest"]) for z in self.b["grade"]], [25, 8, 5, 0])
        self.assertEqual(
            [sum(z["events"]) for z in self.b["day"]], [39, 33, 2, 3, 3, 3, 1]
        )
        self.assertEqual(
            [sum(z["events"]) for z in self.b["hours"]], [4, 2, 9, 38, 3, 1, 27]
        )
        self.assertEqual(self.b["median_minutes"], 591)
        self.assertEqual(self.b["unknown_day0"]["events"], [3, 1])
        self.assertEqual(self.b["within_24h"]["events"], [43, 10])
        self.assertEqual(len(self.b["terms"]), 26)
        self.assertEqual(sum(t["count"] for t in self.b["terms"]), 84)
        for t in self.b["terms"]:
            if t["count"] >= 3:
                self.assertEqual(t["count"], sum(t["grades"]))
                self.assertEqual(t["count"], sum(t["events"]))
            else:
                self.assertEqual(set(t), {"label", "count", "diary"})

    def test_reproduction(self):
        for t in self.r["common"].values():
            for kind in ("any", "severe"):
                self.assertEqual(t[kind]["observed"], t[kind]["reported"])
        self.assertEqual(sum(r["target"] for r in self.r["common"].values()), 45)
        for row in self.r["immediate"]:
            self.assertEqual(row["reported"], row["observed"])
        self.assertEqual(self.r["immediate"][1]["n"], [21571, 21549])
        self.assertEqual(self.r["youth_with_any_serious"], 0)
        groups = list(self.r["groups"].values())
        self.assertEqual([z["events"] for z in groups], [60, 20, 4])
        self.assertEqual([z["people"] for z in groups], [30, 5, 3])
        for win, delta in [("month1", [23, 9]), ("blind", [22, 7])]:
            self.assertEqual(
                [sum(r[win]["change"][i] for r in groups) for i in (0, 1)], delta
            )
            for row in groups:
                self.assertEqual(row[win]["reported"], row[win]["observed"])
            sae = self.r["serious"][win]
            self.assertEqual(sae["change"], [1, 1])
            for row in [sae, sae["Acute myocardial infarction"], sae["Fall"]]:
                self.assertEqual(row["reported"], row["observed"])
            self.assertEqual(
                sae["observed"], load("safety_tables")["windows"][win]["all"]["serious"]
            )

    def test_other_records_keep_person_in_numerator(self):
        frame = pd.DataFrame(
            {
                pf.KEY: list("aaabcc"),
                "vac": [True] * 4 + [False] * 2,
                "target": [True, True, False, True, True, True],
            }
        )
        row = pf.recount(frame, [2, 1])
        self.assertEqual(row["observed"], [2, 1])
        self.assertEqual(row["without"], [1, 0])
        self.assertEqual(row["change"], [1, 1])

    def test_linkage_rejects_unmatched_or_changed_records(self):
        raw = pd.DataFrame(
            [
                {
                    **dict.fromkeys(pf.COMMON, ""),
                    pf.KEY: "a",
                    "AESEQ": 1,
                    "AETOXGR": "1",
                    "AESTDTC": "2021-01-02T00:15",
                    "dose": 2,
                    "vac": True,
                    "ref": 1,
                    "day": 1,
                    "clock": 85500,
                }
            ]
        )
        a = raw[pf.EVENT + pf.COMMON].assign(
            ATOXGRN=1, AREL="", VAXNO=2, AETPDOS=30, AEIMMFL="Y", ASTDT=2, TRT01AN=8
        )
        self.assertEqual(pf.link_events(raw, a).delta.iloc[0], 30)
        for bad in (
            a.assign(AESEQ=2),
            a.assign(AESER="Y"),
            a.assign(AETPDOS=29),
            a.assign(ATOXGRN=2),
        ):
            with self.assertRaises(ValueError):
                pf.link_events(raw, bad)
