"""Offline cross-checks of the Czech older-adult analysis using published aggregates."""

import json
import math
import unittest
from pathlib import Path
from statistics import NormalDist

DATA = Path(__file__).resolve().parents[1] / "data"
MAIN = ("All three", "All", "77–101", "Both", "All")
PRODUCTS = ("Pfizer", "Moderna", "AstraZeneca")
DOSES = ("1", "2", "3", "4", "5+")
AGES = ("77–81", "82–86", "87–91", "92–96", "97–101")
PERIODS = tuple(f"{year} H{h}" for year in range(2021, 2024) for h in (1, 2))
COMMON = "Apr 2021 – Dec 2022"
Z95 = NormalDist().inv_cdf(0.975)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def vaccinated(v):
    # The unvaccinated risk set can be reused across doses and products.
    # Only vaccinated totals (including weeks outside common support) add.
    return v[0] + v[8], v[1] + v[7]


class OlderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load("older/czech.json")
        cls.checks = {c["name"]: c for c in cls.data["checks"]}
        cls.grids = {"Original": cls.data["rows"]}
        cls.grids.update({r["name"]: r["rows"] for r in cls.data["rules"]})

    def assert_components(self, total, parts):
        for i in range(9):
            self.assertAlmostEqual(total[i], sum(p[i] for p in parts), delta=1e-8)

    def assert_vaccinated(self, total, parts):
        self.assertEqual(
            vaccinated(total), tuple(map(sum, zip(*map(vaccinated, parts))))
        )

    def assert_estimate(self, values):
        a, t, b, u, r, s, variance, lost_t, lost_d, crude, ratio, lo, hi = values[:13]
        for x, y in ((a, t), (b, u), (lost_d, lost_t)):
            self.assertTrue(0 <= x <= y)
        self.assertEqual(bool(t), bool(u))
        self.assertTrue(0 <= r <= a and 0 <= s <= b)
        self.assertTrue(0 <= variance <= (a + b) / 4 + 1e-9)
        if b and t:
            self.assertAlmostEqual(crude, a * u / (b * t), delta=1e-8)
        else:
            self.assertIsNone(crude)
        if s:
            self.assertTrue(math.isclose(ratio, r / s, abs_tol=1e-8, rel_tol=1e-8))
        else:
            self.assertIsNone(ratio)
        if min(a, b) < 10 or not r * s:
            self.assertEqual((lo, hi), (None, None))
        else:
            offset = Z95 * math.sqrt(variance / (r * s))
            for actual, sign in ((lo, -1), (hi, 1)):
                expected = math.exp(math.log(r / s) + sign * offset)
                self.assertTrue(
                    math.isclose(actual, expected, abs_tol=1e-8, rel_tol=1e-8)
                )

    def test_death_date_choice_and_vintage_sensitivity(self):
        new = self.checks["Earlier of both dates"]
        self.assertEqual(new["profile"]["n"], 8356)
        self.assertEqual(new["values"][:4], [376, 525208, 256, 353434])
        self.assertAlmostEqual(new["values"][10], 1.38046404)
        cut = self.checks["ID cutoff only"]
        self.assertEqual(
            self.checks["Original"]["profile"]["n"] - cut["profile"]["n"], 45
        )
        self.assertAlmostEqual(cut["values"][10], 1.54093643)
        provenance = load("older/provenance.json")
        sections = {s["id"]: s["rows"] for s in provenance["sections"]}
        gap = sum(r[1] for r in sections["pv-counts"]) - 12580942
        self.assertEqual(gap, 16726)
        for i, row in enumerate(sections["pv-weeks"]):
            self.assertEqual(row[-2], sum(r[4] for r in sections["pv-weeks"][i:]))
            self.assertEqual(row[-1] + row[-2], gap)
        self.assertEqual(sections["pv-bytes"][0][3], 506614933)
        for row in self.data["landmarks"]:
            self.assert_estimate(row["values"])

    def test_estimators(self):
        for rows, width in [(rows, 5) for rows in self.grids.values()] + [
            (self.data["since"], 2),
            (self.data["current"], 4),
            (self.data["broader"], 3),
        ]:
            for row in rows:
                with self.subTest(key=row[:width]):
                    self.assert_estimate(row[width:])
        for check in self.checks.values():
            for case in [check, *check.get("split", [])]:
                self.assertEqual(len(case["periods"]), len(PERIODS))
                self.assert_components(case["values"], case["periods"])
                for values in [case["values"], *case["periods"]]:
                    self.assert_estimate(values)

    def test_original_weekly_and_independent_sql(self):
        reference = {tuple(r[:6]): r[6:] for r in load("dayzero/weekly.json")["rows"]}
        original = self.checks["Original"]["values"]
        self.assertEqual(original[:4], [377, 525806, 256, 375856])
        self.assertEqual(
            original[9:13], [1.05268233, 1.53487929, 1.26286867, 1.86547857]
        )
        sql = self.data["review"]["sql"]
        self.assertEqual(sql[:4], original[:4])
        self.assertAlmostEqual(sql[4], original[10], delta=1e-8)
        for product, dose, age, sex, period, *v in self.grids["Original"]:
            if age == MAIN[2] and dose == "All":
                key = (
                    product,
                    age,
                    "All" if sex == "Both" else sex,
                    period,
                    "0+",
                    "First",
                )
                self.assert_components(v, [reference[key]])

    def test_grid_rollups_and_rules(self):
        for name in ("Original", "Exclude death conflicts", "Both checks"):
            rows = self.grids[name]
            grid = {tuple(r[:5]): r[5:] for r in rows}
            self.assertEqual(len(grid), len(rows))
            check = self.checks[name]
            self.assertEqual(grid[MAIN], check["values"])
            self.assertEqual([grid[(*MAIN[:4], p)] for p in PERIODS], check["periods"])
            for i, labels in [
                (0, PRODUCTS),
                (1, DOSES),
                (2, AGES),
                (3, ("Female", "Male")),
                (4, PERIODS),
            ]:
                parts = [grid[(*MAIN[:i], label, *MAIN[i + 1 :])] for label in labels]
                if i < 2:
                    self.assert_vaccinated(grid[MAIN], parts)
                else:
                    self.assert_components(grid[MAIN], parts)
            # Compare the separate two-band sensitivity run to five-year bands
            # from the interactive grid, including every half-year.
            for split, ages in zip(check["split"], (AGES[:2], AGES[2:])):
                periods = [split["values"], *split["periods"]]
                for when, total in zip(("All", *PERIODS), periods):
                    self.assert_components(
                        total, [grid[(*MAIN[:2], a, "Both", when)] for a in ages]
                    )
            for product in PRODUCTS:
                self.assert_vaccinated(
                    grid[(product, *MAIN[1:])],
                    [grid[(product, k, *MAIN[2:])] for k in DOSES],
                )
            for r in rows:
                self.assertEqual(len(r), len(self.data["columns"]))
                self.assertGreaterEqual(vaccinated(r[5:])[1], 100)

    def test_dose_windows_and_current_brand(self):
        grid = {tuple(r[:5]): r[5:] for r in self.grids["Original"]}
        since = {(k, window): v for k, window, *v in self.data["since"]}
        for k in ("1", "2", "3", "4", "5"):
            self.assert_vaccinated(since[k, "0–2"], [since[k, "0"], since[k, "1–2"]])
            # Dose 5+ includes a later dose and some suppressed small windows.
            if k != "5":
                self.assert_vaccinated(
                    grid[(MAIN[0], k, *MAIN[2:])],
                    [since[k, w] for w in ("0–2", "3–12", "13–25", "26–51", "52+")],
                )
        self.assertEqual(vaccinated(since["1", "0"]), (1, 3838))
        for product, dose, n, switched, *values in self.data["current"]:
            self.assertTrue(0 <= switched <= n <= vaccinated(values)[1])
            if dose == "1":
                self.assertEqual(switched, 0)
                self.assertEqual(values, grid[(product, dose, *MAIN[2:])])

    def test_conflict_accounting(self):
        review = self.data["review"]
        base = self.checks["Original"]
        clean = self.checks["Exclude death conflicts"]
        p, q = base["profile"], clean["profile"]
        self.assertEqual((p["n"], p["vaccinated"]), (8562, 3838))
        self.assertEqual((review["conflicts"], review["missingLPZ"]), (206, 205))
        self.assertEqual(p["n"] - q["n"], review["conflicts"])
        excluded_deaths = (
            p["allU"]
            - q["allU"]
            + vaccinated(base["values"])[0]
            - vaccinated(clean["values"])[0]
        )
        self.assertEqual(excluded_deaths, review["conflicts"] - review["missingLPZ"])
        self.assertEqual(
            p["vaccinated"] - q["vaccinated"], review["conflicts"] - review["noDose"]
        )
        self.assertEqual(p["allUt"] - q["allUt"], review["uTime"])
        self.assertEqual(
            vaccinated(base["values"])[1] - vaccinated(clean["values"])[1],
            review["vTime"],
        )
        known = p["n"] - review["allMissingTest"]
        self.assertEqual(self.checks["Known test type"]["profile"]["n"], known)
        self.assertEqual(
            self.checks["Both checks"]["profile"]["n"],
            known - review["conflicts"] + review["noTest"],
        )
        for i, total in enumerate((p["n"], p["vaccinated"], review["conflicts"]), 1):
            self.assertEqual(sum(r[i] for r in review["index"]), total)
        for year, n, v, _ in review["index"]:
            profile = self.checks[f"First positive in {year}"]["profile"]
            self.assertEqual((profile["n"], profile["vaccinated"]), (n, v))

    def test_matching_and_dcci(self):
        base = self.checks["Original"]
        for c in self.checks.values():
            p, v = c["profile"], c["values"]
            self.assertEqual(v[2] + p["unopposedU"], p["allU"])
            self.assertEqual(v[3] + p["unopposedUt"], p["allUt"])
            if "split" in c:
                self.assertEqual(sum(s["n"] for s in c["split"]), p["n"])
                self.assert_components(v, [s["values"] for s in c["split"]])
        for name in (
            "Calendar week",
            "Week + age + sex",
            "4-week infection blocks",
            "Exact infection week",
            "Match test and hospital flag",
        ):
            c = self.checks[name]
            self.assertEqual(vaccinated(c["values"]), vaccinated(base["values"]))
            for k in ("n", "vaccinated", "allU", "allUt"):
                self.assertEqual(c["profile"][k], base["profile"][k])
        self.assert_components(
            self.checks["All scores"]["values"],
            [self.checks[k]["values"] for k in ("Original", "DCCI 1", "DCCI 2+")],
        )
        self.assertIsNone(self.checks["First positive in 2022"]["values"][10])

    def test_daily_common_calendar(self):
        england = {
            (r["age"], r["period"]): r
            for r in load("older/external.json")["rows"]
            if (r["country"], r["sex"], r["dose"], r["window"])
            == ("England", "Both", "Any", "0+")
        }
        daily = {(b, age, period): v for b, age, period, *v in self.data["broader"]}
        self.assertEqual(
            daily["Year reached", "80+", COMMON][:4],
            [69799, 262143033, 26705, 52005282],
        )
        for basis in ("Year reached", "July birthday"):
            for age in ("80+", "80–89", "90+"):
                self.assert_components(
                    daily[basis, age, COMMON],
                    [daily[basis, age, p] for p in PERIODS[:4]],
                )
                for period in (COMMON, *PERIODS[:4]):
                    v = daily[basis, age, period]
                    self.assertEqual(v[7:9], [0, 0])
                    # April 2021 to December 2022, two sexes and two age bands.
                    months = 21 if period == COMMON else 3 if period == "2021 H1" else 6
                    self.assertEqual(
                        england[age, period]["strata"],
                        months * (4 if age == "80+" else 2),
                    )
                    if period.endswith("H2"):
                        self.assertEqual(v, daily["Year reached", age, period])
                    if age == "80+":
                        self.assert_components(
                            v, [daily[basis, a, period] for a in ("80–89", "90+")]
                        )


if __name__ == "__main__":
    unittest.main()
