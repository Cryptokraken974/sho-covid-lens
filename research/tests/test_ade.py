"""Aggregate-only regression tests for the two independent Czech analyses."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data/ade"


def load(name):
    return json.loads((ROOT / f"{name}.json").read_text())


D = load("timing")
C = load("cases")
R = {tuple(row[:6]): row for row in D["rows"]}
F = {tuple(row[:6]): row for row in D["follow"]}
S = {tuple(row[:4]): row for row in C["rows"]}


def counts(row):
    return row[6] + row[10], row[7] + row[11]


class TestADE(unittest.TestCase):
    def test_exact_dates(self):
        self.assertEqual(len(R), len(D["rows"]))
        for index, row in enumerate(D["checks"], 1):
            self.assertEqual(row[0], index)
        doses, same_day, deaths, days = map(
            sum, zip(*(r[1:] for r in D["checks"]), strict=True)
        )
        self.assertEqual(
            (doses, same_day, deaths, days), (18157418, 61, 4373, 254152486)
        )
        self.assertEqual(counts(R[0, 0, 0, 0, 0, 0]), (same_day, doses))
        self.assertEqual(counts(R[0, 0, 0, 0, 0, 13]), (deaths, days))
        parts = [counts(R[0, 0, 0, 0, t, t]) for t in range(14)]
        self.assertEqual(tuple(map(sum, zip(*parts, strict=True))), (deaths, days))
        self.assertEqual(
            [counts(R[p, 0, 0, 0, 0, 13])[0] for p in (1, 2, 3)], [3309, 641, 423]
        )
        self.assertEqual(
            [counts(R[0, 0, 0, 0, l, h])[0] for l, h in [(0, 0), (1, 6), (7, 13)]],
            [61, 1602, 2710],
        )

    def test_rates_and_sparse_cells(self):
        for r in [*R.values(), *F.values()]:
            self.assertEqual(len(r), len(D["columns"]))
            deaths, days = counts(r)
            self.assertGreaterEqual(days, 100)
            self.assertAlmostEqual(r[12], 1e6 * deaths / days, places=6)
            if r[14]:
                self.assertAlmostEqual(r[15], r[13] / r[14], delta=1e-5)
            if min(r[6], r[8]) < 10:
                self.assertEqual(r[16:], [None, None])
        rows = [r for r in R.values() if r[4:6] == [0, 13]]
        self.assertEqual(sum(r[16] is not None for r in rows), 194)
        higher = [r for r in rows if r[15] and r[15] > 1]
        self.assertEqual([r[6] for r in higher], [1] * 4)
        self.assertTrue(all(r[16] is None for r in higher))

    def test_continuing_through_later_doses(self):
        self.assertEqual(len(F), len(D["follow"]))
        for k, r in F.items():
            self.assertEqual(r[1], 1)
            for a, b in zip(counts(R[k]), counts(r), strict=True):
                self.assertLessEqual(a, b)
        k = (0, 1, 4, 0, 28, 55)
        self.assertEqual(counts(R[k]), (694, 795200))
        self.assertEqual(counts(F[k]), (1493, 3410521))
        self.assertAlmostEqual(R[k][15], 1.26, places=2)
        self.assertAlmostEqual(F[k][15], 0.57, places=2)

    def test_first_infections(self):
        self.assertEqual(len(S), len(C["rows"]))
        for r in S.values():
            self.assertGreaterEqual(r[4] + r[8], 100)
            self.assertEqual(len(r), len(C["columns"]))
            if r[11]:
                self.assertAlmostEqual(r[12], r[10] / r[11], delta=0.00001)
            if min(r[5], r[7]) < 10:
                self.assertEqual(r[13:], [None, None])
        self.assertEqual(S[0, 0, 0, 0][4:10], [1385134, 3690, 1647753, 15858, 3530, 49])
        self.assertEqual(
            S[1, 0, 0, 0][4:10], [1385134, 10275, 1647753, 22360, 3530, 264]
        )
        for p, n, icu, deaths in C["inventory"]:
            if p <= 0:
                continue
            for event, total in enumerate((icu, deaths)):
                by_lag = [S[event, 0, p, lag] for lag in range(1, 6)]
                self.assertEqual(sum(r[4] + r[8] for r in by_lag), n)
                self.assertEqual(sum(r[5] + r[9] for r in by_lag), total)
                self.assertEqual(
                    sum(r[4] + r[8] for r in by_lag[1:]),
                    S[event, 0, p, 0][4] + S[event, 0, p, 0][8],
                )

    def test_post_claim(self):
        self.assertEqual(C["longFlow"], [49529, 19974, 18301, 0, 337, 48241])
        for p in range(4):
            rows = [r for r in C["longRows"] if r[0] == p]
            total = next(r for r in rows if r[1:3] == [0, 12])
            for i in [5, 6]:
                self.assertEqual(sum(r[i] for r in rows if r[2] - r[1] < 12), total[i])
        self.assertEqual(
            [r[5] for r in C["longRows"] if not r[0]], [1, 1, 10, 21, 21, 54]
        )

    def test_evidence(self):
        papers = [
            paper
            for key in ("immunity", "organs", "persistence", "context")
            for paper in load(key)
        ]
        self.assertEqual(len({p["title"] for p in papers}), 17)
        links = set()
        for p in papers:
            self.assertTrue(
                p["limits"] and p["answer"] and p["evidence"] and p["sources"]
            )
            for source in p["sources"]:
                self.assertTrue(
                    source["label"] and source["url"].startswith("https://")
                )
                links.add(source["url"])
        self.assertEqual(len(links), 57)
