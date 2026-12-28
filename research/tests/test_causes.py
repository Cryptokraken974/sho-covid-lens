"""Audit denominators and overlapping groups using published aggregates only."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def data(key):
    return json.loads((ROOT / "data/causes" / (key + ".json")).read_text())


d = data("dates")
t = data("tables")


def counts(r):
    return (r[6] + r[10], r[7] + r[11])


rows = {tuple(r[:6]): r for r in d["rows"]}


class CauseTests(unittest.TestCase):
    def test_calendar_days(self):
        self.assertEqual(len(rows), len(d["rows"]))
        sums = [sum(r[i] for r in d["checks"]) for i in [2, 3, 4, 5]]
        self.assertEqual(sums, [18157418, 61, 11091, 496864132])
        self.assertEqual(counts(rows[0, 0, 0, 0, 0, 27]), tuple(sums[-2:]))
        self.assertEqual(
            [counts(rows[p, 0, 0, 0, 0, 27])[0] for p in (1, 2, 3)], [8403, 1537, 1151]
        )
        for k, r in rows.items():
            if k[-2:] != (0, 27):
                continue
            parts = [rows.get((*k[:4], x, x + 6)) for x in range(0, 28, 7)]
            if all(parts):
                self.assertEqual(
                    counts(r), tuple(map(sum, zip(*map(counts, parts), strict=True)))
                )

    def test_date_rates(self):
        rr = [r for r in rows.values() if r[4:6] == [0, 27]]
        self.assertEqual(len(rr), 792)
        self.assertEqual(sum(r[16] is not None for r in rr), 284)
        self.assertEqual(sum((r[15] or 0) > 1 for r in rr), 42)
        for r in d["rows"]:
            deaths, days = counts(r)
            self.assertGreaterEqual(days, 100)
            self.assertAlmostEqual(r[12], 1e6 * deaths / days, places=6)
            if r[16] is not None:
                self.assertGreaterEqual(min(r[6], r[8]), 10)
                if r[4:6] == [0, 27]:
                    self.assertLessEqual(r[15], 1)
            if r[14]:
                self.assertAlmostEqual(r[15], r[13] / r[14], delta=0.00001)

    def test_clocks(self):
        self.assertIn(["Male", "18–39", 223, 34, 62, 28], d["clock"])
        for _, _, n, first, latest, added in d["clock"]:
            self.assertEqual(first + added, latest)
            self.assertLessEqual(latest, n)

    def test_england(self):
        series = {(r["table"], r["row"]): r for r in t["england"]}
        self.assertEqual(len(series), 88)
        for i, k, v in [(54, "First", 3.52), (55, "Second", 1.88)]:
            x = series[9, i]
            self.assertEqual(
                [x["group"], x["dose"], x["product"], x["ratio"]],
                ["Female", k, "not mRNA or unknown", v],
            )
        weeks = [
            r
            for r in t["england"]
            if r["table"] == 7 and r["period"] in {f"Week {i}" for i in range(1, 5)}
        ]
        self.assertEqual(len(weeks), 16)
        self.assertTrue(all(x["low"] < 1 < x["high"] for x in weeks))

    def test_us(self):
        self.assertEqual(len(t["us"]), 24)
        self.assertEqual(
            [
                r["ratio"]
                for r in t["us"]
                if r["outcome"] == "Cardiac" and r["days"] == 28
            ],
            [0.45, 0.53, 0.40, 0.69],
        )
        self.assertEqual(len(t["florida"]), 22)
        flagged = [x for x in t["florida"] if x["flag"]]
        self.assertEqual(len(flagged), 1)
        x = flagged[0]
        self.assertAlmostEqual(x["earlyK"], x["expectedLateK"], delta=0.005)
        self.assertAlmostEqual(x["lateK"], x["expectedEarlyK"], delta=0.005)
        self.assertEqual(
            [
                r["ratio"]
                for r in t["florida"]
                if r["sex"] == "Male" and r["age"] == "18–39"
            ],
            [1.97, 1.84],
        )

    def test_autopsies(self):
        k, h = data("cardiac")["korea"], data("cardiac")["heidelberg"]
        self.assertEqual([r["day"] for r in k], [6, 3, 3, 3, 3, 2, 1, 3])
        self.assertEqual(sum(r["age"] == 45 for r in k), 2)
        self.assertEqual(sum(r["attribution"] == "Likely" for r in h), 3)
        self.assertIsNone(h[0]["day"])
        self.assertEqual(h[0]["timing"], "12 hours")
        cases = data("thailand")["cases"]
        self.assertEqual(len(cases), 28)
        self.assertEqual([r["caseNo"] for r in cases if r["day"] > 27], [12, 19, 33])
        self.assertEqual([r["caseNo"] for r in cases if r["day"] == 0], [1, 4])
        for article in [
            *data("cardiac")["reviews"],
            *data("sudden"),
            *data("neuro"),
            data("thailand")["review"],
        ]:
            self.assertTrue(
                article["sources"] and article["limits"] and article["answer"]
            )
            self.assertTrue(
                all(x["url"].startswith("https://") for x in article["sources"])
            )
