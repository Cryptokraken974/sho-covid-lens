"""Offline cross-checks of the Czech DCCI aggregates. No individual data needed."""

import json
import math
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/dcci"
SCORES = ("0", "1", "2", "3", "4", "5+")
FACTOR = 365250 / 7
Z95 = NormalDist().inv_cdf(0.975)
TOTAL = (0, 0, 0, 0, 0, 0)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class DcciTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load(DATA / "analysis.json")
        cls.ref = load(DATA / "reference.json")
        cls.signals = {x["score"]: x for x in cls.data["signals"]}
        cls.checks = {(x["name"], x["score"]): x for x in cls.data["checks"]}
        cls.grid = {}
        for i, score in enumerate(SCORES):
            rows = load(DATA / f"score{i}.json")["rows"]
            cls.grid[score] = {tuple(r[1:7]): r[7:] for r in rows}

    def close(self, actual, expected, tolerance=1e-8):
        self.assertTrue(
            math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance),
            f"{actual} differs from {expected}",
        )

    def check_metrics(self, values):
        (
            a,
            t,
            b,
            u,
            r,
            s,
            variance,
            lost_t,
            lost_d,
            crude,
            ratio,
            lo,
            hi,
            weight,
            v_rate,
            u_rate,
        ) = values[:16]
        self.assertTrue(0 <= a <= t and 0 <= b <= u and 0 <= lost_d <= lost_t)
        self.assertTrue(0 <= r <= a and 0 <= s <= b)
        self.assertTrue(0 <= variance <= (a + b) / 4 + 1e-9)
        self.assertTrue(0 <= weight <= min(t, u))
        self.assertEqual(bool(t), bool(u))
        self.assertEqual(bool(t), bool(weight))
        if weight:
            self.close(v_rate, FACTOR * r / weight, 1e-6)
            self.close(u_rate, FACTOR * s / weight, 1e-6)
        else:
            self.assertEqual((v_rate, u_rate), (None, None))
        if b and t:
            self.close(crude, a * u / (b * t))
        else:
            self.assertIsNone(crude)
        if s:
            self.close(ratio, r / s)
        else:
            self.assertIsNone(ratio)
        if min(a, b) < 10 or not r * s:
            self.assertEqual((lo, hi), (None, None))
        else:
            width = Z95 * math.sqrt(variance / (r * s))
            self.close(lo, (r / s) * math.exp(-width))
            self.close(hi, (r / s) * math.exp(width))

    def test_grid_structure_and_estimators(self):
        labels = self.data["labels"]
        self.assertEqual(tuple(labels[0]), SCORES)
        self.assertEqual(labels[4], ["First", "Current"])
        for i, score in enumerate(SCORES):
            grid = self.grid[score]
            rows = load(DATA / f"score{i}.json")["rows"]
            self.assertEqual(len(rows), self.data["sizes"][i])
            self.assertEqual(len(grid), len(rows))
            for row in rows:
                self.assertEqual(len(row), len(self.data["columns"]))
                self.assertEqual(row[0], i)
                self.assertTrue(
                    all(0 <= idx < len(axis) for idx, axis in zip(row[:7], labels))
                )
                self.assertFalse(row[4] == 1 and row[5] == 0)
                self.assertGreaterEqual(row[8] + row[14], 100)
                self.check_metrics(row[7:])
            self.assertEqual(grid[TOTAL], self.signals[score]["values"])
        for check in self.data["checks"]:
            self.check_metrics(check["values"])

    def test_original_three_sensitivity_grids(self):
        # Published audit values are also usable in the standalone archive.
        base = self.checks["Both checks", "0"]["values"]
        self.assertEqual(base[:4], [152, 64189, 99, 59159])
        self.assertEqual(base[9:13], [1.41503965, 1.93090345, 1.39388451, 2.67481854])
        self.assertEqual(base, self.grid["0"][TOTAL])
        self.close(self.checks["LPZ alone", "0"]["values"][10], 2.72377081)
        self.close(
            self.checks["No pre-entry death conflict", "0"]["values"][10], 2.33154751
        )
        previous = ROOT / "data/older/czech.json"
        if previous.exists():
            old = load(previous)
            maps = {
                "Original": "LPZ alone",
                "Exclude death conflicts": "No pre-entry death conflict",
                "Both checks": "Both checks",
            }
            for c in old["checks"]:
                if c["name"] in maps:
                    self.assertEqual(
                        c["split"][1]["values"],
                        self.checks[maps[c["name"]], "0"]["values"][:13],
                    )
            # Compare first-product cells in the old and new report independently.
            lookup = {
                tuple(r[:5]): r[5:]
                for r in next(
                    r["rows"] for r in old["rules"] if r["name"] == "Both checks"
                )
            }
            labels = self.data["labels"]
            for key, vals in self.grid["0"].items():
                if key[3] == 0:
                    old_key = tuple(labels[i + 1][key[i]] for i in (4, 5, 0, 1, 2))
                    self.assertEqual(vals[:13], lookup[old_key])

    def test_grid_partitions_and_brand_switches(self):
        for grid in self.grid.values():
            total = grid[TOTAL]
            for axis, n in ((0, 3), (1, 2), (2, 6), (4, 3), (5, 5)):
                parts = [
                    grid[TOTAL[:axis] + (val,) + TOTAL[axis + 1 :]]
                    for val in range(1, n + 1)
                ]
                # Product and dose risk sets can share unvaccinated controls.
                for field in (0, 1, 7, 8) if axis >= 4 else (*range(9), 13):
                    self.close(total[field], sum(p[field] for p in parts))
            for key, value in grid.items():
                if key[4] and key[5] == 1:
                    self.assertEqual(value, grid[(*key[:3], 1 - key[3], *key[4:])])
        zero = self.grid["0"]
        self.assertEqual(zero[0, 0, 0, 0, 3, 0][:4], [21, 11976, 55, 38453])
        self.assertEqual(zero[0, 0, 0, 1, 3, 0][:4], [6, 4789, 47, 30515])
        # Sparse counts leave the CI unset. Zero events differ from no denominator.
        self.assertEqual(zero[0, 0, 0, 0, 0, 1][10:13], [1.11576975, None, None])
        self.assertEqual(zero[0, 0, 0, 0, 0, 5][10:13], [0, None, None])
        self.assertEqual(zero[1, 1, 2, 0, 0, 1][10:13], [None, None, None])
        self.assertNotIn((0, 0, 0, 1, 3, 3), zero)

    def test_entry_checks_and_matching(self):
        for score, s in self.signals.items():
            self.assertEqual(
                s["n"], s["initial"] - s["conflict"] - s["unknown"] + s["both"]
            )
            self.assertLessEqual(s["both"], min(s["conflict"], s["unknown"]))
            self.assertEqual(s["allU"], s["values"][2] + s["unopposedU"])
            self.assertEqual(s["allUt"], s["values"][3] + s["unopposedUt"])
            self.assertLessEqual(s["symptomatic"], s["symptomRecorded"])
            self.assertLessEqual(s["recoveredBefore"], s["recovery"])
            if ("Both checks", score) in self.checks:
                self.assertEqual(
                    self.checks["Both checks", score]["values"], s["values"]
                )
        zero = self.signals["0"]
        self.assertEqual(
            (
                zero["initial"],
                zero["conflict"],
                zero["unknown"],
                zero["both"],
                zero["n"],
            ),
            (1738, 94, 332, 75, 1387),
        )
        self.assertEqual(
            self.checks["Prior hospital admission", "0"]["n"], zero["admittedBefore"]
        )
        for name in (
            "Match test and hospital flag",
            "Match exact infection week",
            "Calendar week alone",
        ):
            changed = self.checks[name, "0"]
            self.assertEqual(changed["n"], zero["n"])
            for index in (0, 1):
                self.assertEqual(
                    changed["values"][index] + changed["values"][8 - index],
                    zero["values"][index] + zero["values"][8 - index],
                )
        for group, scores in [("3+", SCORES[3:]), ("1+", SCORES[1:]), ("All", SCORES)]:
            pooled = self.checks["Both checks", group]
            self.assertEqual(pooled["n"], sum(self.signals[s]["n"] for s in scores))
            for i in (*range(9), 13):
                self.close(
                    pooled["values"][i],
                    sum(self.signals[s]["values"][i] for s in scores),
                )

    def test_capture_before_survivor_selection(self):
        rows = self.data["capture"]
        lookup = {(r["score"], r["period"], r["known"], r["dosed"]): r for r in rows}
        self.assertEqual(len(rows), len(lookup))
        for (score, period, known, dosed), r in lookup.items():
            self.assertTrue(
                0 <= r["same"] <= r["withinTwo"] <= r["n"] - r["missing"] <= r["n"]
            )
            self.assertLessEqual(r["excludedBeforeEntry"], r["missing"])
            for key in ("n", "missing", "same", "withinTwo", "excludedBeforeEntry"):
                if score == "1+":
                    self.assertEqual(
                        r[key],
                        sum(lookup[s, period, known, dosed][key] for s in SCORES[1:]),
                    )
                self.assertLessEqual(
                    r[key], lookup[score, "2020–23", known, dosed][key]
                )
        for known, dosed, n, missing in (
            (True, False, 324, 19),
            (True, True, 71, 0),
            (False, False, 131, 77),
        ):
            r = lookup["0", "2020–23", known, dosed]
            self.assertEqual((r["n"], r["missing"]), (n, missing))
        self.assertEqual(lookup["0", "2020–23", True, False]["excludedBeforeEntry"], 19)
        self.assertEqual(self.signals["0"]["anyReportedDeath"], 0)
        self.assertEqual(lookup["0", "2021–23", True, False]["missing"], 7)

    def test_markers_and_minimum_risk_set_size(self):
        for values in self.data["markers"]:
            markers = dict(zip(self.data["markerColumns"], values, strict=True))
            i = markers["score"]
            label = SCORES[i]
            capture = [
                r
                for r in self.data["capture"]
                if r["score"] == label and r["period"] == "2020–23"
            ]
            self.assertEqual(markers["reported"], sum(r["n"] for r in capture))
            self.assertEqual(markers["missingLPZ"], sum(r["missing"] for r in capture))
            self.assertGreaterEqual(
                markers["longAny"], self.signals[label]["longBefore"]
            )
            self.assertGreaterEqual(
                markers["firstCount"], self.signals[label]["initial"]
            )
            levels = self.data["support"][i]
            self.assertEqual(levels[0]["min"], 1)
            self.assertEqual(levels[0]["strata"], self.signals[label]["commonStrata"])
            self.assertEqual(levels[0]["values"][:7], self.grid[label][TOTAL][:7])
            for index, level in enumerate(levels):
                self.check_metrics(level["values"])
                if index:
                    previous = levels[index - 1]
                    self.assertLess(previous["min"], level["min"])
                    self.assertLessEqual(level["strata"], previous["strata"])
                    for k in (0, 1, 2, 3, 13):
                        self.assertLessEqual(level["values"][k], previous["values"][k])
        threshold = next(item for item in self.data["support"][0] if item["min"] == 30)
        self.assertEqual(threshold["strata"], 343)
        self.close(threshold["values"][10], 1.42210321)

    def test_bias_scenarios(self):
        out = self.data["bias"]
        v = self.grid["0"][TOTAL]
        ratio = v[10]
        self.close((1 - out["missingThreshold"]) * ratio, 1)
        self.close(out["weightedEvents"], v[4] - v[5])
        self.close(out["transported"], ratio * (1 - 19 / 324), 1e-5)
        for row in out["missing"]:
            self.close(row["rr"], ratio * (1 - row["uMissing"]), 1e-5)
        self.close(out["timeRatio"], 1)
        self.close(out["timeThreshold"], 0.46656236)
        self.assertAlmostEqual(out["timeRemoved"], 27601.36, places=2)
        self.assertLessEqual(out["timeRemoved"], v[3] - v[2])
        for row in out["hidden"]:
            delta = row["risk"] - 1
            adjusted = ratio * (1 + row["u"] * delta)
            if row["v"] is None:
                self.assertGreater(adjusted, row["risk"])
            else:
                self.assertTrue(0 <= row["v"] <= 1)
                self.assertAlmostEqual(1 + row["v"] * delta, adjusted, delta=0.00004)

    def test_six_score_common_overlap(self):
        self.assertEqual(self.data["shared"], 1514)
        self.close(self.data["coverage"], 0.9342587597)
        for group in self.data["comparison"]:
            profile = self.signals[group["score"]]
            self.assertLessEqual(self.data["shared"], profile["commonStrata"])
            self.close(group["vRate"] / group["uRate"], group["ratio"])
            for index, arm in enumerate("vu"):
                self.assertLessEqual(
                    group[arm + "Deaths"], profile["values"][2 * index]
                )
        zero = next(g for g in self.data["comparison"] if g["score"] == "0")
        self.assertEqual((zero["vDeaths"], zero["uDeaths"]), (141, 82))
        self.close(zero["ratio"], 1.84858841)

    def test_insured_death_codes_and_flag_coverage(self):
        annual = load(DATA / "insured.json")
        diag = load(DATA / "diagnoses.json")
        self.assertEqual(annual["inputRows"], 105902321)
        people = {}
        for year, age, sex, n, d, z, dz, p, q, r in annual["rows"]:
            self.assertTrue(0 <= dz <= z <= n and 0 <= d - dz <= n - z)
            for x, y in [(p, z / n), (q, dz / z), (r, (d - dz) / (n - z))]:
                self.close(x, 100 * y, 1e-6)
            people[year, age, sex] = [n, d, z, dz]
        self.assertEqual(len(people), 90)
        for (year, age, sex), v in people.items():
            if sex == "Both":
                self.assertEqual(
                    v,
                    [
                        x + y
                        for x, y in zip(
                            people[year, age, "Male"], people[year, age, "Female"]
                        )
                    ],
                )
        self.assertEqual([r[0] for r in diag["rows"]], list(range(2020, 2024)))
        for year, n, z, dz, missing, *causes in diag["rows"]:
            total, _, zero, deaths = people[year, "90+", "Both"]
            self.assertEqual((n, z, dz, missing), (total, zero, deaths, 0))
            self.assertLessEqual(sum(causes), dz)
        sums = list(map(sum, zip(*diag["rows"])))
        self.assertEqual(sums[2:], [49056, 2821, 0, 47, 15, 7, 207, 47])
        self.assertEqual(len({x[0] for x in diag["flags"]}), 16)
        for _, blank, positive in diag["flags"]:
            self.assertEqual((blank, positive), (sums[2], 0))
        other = sums[1] - sums[2]
        self.assertEqual(
            diag["control"], [[True, sums[2], sums[2], 0], [False, other, 0, other]]
        )

    def test_national_mortality_scale(self):
        by_score = {row["score"]: row for row in self.ref["scoreRows"]}
        main = by_score["0"]
        self.close(main["vExpected"], 256.666861389)
        self.close(main["uExpected"], 263.234082727)
        self.close(main["weightedReferenceRate"], 222.428, 1e-5)
        for score in SCORES:
            r = by_score[score]
            v = self.grid[score][TOTAL]
            for i, field in enumerate(
                ("vDeaths", "vTime", "uDeaths", "uTime", "R", "S")
            ):
                self.close(r[field], v[i])
            self.close(r["weightedVRate"], v[14])
            self.close(r["weightedURate"], v[15])
        for r in self.ref["rows"] + self.ref["scoreRows"]:
            for arm, upper in (("v", "V"), ("u", "U")):
                self.close(r[arm + "SMR"], r[arm + "Deaths"] / r[arm + "Expected"])
                self.assertLessEqual(r[arm + "Low"], r[arm + "SMR"])
                self.assertLessEqual(r[arm + "SMR"], r[arm + "High"])
                self.close(
                    r[arm + "Rate"], FACTOR * r[arm + "Deaths"] / r[arm + "Time"]
                )
                self.close(
                    r[arm + "ReferenceRate"],
                    FACTOR * r[arm + "Expected"] / r[arm + "Time"],
                )
                self.close(
                    r["weighted" + upper + "SMR"],
                    r["weighted" + upper + "Rate"] / r["weightedReferenceRate"],
                )
            self.close(
                r["weightedReferenceRate"],
                FACTOR * r["weightedExpected"] / r["overlapWeight"],
            )
            if r["S"] > 0:
                self.close(r["ratio"], r["weightedVRate"] / r["weightedURate"])
            else:
                self.assertIsNone(r["ratio"])
        for axis in ("sex", "age", "period"):
            parts = [
                r
                for r in self.ref["rows"]
                if r[axis] != main[axis]
                and r["age"] != "77–86"
                and all(r[k] == main[k] for k in ("sex", "age", "period") if k != axis)
            ]
            for field in (
                "vExpected",
                "uExpected",
                "weightedExpected",
                "vTime",
                "uTime",
                "vDeaths",
                "uDeaths",
            ):
                self.close(main[field], sum(p[field] for p in parts))


if __name__ == "__main__":
    unittest.main()
