"""Offline regression checks for the two independent Czech explorer releases."""

import json
import math
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
AXES = "product age sex period window dose".split()
MEASURES = (
    "vDeaths vTime cDeaths cTime R S varianceTerm vExcludedTime vExcludedDeaths weight"
).split()
SCORES = ("0", "1", "2", "3", "4", "5+")
ALL = ("All three", "All", "All", "All")


def load(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def rates(row, days_per_unit):
    # Per 1,000 person-years, standardised to the same overlap population.
    if not row or not row[-1]:
        return None, None
    return tuple(x * 365250 / (days_per_unit * row[-1]) for x in row[4:6])


class ExplorerRegisters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.daily = load("dayzero/explorer_daily")
        cls.weekly = [load(f"dayzero/explorer_weekly{i}") for i in range(6)]
        cls.grids = [
            {tuple(r[:6]): r[-10:] for r in table["rows"]}
            for table in [cls.daily, *cls.weekly]
        ]

    def check_ratio(self, values, reference):
        a, _, b, _, r, s, variance = values[:7]
        estimate, lower, upper = reference
        if not s:
            self.assertIsNone(estimate)
        else:
            self.assertAlmostEqual(r / s, estimate, delta=1e-6)
        if min(a, b) < 10:
            self.assertEqual((lower, upper), (None, None))
        else:
            factor = math.exp(1.95996398454 * math.sqrt(variance / (r * s)))
            self.assertAlmostEqual(r / s / factor, lower, delta=1e-6)
            self.assertAlmostEqual(r / s * factor, upper, delta=1e-6)

    def test_daily_day_zero(self):
        grid = self.grids[0]
        audit = load("ade/timing")
        self.assertEqual(self.daily["stats"]["cohort"], audit["cohort"])
        self.assertEqual(self.daily["stats"]["threeDay0"], 19)
        self.assertEqual(self.daily["stats"]["threeEarlyDeaths"], 1553)
        # The independent timing audit counts administrations in SQL.
        # 'First' keeps following people through later doses. Never add it
        # to individual doses or the 'Latest' series, which restart the clock.
        self.assertEqual(grid[ALL + ("0", "First")][0], 19)
        self.assertEqual(grid[ALL + ("0", "Latest")][0], 61)
        self.assertEqual(grid[ALL + ("0–13", "Latest")][0], 4373)
        checks = audit["checks"]
        for dose, rows in (
            ("Latest", checks),
            ("Dose 5+", checks[4:]),
            *((f"Dose {i}", [r]) for i, r in enumerate(checks[:4], 1)),
        ):
            day = grid[ALL + ("0", dose)]
            fortnight = grid[ALL + ("0–13", dose)]
            self.assertEqual(day[1] + day[7], sum(r[1] for r in rows))
            self.assertEqual(day[0] + day[8], sum(r[2] for r in rows))
            self.assertEqual(fortnight[0] + fortnight[8], sum(r[3] for r in rows))
            self.assertEqual(fortnight[1] + fortnight[7], sum(r[4] for r in rows))

    def test_daily_rates_against_timing_study(self):
        # Compare every matching all-age window, including male and female
        # estimates and the alternative rule that follows past dose two.
        grid = self.grids[0]
        reference = load("ade/timing")
        checked = 0
        for source in ("rows", "follow"):
            for row in reference[source]:
                brand, number, age, sex, start, end = row[:6]
                if age or end >= 28 or (start == end and start > 0):
                    continue
                product = reference["labels"][0][brand] if brand else "All three"
                sex = reference["labels"][3][sex] if sex else "All"
                dose = (
                    f"Dose {reference['labels'][1][number]}" if number else "Latest"
                )
                if source == "follow":
                    dose = "First"
                window = "0" if end == 0 else f"{start}–{end}"
                values = grid[product, "All", sex, "All", window, dose]
                self.assertEqual(values[:4] + [values[8], values[7]], row[6:12])
                for rate, per_million in zip(rates(values, 1), row[13:15], strict=True):
                    self.assertAlmostEqual(rate, per_million * 0.36525, delta=1e-6)
                self.check_ratio(values, row[15:18])
                checked += 1
        self.assertEqual(checked, 419)

    def test_weekly_dcci_reference(self):
        previous = load("dcci/analysis")
        labels = previous["labels"]
        checked = 0
        for i, score in enumerate(SCORES):
            grid = self.grids[i + 1]
            signal = previous["signals"][i]
            self.assertEqual(score, signal["score"])
            whole = grid["All three", "87–101", "All", "All", "0+", "First"]
            self.assertAlmostEqual(whole[4] / whole[5], signal["values"][10], delta=1e-8)
            # Old first-product analysis with all doses matches 'First'.
            # Its current-product doses 1–4 match the numbered-dose lens.
            # Its 5+ bucket includes later doses, unlike the new dose 5.
            for row in load(f"dcci/score{i}")["rows"]:
                _, age, sex, period, mode, product, number = row[:7]
                if mode == 0 and not number:
                    dose = "First"
                elif mode == 1 and product and 1 <= number <= 4:
                    dose = f"Dose {number}"
                else:
                    continue
                key = (
                    labels[5][product],
                    labels[1][age],
                    labels[2][sex] if sex else "All",
                    labels[3][period],
                    "0+",
                    dose,
                )
                values = grid[key]
                for x, y in zip(values, row[7:16] + [row[20]], strict=True):
                    self.assertAlmostEqual(x, y, delta=1e-8)
                self.check_ratio(values, row[17:20])
                for x, y in zip(rates(values, 7), row[21:23], strict=True):
                    if y is None:
                        self.assertIsNone(x)
                    else:
                        self.assertAlmostEqual(x, y, delta=1e-6)
                checked += 1
        self.assertEqual(checked, 4450)

    def test_support_is_distinct_from_zero_events(self):
        daily, _, score_one = self.grids[:3]
        # Withheld, no matched weeks despite exposed time, and observed zeros.
        missing = daily.get(("AstraZeneca", "All", "All", "All", "0", "Dose 4"))
        self.assertIsNone(missing)
        unsupported = score_one["Pfizer", "97–101", "Male", "2022 H1", "0+", "First"]
        self.assertEqual(unsupported[7:9], [104, 1])
        self.assertEqual(rates(unsupported, 7), (None, None))
        zero = daily["Moderna", "5–11", "Female", "2022 H1", "0+", "First"]
        self.assertEqual(rates(zero, 1), (0, 0))

    def test_schema_overlap_and_rate_bounds(self):
        for i, table in enumerate([self.daily, *self.weekly]):
            axes = AXES + (["health"] if i else [])
            self.assertEqual(table["columns"], axes + MEASURES)
            self.assertEqual(len(table["rows"]), len(self.grids[i]))
            for row in table["rows"]:
                self.assertEqual(len(row), len(table["columns"]))
                if i:
                    self.assertEqual(row[6], SCORES[i - 1])
                a, v, b, u, r, s, variance, lost, deaths, w = row[-10:]
                self.assertGreaterEqual(v + lost, 100)
                self.assertTrue(0 <= a <= v and 0 <= b <= u and 0 <= deaths <= lost)
                self.assertEqual(bool(v), bool(u))
                self.assertEqual(bool(v), bool(w))
                self.assertTrue(0 <= r <= a and 0 <= s <= b)
                self.assertTrue(0 <= variance <= (a + b) / 4 + 1e-9)
                self.assertTrue(0 <= w <= v * u / max(1, v + u) + 1e-9)
                self.assertLessEqual(max(r, s), w + 1e-9)
                if s:
                    vrate, urate = rates(row[-10:], 7 if i else 1)
                    self.assertTrue(math.isclose(vrate / urate, r / s))

    def test_disjoint_partitions(self):
        for i, grid in enumerate(self.grids):
            years = range(2021, 2024 if i else 2023)
            periods = [f"{y} H{h}" for y in years for h in (1, 2)]
            daily = "0 1–6 7–13 14–27 28–89 90–179 180+".split()
            # Sex, age and period partition whole strata. Products, doses
            # and time windows only partition exposure. Controls can recur.
            exposed = (0, 1, 7, 8)
            partitions = [
                (2, "All", ["Female", "Male"], range(10)),
                (3, "All", periods, range(10)),
                (0, "All three", ["Pfizer", "Moderna", "AstraZeneca"], exposed),
                (4, "0+", ["0", "1", "2+"] if i else daily, exposed),
            ]
            if i:
                bands = ["87–91", "92–96", "97–101"]
                partitions.append((1, "87–101", bands, range(10)))
            else:
                doses = ["Dose 1", "Dose 2", "Dose 3", "Dose 4", "Dose 5+"]
                partitions.append((5, "Latest", doses, exposed))
            for axis, target, parts, columns in partitions:
                for key, values in grid.items():
                    if key[axis] != target:
                        continue
                    cells = [
                        grid.get(key[:axis] + (p,) + key[axis + 1:]) for p in parts
                    ]
                    if None in cells:  # A withheld cell cannot be assumed zero.
                        continue
                    for col in columns:
                        total = sum(row[col] for row in cells)
                        self.assertTrue(
                            math.isclose(values[col], total, rel_tol=1e-12, abs_tol=1e-9),
                            (key, MEASURES[col]),
                        )


if __name__ == "__main__":
    unittest.main()
