"""Offline checks for published aggregates. Neither raw data nor scientific packages required."""

import json
import math
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/dayzero"


def exposed(row, kind):
    # Include vaccinated observations outside the common-support comparison.
    return row["v" + kind] + row["vExcluded" + kind]


def trial_row(cohort, window="Blinded", health="None recorded", group="Main"):
    (row,) = [
        r
        for r in cohort["rows"]
        if r["age"] == r["sex"] == r["prior"] == "All"
        and (r["window"], r["health"], r["group"]) == (window, health, group)
    ]
    return row


def deaths(r):
    return r["vDeaths"], r["cDeaths"]


class DayZeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            k: json.loads((DATA / (k + ".json")).read_text(encoding="utf-8"))
            for k in ("daily", "weekly", "trials", "az", "germany", "revisions")
        }
        cls.trials = {c["product"]: c for c in cls.data["trials"]["cohorts"]}
        cls.tables = {
            s["id"]: s["rows"] for d in cls.data.values() for s in d.get("sections", [])
        }

    def test_inventory_and_references(self):
        seen = set()
        for d in self.data.values():
            ids = set()
            for s in d["sources"]:
                self.assertNotIn(s["id"], seen)
                seen.add(s["id"])
                ids.add(s["id"])
                self.assertTrue(s["title"] and s["issuer"] and s["file"])
                self.assertTrue(s["url"].startswith("https://"))
                if "sha256" in s:
                    self.assertRegex(s["sha256"], r"^[a-f0-9]{64}$")
                    self.assertGreater(s["bytes"], 0)
            for section in d.get("sections", []) + d.get("cohorts", []):
                self.assertTrue(section["refs"] and section["rows"])
                for ref in section["refs"]:
                    self.assertIn(ref["id"], ids)
                    self.assertTrue(ref["at"])
                if "columns" in section:
                    for row in section["rows"]:
                        self.assertEqual(len(row), len(section["columns"]))

    def test_day_zero_trial_replay(self):
        cases = {
            "Pfizer": (12783, 4, 1727469, 12840, 4, 1709191),
            "Moderna": (8036, 7, 1159303, 8019, 8, 1134785),
        }
        for name, expected in cases.items():
            c = self.trials[name]
            r = trial_row(c)
            self.assertEqual(
                tuple(
                    r[k] for k in ["vN", "vDeaths", "vDays", "cN", "cDeaths", "cDays"]
                ),
                expected,
            )
            self.assertEqual(deaths(trial_row(c, "0")), (0, 0))
            self.assertEqual(
                deaths(trial_row(c, "0–13")), (0, 0) if name == "Pfizer" else (0, 2)
            )
            self.assertEqual(deaths(trial_row(c, health="All")), (16, 15))
            self.assertEqual(deaths(trial_row(c, group="As received")), deaths(r))
            self.assertEqual(
                deaths(trial_row(c, group="Trial flags only")),
                (6, 6) if name == "Pfizer" else (8, 9),
            )
        self.assertEqual(
            deaths(trial_row(self.trials["Pfizer"], health="All", group="SAF1FL")),
            (15, 14),
        )
        m = self.trials["Moderna"]
        outside = trial_row(m, group="Censor outside doses")
        self.assertEqual(deaths(outside), deaths(trial_row(m)))
        self.assertLess(outside["cDays"], trial_row(m)["cDays"])

    def test_trial_intervals_and_suppression(self):
        for c in self.trials.values():
            index = {}
            for r in c["rows"]:
                bucket = index.setdefault(
                    tuple(r[k] for k in ["group", "age", "sex", "prior", "health"]), {}
                )
                self.assertNotIn(r["window"], bucket)
                bucket[r["window"]] = r
                for arm in ["v", "c"]:
                    n = r[arm + "N"]
                    self.assertGreaterEqual(n, 100)
                    self.assertTrue(0 <= r[arm + "Deaths"] <= n <= r[arm + "Days"])
                    if r["window"] == "0":
                        self.assertEqual(n, r[arm + "Days"])
            for bucket in index.values():
                for target, parts in [
                    ("0–13", ["0", "1–6", "7–13"]),
                    ("0–27", ["0–13", "14–27"]),
                    ("Blinded", ["0–27", "28+"]),
                    ("Blinded", ["2020", "2021"]),
                ]:
                    # Missing small cells cannot be assumed zero.
                    if all(w in bucket for w in [target, *parts]):
                        for k in ["vDays", "cDays", "vDeaths", "cDeaths"]:
                            self.assertEqual(
                                bucket[target][k], sum(bucket[w][k] for w in parts)
                            )
            for arm in ["v", "c"]:
                k = arm + "Days"
                self.assertEqual(
                    trial_row(c)[k],
                    sum(
                        index["Main", "All", s, "All", "None recorded"]["Blinded"][k]
                        for s in ["Male", "Female"]
                    ),
                )

    def test_az_separates_mortality_and_health_margins(self):
        rows = self.tables["az-time"]
        for i in [1, 2]:
            pairs = [tuple(map(int, r[i].replace(",", "").split("/"))) for r in rows]
            self.assertEqual(pairs[0], (62, 37311) if i == 1 else (33, 17297))
            self.assertEqual(pairs[0], tuple(a + b for a, b in zip(*pairs[1:])))
            for row, (d, y) in zip(rows, pairs):
                self.assertEqual(round(d * 100000 / y, 1), row[i + 2])
        self.assertEqual(rows[0][-1], "0.87 (0.56–1.37)")
        h = self.tables["az-health"]
        self.assertEqual(h[3][1:], [8646, 4294])
        self.assertEqual(h[5][1:], ["0–62", "0–33"])
        for i in [1, 2]:
            self.assertEqual(h[1][i], sum(r[i] for r in h[2:5]))

    def check_population(self, d, weekly):
        stats = d["stats"]
        self.assertEqual(
            stats["deaths"],
            stats["threeDeaths"] + stats["otherDeaths"] + stats["unvaccinatedDeaths"],
        )
        self.assertEqual(
            stats["followup"],
            stats["threeTime"] + stats["otherTime"] + stats["unvaccinatedTime"],
        )
        index = {}
        for values in d["rows"]:
            r = dict(zip(d["columns"], values, strict=True))
            bucket = index.setdefault(
                tuple(r[k] for k in ["product", "age", "sex", "period", "dose"]), {}
            )
            self.assertNotIn(r["window"], bucket)
            bucket[r["window"]] = r
            self.assertGreaterEqual(exposed(r, "Time"), 100)
            for arm in ["v", "c", "vExcluded"]:
                self.assertTrue(0 <= r[arm + "Deaths"] <= r[arm + "Time"])
            for k, events in [("R", "vDeaths"), ("S", "cDeaths")]:
                self.assertTrue(math.isfinite(r[k]) and 0 <= r[k] <= r[events])
            self.assertGreaterEqual(r["varianceTerm"], 0)
        all_rows = index["All three", "All", "All", "All", "First"]
        self.assertEqual(exposed(all_rows["0"], "Deaths"), stats["threeDay0"])
        early = "0–1" if weekly else "0–13"
        self.assertEqual(exposed(all_rows[early], "Deaths"), stats["threeEarlyDeaths"])
        for kind in ["Time", "Deaths"]:
            self.assertEqual(exposed(all_rows["0+"], kind), stats["three" + kind])
            self.assertEqual(
                sum(
                    exposed(index[p, "All", "All", "All", "First"]["0+"], kind)
                    for p in ["Pfizer", "Moderna", "AstraZeneca"]
                ),
                stats["three" + kind],
            )
        decomposition = (
            [("0–1", ["0", "1"]), ("0+", ["0–1", "2–3", "4–12", "13–25", "26+"])]
            if weekly
            else [
                ("0–6", ["0", "1–6"]),
                ("0–13", ["0", "1–6", "7–13"]),
                ("0+", ["0–13", "14–27", "28–89", "90–179", "180+"]),
            ]
        )
        for bucket in index.values():
            # Control time can recur across risk windows. Only exposed time adds.
            for target, parts in decomposition:
                if all(k in bucket for k in [target, *parts]):
                    for kind in ["Deaths", "Time"]:
                        self.assertEqual(
                            exposed(bucket[target], kind),
                            sum(exposed(bucket[k], kind) for k in parts),
                        )

    def test_czech_day_precision(self):
        d = self.data["daily"]
        self.assertEqual(
            (d["stats"]["threeDay0"], d["stats"]["threeEarlyDeaths"]), (19, 1553)
        )
        self.check_population(d, False)

    def test_czech_week_precision_and_sensitivity(self):
        d = self.data["weekly"]
        self.assertEqual(
            (d["stats"]["threeDay0"], d["stats"]["threeEarlyDeaths"]), (1, 6)
        )
        self.assertGreater(d["sensitivity"]["stats"]["cohort"], d["stats"]["cohort"])
        self.assertEqual(d["preRollout"]["stats"]["cohort"], 374235)
        for series in [d, d["sensitivity"], d["preRollout"]]:
            self.check_population(series, True)

    def test_german_vintages_and_causes(self):
        rows = self.tables["de-rki"]
        for r in rows:
            self.assertEqual(r[-1], r[-2] - r[1])
        self.assertEqual(rows[3][-1], -50)
        for col in range(1, len(rows[0])):
            for subset in [rows[:3], rows[4:]]:
                self.assertEqual(sum(r[col] for r in subset), rows[3][col])
        for r in self.tables["de-final"]:
            self.assertEqual(r[2] + r[3], r[4])
            self.assertEqual(r[5] - r[4], r[6])
        for r in self.tables["de-provisional"]:
            self.assertEqual(r[3] - r[2], r[4])
        for r in self.tables["de-causes"]:
            self.assertEqual(round(100 * r[2] / r[1], 2), r[3])
        munich = self.tables["de-munich"]
        self.assertEqual(munich[1][1], munich[2][1] + munich[3][1])
        self.assertEqual(sum(r[1] for r in munich[2:]), 182)

    def test_revision_counts_in_both_directions(self):
        canada = self.tables["rev-canada"]
        for r in canada:
            self.assertEqual(r[3] - r[2], r[4])
        self.assertEqual(canada[0][4], -352)
        self.assertTrue(any(r[4] > 0 for r in canada))
        for _, n, mentioned, only, state_only, state, change in self.tables[
            "rev-minnesota"
        ]:
            self.assertEqual(n, mentioned + state_only)
            self.assertEqual(n, state + only)
            self.assertEqual(state - mentioned, change)
        ma = self.tables["rev-massachusetts"]
        for _, a, b, delta, pct in ma:
            self.assertEqual(delta, b - a)
            self.assertEqual(round(delta / a * 100, 2), pct)
        self.assertEqual([r[3] for r in ma[-2:]], [-3764, -3770])
        nz = self.tables["rev-new-zealand"]
        for _, a, b, n in nz:
            self.assertEqual(a + b, n)
        self.assertEqual(sum(r[3] for r in nz[:-1]), nz[-1][3])


if __name__ == "__main__":
    unittest.main()
